"""
YouTube Downloader - Core downloader module
封装 yt_dlp Python API，提供视频信息获取、格式分类和下载功能
"""

import os
import re
import shutil
import threading
from urllib.parse import urlparse, parse_qs
import yt_dlp


class VideoInfo:
    """视频信息数据类"""
    def __init__(self, data: dict):
        self.raw = data
        self.id = data.get('id', '')
        self.title = data.get('title', '未知标题')
        self.duration = data.get('duration', 0)  # seconds
        self.uploader = data.get('uploader', data.get('channel', '未知'))
        self.upload_date = data.get('upload_date', '')
        self.description = data.get('description', '')
        self.thumbnail = data.get('thumbnail', '')
        self.webpage_url = data.get('webpage_url', '')
        self.view_count = data.get('view_count', 0)
        self.like_count = data.get('like_count', 0)
        self.is_playlist = data.get('_type') == 'playlist'
        self.playlist_count = 0
        self.entries = []
        self.formats = []

    @property
    def duration_str(self):
        m, s = divmod(int(self.duration), 60)
        h, m = divmod(m, 60)
        if h > 0:
            return f"{h}:{m:02d}:{s:02d}"
        return f"{m}:{s:02d}"

    @property
    def filesize_str(self):
        fmt = self.formats
        if fmt:
            size = fmt[0].get('filesize') or fmt[0].get('filesize_approx', 0)
            if size:
                for unit in ['B', 'KB', 'MB', 'GB']:
                    if size < 1024:
                        return f"{size:.1f} {unit}"
                    size /= 1024
        return '未知'


class FormatGroup:
    """格式分组"""
    LABELS = {
        'best': '最佳质量 (自动)',
        '2160': '4K (2160p)',
        '1440': '2K (1440p)',
        '1080': '1080p (全高清)',
        '720': '720p (高清)',
        '480': '480p (标清)',
        '360': '360p',
        'audio': '仅音频',
    }

    def __init__(self, key: str, formats: list):
        self.key = key
        self.label = self.LABELS.get(key, key)
        self.formats = formats

    def __repr__(self):
        return f"{self.label} ({len(self.formats)} 个格式)"


def extract_video_id(url: str) -> str:
    """从 URL 中提取视频 ID"""
    parsed = urlparse(url)
    if parsed.hostname in ('youtu.be',):
        return parsed.path.lstrip('/').split('?')[0]
    if parsed.hostname in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
        if parsed.path == '/watch':
            return parse_qs(parsed.query).get('v', [None])[0]
        # /embed/xxx or /shorts/xxx
        parts = parsed.path.strip('/').split('/')
        if len(parts) >= 2 and parts[0] in ('embed', 'shorts', 'v'):
            return parts[1]
    return ''


def is_valid_url(url: str) -> bool:
    """检查是否为有效的 YouTube URL"""
    vid = extract_video_id(url)
    return bool(vid) or 'youtube.com/playlist' in url or 'youtu.be' in url


