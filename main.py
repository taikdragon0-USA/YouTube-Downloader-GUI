#!/usr/bin/env python3
"""
YouTube Downloader GUI
基于 yt-dlp + Python tkinter 的 YouTube 视频下载桌面应用

使用方法:
    python main.py
"""

import sys
import os

# 确保当前目录在 path 中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import App


def main():
    app = App()
    app.run()


if __name__ == '__main__':
    main()
