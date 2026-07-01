"""
YouTube Downloader - Main GUI Application
主窗口 + 全部 UI 组件（下载页、队列页、历史页、设置页、对话框）
"""

import os
import json
import threading
import time
import uuid
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime
from pathlib import Path

from downloader import Downloader, is_valid_url, extract_video_id
from queue import DownloadQueue, TaskStatus

# --- 常量和默认配置 ---
DEFAULT_SETTINGS = {
    'download_dir': str(Path.home() / 'Downloads'),
    'filename_template': '%(title)s [%(id)s]',
    'default_quality': 'best',
    'default_format': 'mp4',
    'audio_format': 'mp3',
    'max_concurrent': 2,
    'proxy': '',
    'cookies_from': 'firefox',
    'embed_thumbnail': True,
    'auto_subtitles': False,
    'sub_langs': 'zh-Hans,en',
    'limit_speed': '',
    'archive_enabled': False,
    'archive_file': '',
    'theme': 'light',
    'window_size': '900x700',
    'window_position': '',
}

SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'settings.json')
HISTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'history.json')


class Settings:
    """配置管理"""

    def __init__(self):
        self.data = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            if os.path.exists(SETTINGS_FILE):
                with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                    loaded = json.load(f)
                    self.data.update(loaded)
        except Exception:
            pass

    def save(self):
        try:
            with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存设置失败: {e}")

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        self.save()


class History:
    """下载历史"""

    def __init__(self):
        self.records = []
        self.load()

    def load(self):
        try:
            if os.path.exists(HISTORY_FILE):
                with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
                    self.records = json.load(f)
                # 迁移旧记录（无 id 字段）
                for r in self.records:
                    if 'id' not in r:
                        r['id'] = str(uuid.uuid4())[:8]
        except Exception:
            self.records = []

    def save(self):
        try:
            with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.records, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存历史失败: {e}")

    def add(self, record: dict):
        record['id'] = str(uuid.uuid4())[:8]
        record['timestamp'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self.records.insert(0, record)
        # 最多保留 200 条
        if len(self.records) > 200:
            self.records = self.records[:200]
        self.save()

    def remove(self, record_id: str):
        self.records = [r for r in self.records if r.get('id') != record_id]
        self.save()

    def clear(self):
        self.records.clear()
        self.save()

    def get_all(self):
        return self.records


class ThumbnailCache:
    """缩略图缓存 — 存储 PIL Image（线程安全），主线程转 PhotoImage"""

    def __init__(self):
        self._cache = {}
        self._lock = threading.Lock()

    def fetch(self, url: str, size=(180, 101)):
        """获取 PIL Image（缓存命中直接返回），线程安全"""
        with self._lock:
            if url in self._cache:
                return self._cache[url]
        try:
            from PIL import Image
            import io
            import urllib.request

            req = urllib.request.Request(url, headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            })
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = resp.read()
            pil_img = Image.open(io.BytesIO(data))
            pil_img.thumbnail(size, Image.LANCZOS)
            with self._lock:
                self._cache[url] = pil_img
            return pil_img
        except Exception:
            return None

    def clear(self):
        with self._lock:
            self._cache.clear()


# --- Custom Styles ---
def setup_styles(theme='light'):
    """配置 ttk 样式"""
    style = ttk.Style()
    if theme == 'dark':
        style.theme_use('clam')
        bg = '#2b2b2b'
        fg = '#ffffff'
        select_bg = '#404040'
        style.configure('.', background=bg, foreground=fg, fieldbackground=bg)
        style.configure('TLabel', background=bg, foreground=fg)
        style.configure('TFrame', background=bg)
        style.configure('TNotebook', background=bg)
        style.configure('TNotebook.Tab', background='#3c3c3c', foreground=fg)
        style.map('TNotebook.Tab', background=[('selected', '#505050')])
        style.configure('TLabelframe', background=bg, foreground=fg)
        style.configure('TLabelframe.Label', background=bg, foreground=fg)
        style.configure('TEntry', fieldbackground='#3c3c3c', foreground=fg)
        style.configure('Treeview', background='#3c3c3c', foreground=fg, fieldbackground='#3c3c3c')
        style.map('Treeview', background=[('selected', '#505050')])
        style.configure('TProgressbar', background='#4a9eff')
        style.configure('Horizontal.TProgressbar', background='#4a9eff')
        style.configure('TCombobox', fieldbackground='#3c3c3c', foreground=fg)
        style.configure('TSpinbox', fieldbackground='#3c3c3c', foreground=fg)
    else:
        style.theme_use('vista')