class Downloader:
    """核心下载器，封装 yt_dlp"""

    def __init__(self):
        self._cancel_events = {}
        self._lock = threading.Lock()

    @staticmethod
    def _find_ffmpeg() -> str:
        """自动检测 ffmpeg 位置 — 优先 PATH，其次常见安装路径"""
        ffmpeg = shutil.which('ffmpeg')
        if ffmpeg:
            return ffmpeg
        # Windows 常见安装路径
        common_paths = [
            os.path.expandvars(r'%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe'),
            r'C:\ProgramData\chocolatey\bin\ffmpeg.exe',
            r'C:\Program Files\ffmpeg\bin\ffmpeg.exe',
            r'C:\ffmpeg\bin\ffmpeg.exe',
        ]
        for p in common_paths:
            if os.path.exists(p):
                return p
        # macOS / Linux
        for p in ['/usr/local/bin/ffmpeg', '/usr/bin/ffmpeg', '/opt/homebrew/bin/ffmpeg']:
            if os.path.exists(p):
                return p
        return None

    def _get_base_opts(self):
        """获取基础 yt_dlp 选项"""
        return {
            'quiet': True,
            'no_warnings': True,
            'extract_flat': False,
            'no_color': True,
            'ignoreerrors': True,
            'noprogress': True,
            'js_runtimes': {'node': {}},
        }

    def fetch_info(self, url: str, cookies_from: str = 'firefox', proxy: str = '') -> VideoInfo:
        """获取视频/播放列表信息"""
        opts = self._get_base_opts()

        # Cookie 支持 - 浏览器或文件
        if cookies_from and cookies_from != 'none':
            if cookies_from in ('firefox', 'chrome', 'edge', 'brave', 'opera', 'safari'):
                opts['cookiesfrombrowser'] = (cookies_from,)
            else:
                opts['cookiefile'] = cookies_from

        if proxy:
            opts['proxy'] = proxy

        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if info is None:
                raise ValueError('无法获取视频信息，可能需要 Cookie 认证')
            video = VideoInfo(info)
            # 如果是播放列表，展开条目
            if video.is_playlist:
                entries = info.get('entries', [])
                video.playlist_count = len(entries)
                video.entries = [VideoInfo(e) for e in entries if e]
            else:
                video.formats = self._classify_formats(info.get('formats', []))
            return video

    def get_formats_for_url(self, url: str) -> list:
        """获取格式列表（按质量分组）"""
        info = self.fetch_info(url)
        if not info.is_playlist:
            return info.formats
        return []

    def get_playlist_videos(self, url: str) -> list:
        """获取播放列表中所有视频"""
        info = self.fetch_info(url)
        if info.is_playlist:
            return info.entries
        return [info]

    def _classify_formats(self, formats: list) -> list:
        """将视频格式按质量/类型分类"""
        if not formats:
            return []

        best_group = []
        video_groups = {'2160': [], '1440': [], '1080': [], '720': [], '480': [], '360': []}
        audio_only = []

        for fmt in formats:
            vcodec = fmt.get('vcodec', 'none')
            acodec = fmt.get('acodec', 'none')
            height = fmt.get('height', 0)
            ext = fmt.get('ext', '')
            filesize = fmt.get('filesize') or fmt.get('filesize_approx', 0)

            # 仅音频
            if vcodec == 'none' and acodec != 'none':
                audio_only.append(fmt)
                continue

            # 视频+音频 (或仅视频)
            if vcodec != 'none':
                # 按高度分组
                for threshold in ['2160', '1440', '1080', '720', '480', '360']:
                    th = int(threshold)
                    if height >= th:
                        video_groups[threshold].append(fmt)
                        break
                best_group.append(fmt)

        groups = []
        # 最佳质量
        if best_group:
            groups.append(FormatGroup('best', best_group))
        # 按清晰度
        for key in ['2160', '1440', '1080', '720', '480', '360']:
            if video_groups[key]:
                groups.append(FormatGroup(key, video_groups[key]))
        # 仅音频
        if audio_only:
            groups.append(FormatGroup('audio', audio_only))

        return groups

    def _format_selector(self, group_key: str, ext_pref: str = 'mp4', audio_format: str = 'mp3'):
        """根据选择的组和格式生成 yt_dlp 格式选择器字符串"""
        if group_key == 'audio':
            return f'bestaudio[ext={audio_format}]/bestaudio'
        elif group_key == 'best':
            return f'bestvideo+bestaudio/best'
        else:
            height = int(group_key)
            return f'bestvideo[height<={height}]+bestaudio/best[height<={height}]/best'

    def download(self, url: str, output_dir: str, filename_template: str = '%(title)s [%(id)s]',
                 group_key: str = 'best', ext_pref: str = 'mp4', audio_format: str = 'mp3',
                 embed_thumbnail: bool = False, write_subs: bool = False,
                 sub_langs: list = None, cookies_from: str = '',
                 proxy: str = '', progress_callback=None, status_callback=None,
                 task_id: str = '', limit_speed: str = '',
                 archive_enabled: bool = False, archive_file: str = '') -> bool:
        """
        下载视频
        返回 True 表示成功，False 表示被取消
        """
        cancel_event = threading.Event()
        with self._lock:
            self._cancel_events[task_id] = cancel_event

        try:
            format_spec = self._format_selector(group_key, ext_pref, audio_format)

            # 移除已有后缀
            if filename_template.endswith(('.mp4', '.webm', '.mkv', '.mp3', '.m4a', '.opus', '.wav')):
                filename_template = os.path.splitext(filename_template)[0]

            outtmpl = os.path.join(output_dir, f"{filename_template}.%(ext)s")

            postprocessors = []
            if group_key == 'audio':
                postprocessors.append({
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': audio_format,
                })

            if embed_thumbnail:
                postprocessors.append({
                    'key': 'EmbedThumbnail',
                })
                postprocessors.append({
                    'key': 'FFmpegMetadata',
                    'add_metadata': True,
                })

            if write_subs and sub_langs:
                postprocessors.append({
                    'key': 'FFmpegEmbedSubtitle',
                })

            ydl_opts = {
                'format': format_spec,
                'outtmpl': outtmpl,
                'quiet': True,
                'no_warnings': True,
                'ignoreerrors': True,
                'noprogress': True,
                'writethumbnail': embed_thumbnail,
                'postprocessors': postprocessors,
                'writesubtitles': write_subs,
                'writeautomaticsub': write_subs,
                'subtitleslangs': sub_langs if sub_langs else [],
                'merge_output_format': ext_pref,
                'consoletitle': False,
                'js_runtimes': {'node': {}},
            }

            # ffmpeg 自动检测
            ffmpeg_path = self._find_ffmpeg()
            if ffmpeg_path:
                ydl_opts['ffmpeg_location'] = ffmpeg_path

            # Cookie
            if cookies_from and cookies_from != 'none':
                if cookies_from in ('firefox', 'chrome', 'edge', 'brave', 'opera', 'safari'):
                    ydl_opts['cookiesfrombrowser'] = (cookies_from,)
                else:
                    ydl_opts['cookiefile'] = cookies_from

            # Proxy
            if proxy:
                ydl_opts['proxy'] = proxy

            # Speed limit
            if limit_speed:
                try:
                    ydl_opts['ratelimit'] = int(limit_speed) * 1024  # KB to bytes
                except ValueError:
                    pass

            # Download archive
            if archive_enabled:
                archive_path = archive_file or os.path.join(
                    os.path.dirname(os.path.abspath(__file__)), 'archive.txt')
                ydl_opts['download_archive'] = archive_path

            last_status = {}

            def progress_hook(d):
                nonlocal last_status
                if cancel_event.is_set():
                    raise Exception('下载已取消')

                status = d.get('status', '')
                if status == 'downloading':
                    total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
                    downloaded = d.get('downloaded_bytes', 0)
                    speed = d.get('speed', 0)
                    eta = d.get('eta', 0)

                    if total > 0:
                        pct = (downloaded / total) * 100
                    else:
                        pct = 0

                    # 计算速度字符串
                    speed_str = ''
                    if speed:
                        if speed >= 1024 * 1024:
                            speed_str = f'{speed / 1024 / 1024:.1f} MB/s'
                        elif speed >= 1024:
                            speed_str = f'{speed / 1024:.1f} KB/s'
                        else:
                            speed_str = f'{int(speed)} B/s'

                    # ETA 字符串
                    eta_str = ''
                    if eta:
                        m, s = divmod(int(eta), 60)
                        h, m = divmod(m, 60)
                        if h > 0:
                            eta_str = f'{h}:{m:02d}:{s:02d}'
                        else:
                            eta_str = f'{m}:{s:02d}'

                    # 大小字符串
                    dl_str = ''
                    if downloaded:
                        if downloaded >= 1024 * 1024:
                            dl_str = f'{downloaded / 1024 / 1024:.1f} MB'
                        elif downloaded >= 1024:
                            dl_str = f'{downloaded / 1024:.1f} KB'
                        else:
                            dl_str = f'{int(downloaded)} B'

                    total_str = ''
                    if total:
                        if total >= 1024 * 1024:
                            total_str = f'{total / 1024 / 1024:.1f} MB'
                        elif total >= 1024:
                            total_str = f'{total / 1024:.1f} KB'
                        else:
                            total_str = f'{int(total)} B'

                    if progress_callback:
                        filename = d.get('filename', '')
                        progress_callback(task_id, pct, dl_str, total_str, speed_str, eta_str, os.path.basename(filename))

                elif status == 'finished':
                    if status_callback:
                        status_callback(task_id, '合并中...')

                last_status = d

            ydl_opts['progress_hooks'] = [progress_hook]

            if status_callback:
                status_callback(task_id, '准备中...')

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])

            if status_callback:
                if cancel_event.is_set():
                    status_callback(task_id, '已取消')
                    return False
                status_callback(task_id, '完成')

            return True

        except Exception as e:
            if cancel_event.is_set():
                if status_callback:
                    status_callback(task_id, '已取消')
                return False
            if status_callback:
                status_callback(task_id, f'失败: {str(e)[:80]}')
            return False
        finally:
            with self._lock:
                self._cancel_events.pop(task_id, None)

    def cancel(self, task_id: str):
        """取消指定下载任务"""
        with self._lock:
            event = self._cancel_events.get(task_id)
            if event:
                event.set()

    def cancel_all(self):
        """取消所有下载任务"""
        with self._lock:
            for event in self._cancel_events.values():
                event.set()
            self._cancel_events.clear()
