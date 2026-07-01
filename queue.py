"""
YouTube Downloader - Download queue manager
下载队列管理，支持并发控制、暂停/恢复/取消
"""

import threading
import time
import uuid
from enum import Enum


class TaskStatus(Enum):
    WAITING = '等待中'
    DOWNLOADING = '下载中'
    PAUSED = '已暂停'
    COMPLETED = '已完成'
    FAILED = '失败'
    CANCELLED = '已取消'
    MERGING = '合并中'


class DownloadTask:
    """单个下载任务"""

    def __init__(self, url: str, options: dict = None):
        self.id = str(uuid.uuid4())[:8]
        self.url = url
        self.options = options or {}
        self.status = TaskStatus.WAITING
        self.title = self.options.get('title', url)
        self.progress = 0.0  # 0-100
        self.downloaded = '0 B'
        self.total = '未知'
        self.speed = ''
        self.eta = ''
        self.filename = ''
        self.output_path = ''
        self.error = ''
        self.start_time = None
        self.end_time = None
        self._pause_event = threading.Event()
        self._pause_event.set()  # 默认不暂停

    def __repr__(self):
        return f"[{self.status.value}] {self.title} ({self.progress:.1f}%)"


class DownloadQueue:
    """下载队列管理器"""

    def __init__(self, max_concurrent: int = 2):
        self.max_concurrent = max_concurrent
        self._tasks = []
        self._active_count = 0
        self._lock = threading.Lock()
        self._semaphore = threading.Semaphore(max_concurrent)
        self._callbacks = {
            'on_progress': None,
            'on_status_change': None,
            'on_complete': None,
            'on_queue_empty': None,
        }

    def set_callback(self, name: str, callback):
        """设置回调函数"""
        if name in self._callbacks:
            self._callbacks[name] = callback

    def add_task(self, url: str, options: dict = None) -> DownloadTask:
        """添加下载任务"""
        task = DownloadTask(url, options)
        with self._lock:
            self._tasks.append(task)
        self._notify_status(task)
        return task

    def remove_task(self, task_id: str) -> bool:
        """删除任务"""
        task = self.find_task(task_id)
        if task and task.status in (TaskStatus.WAITING, TaskStatus.PAUSED,
                                     TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
            with self._lock:
                self._tasks = [t for t in self._tasks if t.id != task_id]
            return True
        return False

    def find_task(self, task_id: str) -> DownloadTask:
        """查找任务"""
        for t in self._tasks:
            if t.id == task_id:
                return t
        return None

    def get_all_tasks(self) -> list:
        """获取所有任务"""
        with self._lock:
            return list(self._tasks)

    def get_active_tasks(self) -> list:
        """获取活跃任务"""
        return [t for t in self._tasks if t.status == TaskStatus.DOWNLOADING]

    def get_waiting_tasks(self) -> list:
        """获取等待中的任务"""
        return [t for t in self._tasks if t.status == TaskStatus.WAITING]

    def pause_task(self, task_id: str) -> bool:
        """暂停任务"""
        task = self.find_task(task_id)
        if task and task.status == TaskStatus.DOWNLOADING:
            task.status = TaskStatus.PAUSED
            task._pause_event.clear()
            self._notify_status(task)
            return True
        return False

    def resume_task(self, task_id: str) -> bool:
        """恢复任务"""
        task = self.find_task(task_id)
        if task and task.status == TaskStatus.PAUSED:
            task.status = TaskStatus.WAITING
            task._pause_event.set()
            self._notify_status(task)
            return True
        return False

    def cancel_task(self, task_id: str) -> bool:
        """取消任务"""
        task = self.find_task(task_id)
        if task and task.status in (TaskStatus.WAITING, TaskStatus.DOWNLOADING,
                                     TaskStatus.PAUSED):
            if task.status == TaskStatus.WAITING or task.status == TaskStatus.PAUSED:
                task.status = TaskStatus.CANCELLED
                task._pause_event.set()
                self._notify_status(task)
                return True
            # 正在下载的由 downloader.cancel 处理
            return task.id
        return False

    def pause_all(self):
        """暂停所有下载中的任务"""
        for task in self.get_active_tasks():
            self.pause_task(task.id)

    def resume_all(self):
        """恢复所有暂停的任务"""
        for task in self._tasks:
            if task.status == TaskStatus.PAUSED:
                self.resume_task(task.id)

    def cancel_all(self):
        """取消所有等待和暂停的任务"""
        for task in self._tasks:
            if task.status in (TaskStatus.WAITING, TaskStatus.PAUSED):
                task.status = TaskStatus.CANCELLED
                task._pause_event.set()
                self._notify_status(task)

    def clear_completed(self):
        """清除已完成/已取消/失败的任务"""
        with self._lock:
            self._tasks = [t for t in self._tasks
                          if t.status in (TaskStatus.WAITING, TaskStatus.DOWNLOADING, TaskStatus.PAUSED)]

    def set_max_concurrent(self, n: int):
        """设置最大并发数"""
        self.max_concurrent = n

    def get_task_count(self) -> dict:
        """获取各状态任务数量"""
        counts = {}
        for s in TaskStatus:
            counts[s.value] = 0
        for t in self._tasks:
            counts[t.status.value] = counts.get(t.status.value, 0) + 1
        return counts

    def _notify_status(self, task: DownloadTask):
        """通知状态变化"""
        cb = self._callbacks.get('on_status_change')
        if cb:
            cb(task)

    def _notify_progress(self, task: DownloadTask):
        """通知进度变化"""
        cb = self._callbacks.get('on_progress')
        if cb:
            cb(task)

    def _notify_complete(self, task: DownloadTask):
        """通知完成"""
        cb = self._callbacks.get('on_complete')
        if cb:
            cb(task)

    def _notify_empty(self):
        """通知队列为空"""
        cb = self._callbacks.get('on_queue_empty')
        if cb:
            cb()