class App:
    """主应用程序"""

    def __init__(self):
        self.settings = Settings()
        self.history = History()
        self.downloader = Downloader()
        self.queue = DownloadQueue(max_concurrent=self.settings.get('max_concurrent', 2))
        self.thumb_cache = ThumbnailCache()
        self._info_cache = {}  # url -> VideoInfo
        self._fetching = False
        self._current_task_ids = set()  # 当前由本窗口控制的任务ID

        # 初始化窗口
        self.root = tk.Tk()
        self.root.title('YouTube Downloader')
        self.root.minsize(800, 600)

        # 窗口大小和位置
        win_size = self.settings.get('window_size', '900x700')
        win_pos = self.settings.get('window_position', '')
        if win_pos:
            self.root.geometry(f'{win_size}+{win_pos}')
        else:
            self.root.geometry(win_size)
            # 居中
            self.root.update_idletasks()
            w = self.root.winfo_width()
            h = self.root.winfo_height()
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            x = (sw - w) // 2
            y = (sh - h) // 2
            self.root.geometry(f'{w}x{h}+{x}+{y}')

        self.root.protocol('WM_DELETE_WINDOW', self._on_close)

        # 主题
        setup_styles(self.settings.get('theme', 'light'))

        # 构建 UI
        self._build_ui()

        # 定时器刷新 UI
        self._poll_interval = 300
        self._poll_active = True
        self._schedule_poll()

    # ==================== UI 构建 ====================

    def _build_ui(self):
        """构建主界面"""
        # 主菜单
        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label='打开下载文件夹', command=self._open_download_dir)
        file_menu.add_separator()
        file_menu.add_command(label='退出 (Alt+F4)', command=self._on_close)
        menubar.add_cascade(label='文件', menu=file_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label='关于', command=self._show_about)
        menubar.add_cascade(label='帮助', menu=help_menu)
        self.root.config(menu=menubar)

        # Notebook (选项卡)
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # === Tab 1: 下载 ===
        self.download_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.download_frame, text='  下载  ')
        self._build_download_tab()

        # === Tab 2: 队列 ===
        self.queue_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.queue_frame, text='  队列  ')
        self._build_queue_tab()

        # === Tab 3: 历史 ===
        self.history_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.history_frame, text='  历史  ')
        self._build_history_tab()

        # === Tab 4: 设置 ===
        self.settings_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.settings_frame, text='  设置  ')
        self._build_settings_tab()

    def _build_download_tab(self):
        """构建下载页面"""
        main = self.download_frame

        # URL 输入区域
        url_frame = ttk.LabelFrame(main, text='视频链接', padding=10)
        url_frame.pack(fill=tk.X, padx=5, pady=(5, 0))

        url_row = ttk.Frame(url_frame)
        url_row.pack(fill=tk.X)

        self.url_var = tk.StringVar()
        self._auto_fetch_after_id = None  # debounce timer
        self.url_var.trace_add('write', self._on_url_changed)
        self.url_entry = ttk.Entry(url_row, textvariable=self.url_var, font=('', 11))
        self.url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        self.url_entry.bind('<Return>', lambda e: self._fetch_info())
        self.url_entry.bind('<<Paste>>', lambda e: None)  # handled by trace
        self.url_entry.focus_set()

        self.fetch_btn = ttk.Button(url_row, text='获取信息', command=self._fetch_info, width=10)
        self.fetch_btn.pack(side=tk.RIGHT, padx=(0, 5))

        self.bulk_btn = ttk.Button(url_row, text='批量导入', command=self._show_bulk_import_dialog, width=10)
        self.bulk_btn.pack(side=tk.RIGHT)

        # 信息区域
        self.info_frame = ttk.LabelFrame(main, text='视频信息', padding=10)
        self.info_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 缩略图 + 文本信息
        info_top = ttk.Frame(self.info_frame)
        info_top.pack(fill=tk.X)

        self.thumb_label = ttk.Label(info_top, text='', relief=tk.SUNKEN)
        self.thumb_label.pack(side=tk.LEFT, padx=(0, 10))

        info_text_frame = ttk.Frame(info_top)
        info_text_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.title_label = ttk.Label(info_text_frame, text='等待输入链接...', font=('', 12, 'bold'))
        self.title_label.pack(anchor=tk.W)

        self.uploader_label = ttk.Label(info_text_frame, text='')
        self.uploader_label.pack(anchor=tk.W)

        self.meta_label = ttk.Label(info_text_frame, text='')
        self.meta_label.pack(anchor=tk.W)

        # 格式和下载选项
        opt_frame = ttk.LabelFrame(main, text='下载选项', padding=10)
        opt_frame.pack(fill=tk.X, padx=5, pady=5)

        # 第一行: 质量 + 格式
        row1 = ttk.Frame(opt_frame)
        row1.pack(fill=tk.X, pady=2)

        ttk.Label(row1, text='视频质量:').pack(side=tk.LEFT, padx=(0, 5))
        self.quality_var = tk.StringVar(value=self.settings.get('default_quality', 'best'))
        self.quality_combo = ttk.Combobox(row1, textvariable=self.quality_var, state='readonly', width=20)
        self.quality_combo.pack(side=tk.LEFT, padx=(0, 20))

        ttk.Label(row1, text='封装格式:').pack(side=tk.LEFT, padx=(0, 5))
        self.format_var = tk.StringVar(value=self.settings.get('default_format', 'mp4'))
        self.format_combo = ttk.Combobox(row1, textvariable=self.format_var, state='readonly',
                                          values=['mp4', 'webm', 'mkv'], width=8)
        self.format_combo.pack(side=tk.LEFT, padx=(0, 20))

        ttk.Label(row1, text='音频格式:').pack(side=tk.LEFT, padx=(0, 5))
        self.audio_format_var = tk.StringVar(value=self.settings.get('audio_format', 'mp3'))
        self.audio_format_combo = ttk.Combobox(row1, textvariable=self.audio_format_var, state='readonly',
                                                values=['mp3', 'm4a', 'opus', 'wav', 'flac'], width=8)
        self.audio_format_combo.pack(side=tk.LEFT)

        # 第二行: 路径 + 模板
        row2 = ttk.Frame(opt_frame)
        row2.pack(fill=tk.X, pady=2)

        ttk.Label(row2, text='保存到:').pack(side=tk.LEFT, padx=(0, 5))
        self.path_var = tk.StringVar(value=self.settings.get('download_dir', ''))
        self.path_entry = ttk.Entry(row2, textvariable=self.path_var)
        self.path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        ttk.Button(row2, text='浏览...', command=self._browse_path, width=8).pack(side=tk.RIGHT)

        row3 = ttk.Frame(opt_frame)
        row3.pack(fill=tk.X, pady=2)

        ttk.Label(row3, text='文件名模板:').pack(side=tk.LEFT, padx=(0, 5))
        self.template_var = tk.StringVar(value=self.settings.get('filename_template', '%(title)s [%(id)s]'))
        self.template_entry = ttk.Entry(row3, textvariable=self.template_var)
        self.template_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # 附加选项 (字幕等)
        row4 = ttk.Frame(opt_frame)
        row4.pack(fill=tk.X, pady=2)

        self.embed_thumb_var = tk.BooleanVar(value=self.settings.get('embed_thumbnail', True))
        ttk.Checkbutton(row4, text='嵌入缩略图', variable=self.embed_thumb_var).pack(side=tk.LEFT, padx=(0, 15))

        self.subs_var = tk.BooleanVar(value=self.settings.get('auto_subtitles', False))
        ttk.Checkbutton(row4, text='下载字幕', variable=self.subs_var,
                         command=self._toggle_subs).pack(side=tk.LEFT, padx=(0, 5))

        self.sub_langs_var = tk.StringVar(value=self.settings.get('sub_langs', 'zh-Hans,en'))
        self.sub_langs_entry = ttk.Entry(row4, textvariable=self.sub_langs_var, width=20, state='disabled')
        self.sub_langs_entry.pack(side=tk.LEFT, padx=(0, 10))
        ttk.Label(row4, text='语言代码(逗号分隔)').pack(side=tk.LEFT)

        # 速度限制
        ttk.Label(row4, text='速度限制:').pack(side=tk.LEFT, padx=(15, 5))
        self.limit_var = tk.StringVar(value=self.settings.get('limit_speed', ''))
        self.limit_entry = ttk.Entry(row4, textvariable=self.limit_var, width=10)
        self.limit_entry.pack(side=tk.LEFT, padx=(0, 2))
        ttk.Label(row4, text='KB/s').pack(side=tk.LEFT)

        # 下载按钮 + 进度区域
        dl_control = ttk.Frame(main)
        dl_control.pack(fill=tk.X, padx=5, pady=(0, 5))

        self.download_btn = ttk.Button(dl_control, text='⬇ 开始下载', command=self._start_download,
                                        width=14, style='Accent.TButton')
        self.download_btn.pack(side=tk.LEFT, padx=(0, 5))

        self.cancel_dl_btn = ttk.Button(dl_control, text='✕ 取消', command=self._cancel_current_download,
                                        width=8, state='disabled')
        self.cancel_dl_btn.pack(side=tk.LEFT, padx=(0, 10))

        # 进度条
        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(dl_control, variable=self.progress_var,
                                             mode='determinate')
        self.progress_bar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

        # 进度文本
        self.progress_text_var = tk.StringVar(value='就绪')
        self.progress_label = ttk.Label(dl_control, textvariable=self.progress_text_var, width=30)
        self.progress_label.pack(side=tk.RIGHT)

        # 状态栏
        self.status_var = tk.StringVar(value='就绪')
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def _build_queue_tab(self):
        """构建队列页面"""
        frame = self.queue_frame

        # 工具栏
        toolbar = ttk.Frame(frame)
        toolbar.pack(fill=tk.X, pady=(5, 5))

        ttk.Button(toolbar, text='▶ 全部开始', command=self._queue_resume_all, width=10).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text='⏸ 全部暂停', command=self._queue_pause_all, width=10).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text='✕ 取消选中', command=self._queue_cancel_selected, width=10).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text='↻ 重试', command=self._queue_retry_selected, width=8).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text='🗑 清除已完成', command=self._queue_clear_completed, width=12).pack(side=tk.LEFT, padx=2)

        # 队列表格
        columns = ('status', 'title', 'progress', 'speed', 'size', 'filename')
        self.queue_tree = ttk.Treeview(frame, columns=columns, show='headings', height=15)

        self.queue_tree.heading('status', text='状态')
        self.queue_tree.heading('title', text='标题')
        self.queue_tree.heading('progress', text='进度')
        self.queue_tree.heading('speed', text='速度')
        self.queue_tree.heading('size', text='大小')
        self.queue_tree.heading('filename', text='文件名')

        self.queue_tree.column('status', width=80, anchor=tk.CENTER)
        self.queue_tree.column('title', width=300)
        self.queue_tree.column('progress', width=140, anchor=tk.CENTER)  # 视觉进度条需要更宽
        self.queue_tree.column('speed', width=100, anchor=tk.CENTER)
        self.queue_tree.column('size', width=120, anchor=tk.CENTER)
        self.queue_tree.column('filename', width=200)

        # 滚动条
        vsb = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.queue_tree.yview)
        self.queue_tree.configure(yscrollcommand=vsb.set)

        self.queue_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        # 右键菜单
        self.queue_menu = tk.Menu(self.queue_tree, tearoff=0)
        self.queue_menu.add_command(label='取消', command=lambda: self._queue_cancel_selected())
        self.queue_menu.add_command(label='重试', command=lambda: self._queue_retry_selected())
        self.queue_menu.add_command(label='删除', command=lambda: self._queue_remove_selected())
        self.queue_tree.bind('<Button-3>', self._show_queue_menu)
        self.queue_tree.bind('<Double-1>', lambda e: self._queue_cancel_selected())

    def _build_history_tab(self):
        """构建历史页面"""
        frame = self.history_frame

        # 搜索栏
        search_frame = ttk.Frame(frame)
        search_frame.pack(fill=tk.X, pady=(5, 0))

        ttk.Label(search_frame, text='🔍').pack(side=tk.LEFT, padx=(0, 5))
        self.history_search_var = tk.StringVar()
        self.history_search_var.trace_add('write', lambda *a: self._refresh_history())
        ttk.Entry(search_frame, textvariable=self.history_search_var, width=30).pack(side=tk.LEFT, padx=(0, 5))

        self.history_search_field_var = tk.StringVar(value='全部')
        search_field = ttk.Combobox(search_frame, textvariable=self.history_search_field_var,
                                    state='readonly', width=8)
        search_field['values'] = ('全部', '标题', '链接')
        search_field.pack(side=tk.LEFT, padx=(0, 10))
        search_field.bind('<<ComboboxSelected>>', lambda e: self._refresh_history())

        # 工具栏
        toolbar = ttk.Frame(frame)
        toolbar.pack(fill=tk.X, pady=(2, 5))

        ttk.Button(toolbar, text='🔄 刷新', command=self._refresh_history, width=10).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text='🗑 清除全部', command=self._clear_history, width=10).pack(side=tk.LEFT, padx=2)
        ttk.Label(toolbar, text='  双击或右键重新下载').pack(side=tk.LEFT, padx=10)

        # 历史表格
        columns = ('time', 'title', 'quality', 'size', 'url', 'path')
        self.history_tree = ttk.Treeview(frame, columns=columns, show='headings', height=15)

        self.history_tree.heading('time', text='时间')
        self.history_tree.heading('title', text='标题')
        self.history_tree.heading('quality', text='质量')
        self.history_tree.heading('size', text='大小')
        self.history_tree.heading('url', text='链接')
        self.history_tree.heading('path', text='路径')

        self.history_tree.column('time', width=140)
        self.history_tree.column('title', width=300)
        self.history_tree.column('quality', width=60, anchor=tk.CENTER)
        self.history_tree.column('size', width=80, anchor=tk.CENTER)
        self.history_tree.column('url', width=200)
        self.history_tree.column('path', width=200)

        vsb = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=vsb.set)

        self.history_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        # 右键菜单
        self.history_menu = tk.Menu(self.history_tree, tearoff=0)
        self.history_menu.add_command(label='重新下载', command=self._history_redownload)
        self.history_menu.add_command(label='打开所在文件夹', command=self._history_open_folder)
        self.history_menu.add_separator()
        self.history_menu.add_command(label='删除记录', command=self._history_delete)
        self.history_tree.bind('<Button-3>', self._show_history_menu)
        self.history_tree.bind('<Double-1>', lambda e: self._history_redownload())

        self._refresh_history()

    def _build_settings_tab(self):
        """构建设置页面"""
        frame = self.settings_frame

        # 基本设置
        basic = ttk.LabelFrame(frame, text='基本设置', padding=10)
        basic.pack(fill=tk.X, padx=5, pady=5)

        # 默认下载路径
        r1 = ttk.Frame(basic)
        r1.pack(fill=tk.X, pady=3)
        ttk.Label(r1, text='默认下载路径:', width=15).pack(side=tk.LEFT)
        self.set_path_var = tk.StringVar(value=self.settings.get('download_dir', ''))
        ttk.Entry(r1, textvariable=self.set_path_var, width=50).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        ttk.Button(r1, text='浏览', command=lambda: self._browse_setting(self.set_path_var)).pack(side=tk.RIGHT)

        # 默认文件名模板
        r2 = ttk.Frame(basic)
        r2.pack(fill=tk.X, pady=3)
        ttk.Label(r2, text='文件名模板:', width=15).pack(side=tk.LEFT)
        self.set_template_var = tk.StringVar(value=self.settings.get('filename_template', ''))
        ttk.Entry(r2, textvariable=self.set_template_var, width=50).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)

        # 默认质量和格式
        r3 = ttk.Frame(basic)
        r3.pack(fill=tk.X, pady=3)
        ttk.Label(r3, text='默认质量:', width=15).pack(side=tk.LEFT)
        self.set_quality_var = tk.StringVar(value=self.settings.get('default_quality', 'best'))
        qcombo = ttk.Combobox(r3, textvariable=self.set_quality_var, state='readonly', width=18)
        qcombo['values'] = ['best', '2160', '1440', '1080', '720', '480', '360', 'audio']
        qcombo.pack(side=tk.LEFT, padx=5)

        ttk.Label(r3, text='封装:', width=5).pack(side=tk.LEFT)
        self.set_format_var = tk.StringVar(value=self.settings.get('default_format', 'mp4'))
        fcombo = ttk.Combobox(r3, textvariable=self.set_format_var, state='readonly', width=8)
        fcombo['values'] = ['mp4', 'webm', 'mkv']
        fcombo.pack(side=tk.LEFT, padx=5)

        ttk.Label(r3, text='音频:', width=5).pack(side=tk.LEFT)
        self.set_audio_var = tk.StringVar(value=self.settings.get('audio_format', 'mp3'))
        acombo = ttk.Combobox(r3, textvariable=self.set_audio_var, state='readonly', width=8)
        acombo['values'] = ['mp3', 'm4a', 'opus', 'wav', 'flac']
        acombo.pack(side=tk.LEFT, padx=5)

        # 进阶设置
        adv = ttk.LabelFrame(frame, text='进阶设置', padding=10)
        adv.pack(fill=tk.X, padx=5, pady=5)

        r4 = ttk.Frame(adv)
        r4.pack(fill=tk.X, pady=3)
        ttk.Label(r4, text='并行下载数:', width=15).pack(side=tk.LEFT)
        self.set_concurrent_var = tk.IntVar(value=self.settings.get('max_concurrent', 2))
        ttk.Spinbox(r4, from_=1, to=5, textvariable=self.set_concurrent_var, width=5).pack(side=tk.LEFT, padx=5)
        ttk.Label(r4, text='  (1-5)').pack(side=tk.LEFT)

        ttk.Label(r4, text='代理:', width=5).pack(side=tk.LEFT, padx=(20, 0))
        self.set_proxy_var = tk.StringVar(value=self.settings.get('proxy', ''))
        ttk.Entry(r4, textvariable=self.set_proxy_var, width=30).pack(side=tk.LEFT, padx=5)
        ttk.Label(r4, text='(http://...)').pack(side=tk.LEFT)

        r5 = ttk.Frame(adv)
        r5.pack(fill=tk.X, pady=3)
        ttk.Label(r5, text='Cookie 来源:', width=15).pack(side=tk.LEFT)
        self.set_cookies_var = tk.StringVar(value=self.settings.get('cookies_from', 'firefox'))
        ccombo = ttk.Combobox(r5, textvariable=self.set_cookies_var, state='readonly', width=15)
        ccombo['values'] = ['firefox', 'chrome', 'edge', 'none', '手动(cookies.txt)']
        ccombo.pack(side=tk.LEFT, padx=5)

        self.set_cookies_file_var = tk.StringVar(value='')
        ttk.Entry(r5, textvariable=self.set_cookies_file_var, width=30).pack(side=tk.LEFT, padx=5)
        ttk.Button(r5, text='选择文件', command=self._browse_cookies).pack(side=tk.LEFT)

        r6 = ttk.Frame(adv)
        r6.pack(fill=tk.X, pady=3)
        ttk.Label(r6, text='字幕语言:', width=15).pack(side=tk.LEFT)
        self.set_subs_var = tk.StringVar(value=self.settings.get('sub_langs', 'zh-Hans,en'))
        ttk.Entry(r6, textvariable=self.set_subs_var, width=30).pack(side=tk.LEFT, padx=5)
        ttk.Label(r6, text='(逗号分隔)').pack(side=tk.LEFT)

        r7 = ttk.Frame(adv)
        r7.pack(fill=tk.X, pady=3)
        self.set_embed_var = tk.BooleanVar(value=self.settings.get('embed_thumbnail', True))
        ttk.Checkbutton(r7, text='默认嵌入缩略图', variable=self.set_embed_var).pack(side=tk.LEFT, padx=5)

        r_archive = ttk.Frame(adv)
        r_archive.pack(fill=tk.X, pady=3)
        self.archive_enabled_var = tk.BooleanVar(value=self.settings.get('archive_enabled', False))
        ttk.Checkbutton(r_archive, text='启用下载存档 (跳过已下载视频)',
                        variable=self.archive_enabled_var).pack(side=tk.LEFT, padx=5)
        self.archive_file_var = tk.StringVar(value=self.settings.get('archive_file', ''))
        ttk.Entry(r_archive, textvariable=self.archive_file_var, width=30).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        ttk.Button(r_archive, text='选择文件',
                   command=lambda: self._browse_archive_file()).pack(side=tk.LEFT)

        # 主题
        theme_frame = ttk.LabelFrame(frame, text='界面主题', padding=10)
        theme_frame.pack(fill=tk.X, padx=5, pady=5)

        r8 = ttk.Frame(theme_frame)
        r8.pack(fill=tk.X, pady=3)
        ttk.Label(r8, text='主题:').pack(side=tk.LEFT, padx=(0, 10))
        self.theme_var = tk.StringVar(value=self.settings.get('theme', 'light'))
        ttk.Radiobutton(r8, text='浅色', variable=self.theme_var, value='light').pack(side=tk.LEFT, padx=5)
        ttk.Radiobutton(r8, text='深色', variable=self.theme_var, value='dark').pack(side=tk.LEFT, padx=5)

        # 按钮
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=10)
        ttk.Button(btn_frame, text='💾 保存设置', command=self._save_settings, width=15).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text='↩ 恢复默认', command=self._reset_settings, width=15).pack(side=tk.RIGHT, padx=5)

    # ==================== 业务逻辑 ====================

    def _fetch_info(self):
        """获取视频信息"""
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning('提示', '请输入视频链接')
            return
        if not is_valid_url(url):
            messagebox.showwarning('提示', '无效的 YouTube 链接')
            return

        if self._fetching:
            return
        self._fetching = True
        self.fetch_btn.config(state='disabled')
        self.title_label.config(text='正在获取信息...')
        self.uploader_label.config(text='')
        self.meta_label.config(text='')
        self.thumb_label.config(image='')
        self.status_var.set('正在获取视频信息...')

        cookie_source = self.settings.get('cookies_from', 'firefox')
        proxy = self.settings.get('proxy', '')

        def fetch():
            try:
                info = self.downloader.fetch_info(url, cookies_from=cookie_source, proxy=proxy)
                self.root.after(0, lambda: self._on_info_fetched(info, url))
            except Exception as e:
                self.root.after(0, lambda: self._on_fetch_error(str(e)))

        threading.Thread(target=fetch, daemon=True).start()

    def _on_info_fetched(self, info, url):
        """信息获取完成"""
        self._fetching = False
        self.fetch_btn.config(state='normal')

        if info.is_playlist:
            # 播放列表
            self.title_label.config(text=f'📋 播放列表: {info.title}')
            self.uploader_label.config(text=f'上传者: {info.uploader}  |  视频数: {info.playlist_count}')
            self.meta_label.config(text='')

            # 填入 URL 并附加提示
            self._info_cache[url] = info

            if info.entries:
                entries = info.entries
                qualities = []
                for entry in entries:
                    if entry.formats:
                        for g in entry.formats:
                            if g.formats:
                                qualities.append(f'{g.label}: {len(g.formats)} 个格式')

                self._show_playlist_prompt(info)
            self.status_var.set(f'播放列表: {info.title} ({info.playlist_count} 个视频)')
        else:
            # 单个视频
            self.title_label.config(text=info.title)
            self.uploader_label.config(text=f'上传者: {info.uploader}')
            meta_parts = []
            meta_parts.append(f'时长: {info.duration_str}')
            if info.view_count:
                meta_parts.append(f'播放: {info.view_count:,}')
            if info.like_count:
                meta_parts.append(f'点赞: {info.like_count:,}')
            self.meta_label.config(text='  |  '.join(meta_parts))

            # 缩略图
            self._load_thumbnail(info.thumbnail)

            # 更新格式列表
            self._update_quality_list(info.formats)
            self._info_cache[url] = info
            self.status_var.set(f'已获取: {info.title}')

    def _on_fetch_error(self, error_msg):
        """获取信息失败"""
        self._fetching = False
        self.fetch_btn.config(state='normal')
        self.title_label.config(text='获取失败')
        self.uploader_label.config(text='')
        self.meta_label.config(text='')
        self.status_var.set(f'错误: {error_msg}')
        messagebox.showerror('获取失败', f'无法获取视频信息:\n{error_msg}')

    def _load_thumbnail(self, url):
        """加载缩略图（通过缓存）"""
        self.thumb_label.config(image='')
        self.thumb_label.image = None
        if not url:
            return

        def load():
            pil_img = self.thumb_cache.fetch(url)
            if pil_img:
                from PIL import ImageTk
                photo = ImageTk.PhotoImage(pil_img)
                self.root.after(0, lambda: self._set_thumbnail(photo))

        threading.Thread(target=load, daemon=True).start()

    def _set_thumbnail(self, photo):
        """设置缩略图"""
        self.thumb_label.config(image=photo)
        self.thumb_label.image = photo  # 防止被 GC

    def _update_quality_list(self, format_groups):
        """更新质量下拉列表"""
        if not format_groups:
            self.quality_combo['values'] = ['best']
            self.quality_var.set('best')
            return

        labels = [g.label for g in format_groups]
        keys = [g.key for g in format_groups]
        self.quality_combo['values'] = labels

        # 尝试选中之前选的质量
        current = self.settings.get('default_quality', 'best')
        if current in keys:
            idx = keys.index(current)
            self.quality_var.set(labels[idx])
        else:
            self.quality_var.set(labels[0])

    def _show_playlist_prompt(self, info):
        """显示播放列表提示"""
        msg = (f'播放列表: {info.title}\n'
               f'共 {info.playlist_count} 个视频\n\n'
               f'点击"下载"将下载整个播放列表\n'
               f'如需下载单个视频，请直接输入该视频链接')
        self.meta_label.config(text=msg)

    def _toggle_subs(self):
        """切换字幕输入框状态"""
        if self.subs_var.get():
            self.sub_langs_entry.config(state='normal')
        else:
            self.sub_langs_entry.config(state='disabled')

    def _browse_path(self):
        """选择保存路径"""
        path = filedialog.askdirectory(title='选择保存目录',
                                        initialdir=self.path_var.get() or os.path.expanduser('~'))
        if path:
            self.path_var.set(path)

    def _browse_setting(self, var):
        """设置页面的路径浏览"""
        path = filedialog.askdirectory(title='选择目录',
                                        initialdir=var.get() or os.path.expanduser('~'))
        if path:
            var.set(path)

    def _browse_cookies(self):
        """浏览 cookies.txt 文件"""
        path = filedialog.askopenfilename(title='选择 cookies.txt',
                                           filetypes=[('Text', '*.txt'), ('All', '*.*')])
        if path:
            self.set_cookies_file_var.set(path)

    def _browse_archive_file(self):
        """选择存档文件"""
        path = filedialog.asksaveasfilename(title='选择存档文件',
                                            initialfile='archive.txt',
                                            defaultextension='.txt',
                                            filetypes=[('Text', '*.txt'), ('All', '*.*')])
        if path:
            self.archive_file_var.set(path)

    def _on_url_changed(self, *args):
        """URL 变化时自动触发（带防抖）"""
        if self._auto_fetch_after_id:
            self.root.after_cancel(self._auto_fetch_after_id)
            self._auto_fetch_after_id = None
        url = self.url_var.get().strip()
        if not url:
            self._clear_info_panel()
            return
        if is_valid_url(url):
            self._auto_fetch_after_id = self.root.after(400, self._fetch_info)

    def _clear_info_panel(self):
        """清空信息面板"""
        self.title_label.config(text='等待输入链接...')
        self.uploader_label.config(text='')
        self.meta_label.config(text='')
        self.thumb_label.config(image='')
        self.thumb_label.image = None
        self.progress_var.set(0)
        self.progress_text_var.set('就绪')

    # ==================== 批量导入 ====================

    def _show_bulk_import_dialog(self):
        """批量导入 URL 弹窗"""
        dialog = tk.Toplevel(self.root)
        dialog.title('批量导入 URL')
        dialog.geometry('600x420')
        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(dialog, text='粘贴 YouTube 链接（每行一个）:').pack(anchor=tk.W, padx=10, pady=(10, 5))

        text = tk.Text(dialog, height=14, font=('Consolas', 10))
        text.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        text.focus_set()

        info_var = tk.StringVar(value='')
        ttk.Label(dialog, textvariable=info_var).pack(anchor=tk.W, padx=10, pady=2)

        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)

        def do_import():
            raw = text.get('1.0', tk.END).strip()
            urls = [line.strip() for line in raw.split('\n') if line.strip()]
            valid = [u for u in urls if is_valid_url(u)]
            if not valid:
                messagebox.showwarning('提示', '未找到有效的 YouTube 链接', parent=dialog)
                return
            if len(valid) < len(urls):
                info_var.set(f'有 {len(urls) - len(valid)} 个链接无效，已跳过')
            else:
                info_var.set(f'正在处理 {len(valid)} 个链接...')
            dialog.update()
            self._process_bulk_urls(valid, dialog, info_var)

        ttk.Button(btn_frame, text='导入并下载', command=do_import).pack(side=tk.RIGHT, padx=2)
        ttk.Button(btn_frame, text='取消', command=dialog.destroy).pack(side=tk.RIGHT, padx=2)

    def _process_bulk_urls(self, urls: list, dialog: tk.Toplevel, info_var: tk.StringVar):
        """处理批量导入的 URL（线程中逐一 fetch_info 并加入队列）"""
        cookie_source = self.settings.get('cookies_from', 'firefox')
        proxy = self.settings.get('proxy', '')
        opts_base = self._get_current_download_opts()

        def worker():
            added = 0
            for i, url in enumerate(urls):
                try:
                    if not dialog.winfo_exists():
                        break
                    self.root.after(0, lambda i=i, u=url: info_var.set(
                        f'[{i + 1}/{len(urls)}] {u[:60]}...'))
                    # 先获取信息以确认链接有效
                    info = self.downloader.fetch_info(url, cookies_from=cookie_source, proxy=proxy)
                    opts = opts_base.copy()
                    opts['title'] = info.title if info else url
                    opts['url'] = url
                    task = self.queue.add_task(url, opts)
                    self._current_task_ids.add(task.id)
                    added += 1
                except Exception:
                    continue

            self.root.after(0, lambda: [
                info_var.set(f'已添加 {added} 个任务到队列'),
                self._process_queue(),
                self.notebook.select(1),
                dialog.destroy() if dialog.winfo_exists() else None,
            ])

        threading.Thread(target=worker, daemon=True).start()

    def _start_download(self):
        """开始下载"""
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning('提示', '请输入视频链接')
            return

        # 获取当前下载选项
        task_opts = self._get_current_download_opts()
        task_opts['title'] = ''

        # 反查 quality key（如果是从质量列表下拉中选择的）
        quality_idx = self.quality_combo.current()
        quality_keys = self.quality_combo['values']
        if quality_idx >= 0 and quality_keys:
            info = self._info_cache.get(url)
            groups = []
            if info and not info.is_playlist:
                groups = info.formats
            task_opts['quality_key'] = self._get_quality_key(quality_idx, groups)

        output_dir = task_opts['output_dir']

        # 确保目录存在
        try:
            os.makedirs(output_dir, exist_ok=True)
        except Exception as e:
            messagebox.showerror('错误', f'无法创建目录:\n{e}')
            return

        # 检查是否播放列表
        info = self._info_cache.get(url)
        if info and info.is_playlist:
            if not messagebox.askyesno('确认下载', f'将下载整个播放列表 "{info.title}"\n共 {info.playlist_count} 个视频\n\n确定继续？'):
                return
            # 逐个添加播放列表视频到队列
            for entry in info.entries:
                opts = task_opts.copy()
                opts['title'] = entry.title
                opts['url'] = entry.webpage_url
                task = self.queue.add_task(entry.webpage_url, opts)
                self._current_task_ids.add(task.id)
        else:
            # 单个视频
            task_opts['title'] = info.title if info else url
            task_opts['url'] = url
            task = self.queue.add_task(url, task_opts)
            self._current_task_ids.add(task.id)

        self.status_var.set(f'已添加 {len(self._current_task_ids)} 个任务到队列')
        self._process_queue()
        self.notebook.select(1)  # 切换到队列页

    def _get_current_download_opts(self) -> dict:
        """从 UI 提取当前下载选项（共享方法，供单次/批量下载使用）"""
        ws = self.subs_var.get()
        return {
            'title': '',
            'url': '',
            'quality_key': self.quality_var.get(),
            'ext': self.format_var.get(),
            'audio_fmt': self.audio_format_var.get(),
            'output_dir': self.path_var.get().strip() or self.settings.get('download_dir', str(Path.home() / 'Downloads')),
            'template': self.template_var.get().strip() or '%(title)s [%(id)s]',
            'embed_thumb': self.embed_thumb_var.get(),
            'write_subs': ws,
            'sub_langs': [s.strip() for s in self.sub_langs_var.get().split(',') if s.strip()] if ws else [],
            'cookies_from': self.settings.get('cookies_from', 'firefox'),
            'proxy': self.settings.get('proxy', ''),
            'limit_speed': self.limit_var.get().strip(),
            'archive_enabled': self.settings.get('archive_enabled', False),
            'archive_file': self.settings.get('archive_file', ''),
            'task_type': 'video',
        }

    def _get_quality_key(self, idx, groups):
        """从 ComboBox 索引反查 quality key"""
        try:
            if groups and 0 <= idx < len(groups):
                return groups[idx].key
        except (IndexError, TypeError):
            pass
        return self.settings.get('default_quality', 'best')

    def _process_queue(self):
        """处理队列中的任务"""
        # 获取当前活跃任务数
        active = self.queue.get_active_tasks()
        max_conc = self.settings.get('max_concurrent', 2)
        available = max_conc - len(active)

        if available <= 0:
            return

        waiting = self.queue.get_waiting_tasks()
        for task in waiting[:available]:
            self._execute_task(task)

    def _execute_task(self, task):
        """执行单个任务"""
        task.status = TaskStatus.DOWNLOADING
        task.start_time = time.time()
        self._queue_update_item(task)
        self.queue._notify_status(task)

        opts = task.options or {}
        quality_key = opts.get('quality_key', 'best')
        ext = opts.get('ext', 'mp4')
        audio_fmt = opts.get('audio_fmt', 'mp3')
        output_dir = opts.get('output_dir', '')
        template = opts.get('template', '%(title)s [%(id)s]')
        embed_thumb = opts.get('embed_thumb', True)
        write_subs = opts.get('write_subs', False)
        sub_langs = opts.get('sub_langs', [])
        cookies_from = opts.get('cookies_from', 'firefox')
        proxy = opts.get('proxy', '')
        limit_speed = opts.get('limit_speed', '')
        archive_enabled = opts.get('archive_enabled', False)
        archive_file = opts.get('archive_file', '')

        def progress_cb(task_id, pct, dl_str, total_str, speed_str, eta_str, filename):
            task.progress = pct
            task.downloaded = dl_str
            task.total = total_str
            task.speed = speed_str
            task.eta = eta_str
            task.filename = filename
            self.root.after(0, lambda: self._queue_update_item(task))

        def status_cb(task_id, status_text):
            if status_text == '完成':
                task.status = TaskStatus.COMPLETED
                task.end_time = time.time()
                # 添加到历史
                record = {
                    'title': opts.get('title', ''),
                    'url': task.url,
                    'quality': quality_key,
                    'format': ext,
                    'size': task.total,
                    'path': output_dir,
                    'filename': task.filename,
                }
                self.history.add(record)
                self.root.after(0, lambda: self._refresh_history())
            elif status_text.startswith('失败'):
                task.status = TaskStatus.FAILED
                task.error = status_text
            elif status_text == '已取消':
                task.status = TaskStatus.CANCELLED
            elif status_text == '合并中...':
                task.status = TaskStatus.MERGING
            elif status_text == '准备中...':
                task.status = TaskStatus.DOWNLOADING

            self.root.after(0, lambda: [
                self._queue_update_item(task),
                self._process_queue(),
                self._update_status_bar()
            ])

        def download_thread():
            try:
                self.downloader.download(
                    url=task.url,
                    output_dir=output_dir,
                    filename_template=template,
                    group_key=quality_key,
                    ext_pref=ext,
                    audio_format=audio_fmt,
                    embed_thumbnail=embed_thumb,
                    write_subs=write_subs,
                    sub_langs=sub_langs,
                    cookies_from=cookies_from,
                    proxy=proxy,
                    limit_speed=limit_speed,
                    archive_enabled=archive_enabled,
                    archive_file=archive_file,
                    progress_callback=progress_cb,
                    status_callback=status_cb,
                    task_id=task.id,
                )
            except Exception as e:
                task.status = TaskStatus.FAILED
                task.error = str(e)
                self.root.after(0, lambda: self._queue_update_item(task))
            finally:
                self.root.after(0, lambda: [
                    self._process_queue(),
                    self._update_status_bar(),
                    self._refresh_history()
                ])

        threading.Thread(target=download_thread, daemon=True).start()

    def _queue_update_item(self, task):
        """更新队列 Treeview 条目（含视觉进度条）"""
        values = (
            task.status.value,
            task.options.get('title', '')[:60],
            self._make_visual_progress(task.progress),
            task.speed,
            f'{task.downloaded} / {task.total}',
            task.filename[:40],
        )
        if self.queue_tree.exists(task.id):
            self.queue_tree.item(task.id, values=values)
        else:
            self.queue_tree.insert('', 'end', iid=task.id, values=values)

    # ==================== 队列操作 ====================

    def _queue_pause_all(self):
        self.queue.pause_all()

    def _queue_resume_all(self):
        self.queue.resume_all()
        self._process_queue()

    def _queue_cancel_selected(self):
        sel = self.queue_tree.selection()
        for item_id in sel:
            task = self.queue.find_task(item_id)
            if not task:
                continue
            self.downloader.cancel(item_id)
            if task.status in (TaskStatus.DOWNLOADING, TaskStatus.WAITING, TaskStatus.PAUSED):
                task.status = TaskStatus.CANCELLED
                self._queue_update_item(task)
        self._process_queue()

    def _cancel_current_download(self):
        """取消当前正在下载的任务（下载页取消按钮）"""
        active = self.queue.get_active_tasks()
        if active:
            task = active[0]
            self.downloader.cancel(task.id)
            task.status = TaskStatus.CANCELLED
            self._queue_update_item(task)
            self._process_queue()
            self._update_status_bar()

    def _queue_remove_selected(self):
        sel = self.queue_tree.selection()
        for item_id in sel:
            task = self.queue.find_task(item_id)
            if task:
                self.downloader.cancel(item_id)
                self.queue.remove_task(item_id)
            if self.queue_tree.exists(item_id):
                self.queue_tree.delete(item_id)

    def _queue_clear_completed(self):
        for item in self.queue_tree.get_children():
            values = self.queue_tree.item(item, 'values')
            if values and values[0] in ('已完成', '已取消', '失败'):
                self.queue_tree.delete(item)
                self.queue.remove_task(item)
        self._update_status_bar()

    def _queue_retry_selected(self):
        """重置失败/已取消的任务为等待中，以便重试"""
        sel = self.queue_tree.selection()
        for item_id in sel:
            task = self.queue.find_task(item_id)
            if not task:
                continue
            if task.status in (TaskStatus.FAILED, TaskStatus.CANCELLED):
                task.status = TaskStatus.WAITING
                task.progress = 0.0
                task.speed = ''
                task.eta = ''
                task.downloaded = '0 B'
                task.total = '未知'
                task.error = ''
                task.start_time = None
                task.end_time = None
                self._queue_update_item(task)
        self._process_queue()

    @staticmethod
    def _make_visual_progress(pct: float, width: int = 12) -> str:
        """生成视觉进度条字符串: '▓▓▓▓▓░░░░░ 45%'"""
        filled = int((pct / 100) * width)
        bar = '▓' * filled + '░' * (width - filled)
        return f'{bar} {pct:.0f}%'

    def _show_queue_menu(self, event):
        item = self.queue_tree.identify_row(event.y)
        if item:
            self.queue_tree.selection_set(item)
            self.queue_menu.post(event.x_root, event.y_root)

    # ==================== 历史操作 ====================

    def _refresh_history(self):
        """刷新历史列表（支持搜索过滤）"""
        keyword = self.history_search_var.get().strip().lower()
        field = self.history_search_field_var.get()

        for item in self.history_tree.get_children():
            self.history_tree.delete(item)

        for record in self.history.get_all():
            # 搜索过滤
            if keyword:
                if field == '标题':
                    if keyword not in record.get('title', '').lower():
                        continue
                elif field == '链接':
                    if keyword not in record.get('url', '').lower():
                        continue
                else:  # 全部
                    haystack = f"{record.get('title', '')} {record.get('url', '')} {record.get('path', '')}"
                    if keyword not in haystack.lower():
                        continue

            self.history_tree.insert('', 'end', iid=record.get('id', ''), values=(
                record.get('timestamp', ''),
                record.get('title', '')[:60],
                record.get('quality', ''),
                record.get('size', ''),
                record.get('url', '')[:50],
                record.get('path', ''),
            ))

    def _clear_history(self):
        if messagebox.askyesno('确认', '确定要清除所有下载历史？'):
            self.history.clear()
            self._refresh_history()

    def _history_redownload(self):
        """从历史重新下载"""
        sel = self.history_tree.selection()
        if not sel:
            return
        item = sel[0]
        values = self.history_tree.item(item, 'values')
        if len(values) >= 5:
            url = values[4]
            self.url_var.set(url)
            self.notebook.select(0)
            self._fetch_info()

    def _history_open_folder(self):
        """打开下载文件夹"""
        sel = self.history_tree.selection()
        if not sel:
            return
        item = sel[0]
        values = self.history_tree.item(item, 'values')
        if len(values) >= 6 and values[5]:
            path = values[5]
            if os.path.isdir(path):
                os.startfile(path)
            else:
                messagebox.showwarning('提示', f'文件夹不存在:\n{path}')

    def _history_delete(self):
        sel = self.history_tree.selection()
        for item_id in sel:
            self.history.remove(item_id)
            if self.history_tree.exists(item_id):
                self.history_tree.delete(item_id)

    def _show_history_menu(self, event):
        item = self.history_tree.identify_row(event.y)
        if item:
            self.history_tree.selection_set(item)
            self.history_menu.post(event.x_root, event.y_root)

    # ==================== 设置 ====================

    def _save_settings(self):
        """保存设置"""
        self.settings.set('download_dir', self.set_path_var.get())
        self.settings.set('filename_template', self.set_template_var.get())
        self.settings.set('default_quality', self.set_quality_var.get())
        self.settings.set('default_format', self.set_format_var.get())
        self.settings.set('audio_format', self.set_audio_var.get())
        self.settings.set('max_concurrent', self.set_concurrent_var.get())
        self.settings.set('proxy', self.set_proxy_var.get())

        cookies_val = self.set_cookies_var.get()
        if cookies_val == '手动(cookies.txt)':
            if self.set_cookies_file_var.get():
                self.settings.set('cookies_from', self.set_cookies_file_var.get())
            else:
                self.settings.set('cookies_from', 'none')
        else:
            self.settings.set('cookies_from', cookies_val)

        self.settings.set('sub_langs', self.set_subs_var.get())
        self.settings.set('embed_thumbnail', self.set_embed_var.get())
        self.settings.set('archive_enabled', self.archive_enabled_var.get())
        self.settings.set('archive_file', self.archive_file_var.get())
        self.settings.set('theme', self.theme_var.get())

        # 同步到下载页面
        self.path_var.set(self.settings.get('download_dir', ''))
        self.template_var.set(self.settings.get('filename_template', ''))

        # 更新队列并发数
        self.queue.set_max_concurrent(self.settings.get('max_concurrent', 2))

        # 主题
        if self.theme_var.get() != self.settings.data.get('theme'):
            setup_styles(self.theme_var.get())

        messagebox.showinfo('提示', '设置已保存')

    def _reset_settings(self):
        """恢复默认设置"""
        if messagebox.askyesno('确认', '恢复所有设置为默认值？'):
            self.settings.data = dict(DEFAULT_SETTINGS)
            self.settings.save()
            # 刷新设置页面
            self.set_path_var.set(self.settings.get('download_dir', ''))
            self.set_template_var.set(self.settings.get('filename_template', ''))
            self.set_quality_var.set(self.settings.get('default_quality', 'best'))
            self.set_format_var.set(self.settings.get('default_format', 'mp4'))
            self.set_audio_var.set(self.settings.get('audio_format', 'mp3'))
            self.set_concurrent_var.set(self.settings.get('max_concurrent', 2))
            self.set_proxy_var.set(self.settings.get('proxy', ''))
            self.set_cookies_var.set(self.settings.get('cookies_from', 'firefox'))
            self.set_subs_var.set(self.settings.get('sub_langs', 'zh-Hans,en'))
            self.set_embed_var.set(self.settings.get('embed_thumbnail', True))
            self.theme_var.set(self.settings.get('theme', 'light'))
            messagebox.showinfo('提示', '已恢复默认设置')

    def _schedule_poll(self):
        """定时刷新 UI"""
        if not self._poll_active:
            return

        # 更新进度条（如果当前下载页面有活跃下载）
        active_tasks = self.queue.get_active_tasks()
        merging_tasks = [t for t in self.queue.get_all_tasks() if t.status == TaskStatus.MERGING]
        completed = [t for t in self.queue.get_all_tasks() if t.status == TaskStatus.COMPLETED]

        if active_tasks:
            task = active_tasks[0]
            self.progress_var.set(task.progress)
            self.progress_text_var.set(f'{task.progress:.1f}% | {task.speed} | ETA: {task.eta}')
            self.download_btn.config(text='⏳ 下载中...', state='disabled')
            self.cancel_dl_btn.config(state='normal')
        elif merging_tasks:
            task = merging_tasks[0]
            self.progress_text_var.set('正在合并音视频...')
            self.download_btn.config(text='⏳ 合并中...', state='disabled')
            self.cancel_dl_btn.config(state='disabled')
        elif completed:
            self.progress_var.set(100)
            self.progress_text_var.set('已完成')
            self.download_btn.config(text='⬇ 开始下载', state='normal')
            self.cancel_dl_btn.config(state='disabled')
        else:
            self.cancel_dl_btn.config(state='disabled')

        # 更新状态栏
        counts = {}
        for t in self.queue.get_all_tasks():
            s = t.status.value
            counts[s] = counts.get(s, 0) + 1
        status_parts = [f'{k}: {v}' for k, v in counts.items()]
        if status_parts:
            self.status_var.set('  |  '.join(status_parts))
        else:
            self.status_var.set('就绪')

        self.root.after(self._poll_interval, self._schedule_poll)

    def _update_status_bar(self):
        """更新状态栏"""
        counts = {}
        for t in self.queue.get_all_tasks():
            s = t.status.value
            counts[s] = counts.get(s, 0) + 1
        status_parts = [f'{k}: {v}' for k, v in counts.items()]
        if status_parts:
            self.status_var.set('  |  '.join(status_parts))
        else:
            self.status_var.set('就绪')

    def _open_download_dir(self):
        download_dir = self.settings.get('download_dir', str(Path.home() / 'Downloads'))
        if os.path.isdir(download_dir):
            os.startfile(download_dir)

    def _show_about(self):
        messagebox.showinfo('关于', 'YouTube Downloader v1.0\n\n'
                                    '基于 yt-dlp + Python tkinter\n'
                                    '支持下载 YouTube 视频和播放列表\n\n'
                                    'https://github.com/yt-dlp/yt-dlp')

    def _on_close(self):
        """关闭窗口"""
        # 保存窗口状态
        self._poll_active = False
        geo = self.root.geometry()
        # 解析 "WxH+X+Y"
        try:
            parts = geo.split('+')
            size_part = parts[0]
            if len(parts) >= 3:
                x, y = parts[1], parts[2]
                self.settings.set('window_size', size_part)
                self.settings.set('window_position', f'{x}+{y}')
        except Exception:
            pass

        if self.queue.get_active_tasks():
            if messagebox.askyesno('确认退出', '有正在下载的任务，确定退出？\n进行中的任务将被中断。'):
                self.downloader.cancel_all()
                self.root.destroy()
        else:
            self.root.destroy()

    def run(self):
        """运行应用"""
        self.root.mainloop()


if __name__ == '__main__':
    app = App()
    app.run()
