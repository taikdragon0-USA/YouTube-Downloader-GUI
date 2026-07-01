<div align="center">
  <h1>🎬 YouTube Downloader</h1>
  <p><strong>基于 yt-dlp + Python tkinter 的 YouTube 视频下载桌面应用</strong></p>
  <p>
    <img src="https://img.shields.io/badge/Python-3.8+-blue" alt="Python">
    <img src="https://img.shields.io/badge/yt--dlp-2026.06+-green" alt="yt-dlp">
    <img src="https://img.shields.io/badge/license-MIT-lightgrey" alt="License">
  </p>
  <p>🇨🇳 全中文界面 · 无需配置 · 开箱即用</p>
</div>

---

## 📸 功能截图

*(运行 `python main.py` 即可查看完整界面)*

---

## ✨ 功能特性

| 功能 | 说明 |
|------|------|
| 🔗 **自动嗅探** | 粘贴链接后自动提取视频信息（400ms 防抖） |
| 📋 **视频信息展示** | 标题、时长、上传者、播放量、缩略图 |
| 🎞️ **格式/质量选择** | 8 种质量分组：Best / 4K / 2K / 1080p / 720p / 480p / 360p / 仅音频 |
| 📦 **封装格式** | mp4 / webm / mkv |
| 🎵 **音频提取** | mp3 / m4a / opus / wav / flac |
| 📁 **下载队列** | 多任务排队，可暂停/恢复/取消 |
| ⚡ **并发下载** | 支持同时下载任务数设置（1-5） |
| 📑 **播放列表** | 支持整张播放列表下载 |
| 📜 **下载历史** | 记录下载信息，可一键重新下载 |
| 🖼️ **缩略图嵌入** | 下载后自动嵌入视频缩略图与元数据 |
| 📝 **字幕下载** | 选择语言自动下载字幕 |
| 🚀 **速度限制** | 可限制下载速度 |
| 🌐 **代理支持** | 支持 HTTP 代理 |
| 🍪 **Cookie 认证** | 自动从 Firefox / Chrome / Edge 等浏览器导入 Cookie |
| 🌗 **主题切换** | 浅色 / 深色主题 |
| ⚙️ **设置持久化** | 所有偏好设置自动保存 |

---

## 📥 安装部署

### 前置要求

| 组件 | 最低版本 | 作用 |
|------|---------|------|
| Python | 3.8 | 运行环境 |
| ffmpeg | 任意 | 音视频合并与格式转换 |
| Node.js | 任意 | YouTube 验证码解析（n-challenge） |

### 快速安装

#### 方式一：自动检测安装（推荐）

```bash
# 1. 进入项目目录
cd YouTube-Downloader-GUI

# 2. 运行自动检测脚本（自动安装 Python 依赖）
python setup.py
```

#### 方式二：手动安装

```bash
# 1. 安装 Python 依赖
pip install yt-dlp pillow

# 2. 安装 ffmpeg（Windows）
winget install ffmpeg

# 3. 安装 ffmpeg（macOS）
brew install ffmpeg

# 4. 安装 ffmpeg（Linux）
sudo apt install ffmpeg

# 5. 安装 Node.js（Windows）
winget install OpenJS.NodeJS

# 6. 安装 Node.js（macOS / Linux）
brew install node       # macOS
sudo apt install nodejs # Linux
```

> **💡 提示：** Windows 用户如果不想安装 Node.js，也可以改用 `cookiesfrombrowser` 方式来解析视频，但推荐安装以获得最佳兼容性。

---

## 🚀 运行

```bash
python main.py
```

就这么简单，无需额外参数。

---

## 🎯 使用教程

### 下载单个视频

1. 打开应用，在 **视频链接** 输入框粘贴 YouTube 链接
2. 等待 400ms 自动提取视频信息（或点击 **获取信息** 按钮）
3. 在 **视频质量** 下拉框选择清晰度
4. 确认或修改 **保存路径** 和 **文件名模板**
5. 点击 **⬇ 开始下载**
6. 实时查看进度条、速度、ETA

### 下载播放列表

1. 粘贴播放列表链接，应用会自动识别
2. 会弹出确认对话框询问是否下载整个列表
3. 确认后所有视频会依次加入下载队列

### 管理下载队列

- **队列页面** 可查看所有任务状态
- 支持 **暂停 / 恢复 / 取消** 单个或全部任务
- 下载完成后可 **清除已完成** 条目

### Cookie 设置

部分视频需要登录后才能下载，请确保：

1. 打开 **设置 → 进阶设置**
2. **Cookie 来源** 选择你使用的浏览器（Firefox、Chrome 等）
3. 确保对应浏览器已登录 YouTube

---

## ⚙️ 配置说明

设置项保存在项目目录下的 `settings.json` 中，也可在 GUI 的 **设置页面** 调整：

| 配置 | 默认值 | 说明 |
|------|--------|------|
| 默认下载路径 | `~/Downloads` | 下载文件保存位置 |
| 文件名模板 | `%(title)s [%(id)s]` | 支持 yt-dlp 模板变量 |
| 默认质量 | `best` | best / 2160 / 1440 / 1080 / 720 / 480 / 360 / audio |
| 默认格式 | `mp4` | mp4 / webm / mkv |
| 音频格式 | `mp3` | mp3 / m4a / opus / wav / flac |
| 并行下载数 | 2 | 同时下载任务数（1-5） |
| Cookie 来源 | `firefox` | 自动从浏览器提取 |
| 嵌入缩略图 | ✅ | 下载后自动嵌入 |

---

## 🏗️ 项目结构

```
YouTube-Downloader-GUI/
├── main.py          # 入口文件
├── app.py           # 主 GUI（下载/队列/历史/设置 四页）
├── downloader.py    # 核心下载模块（封装 yt-dlp Python API）
├── queue.py         # 下载队列管理（并发控制、暂停/恢复/取消）
├── setup.py         # 自动环境检测与依赖安装脚本
├── requirements.txt # Python 依赖清单
├── settings.json    # 用户偏好设置（自动生成）
├── history.json     # 下载历史记录（自动生成）
└── CLAUDE.md        # AI 辅助开发指南
```

### 模块职责

| 模块 | 职责 |
|------|------|
| `main.py` | 应用入口，初始化并启动 App |
| `app.py` | 所有 GUI 布局、事件绑定、设置和历史持久化 |
| `downloader.py` | 视频信息获取、格式分类、下载执行、进度回调 |
| `queue.py` | 任务生命周期管理、并发控制（Semaphore）、暂停/恢复信号 |

---

## 🔧 常见问题

### ❓ "Requested format is not available"

- 确保已安装 **Node.js**（用于解析 YouTube 加密格式）
- 可在设置中切换到 **仅音频** 模式下载后再用其他工具转码

### ❓ "Sign in to confirm" / 需要登录

- 进入 **设置页面**，将 Cookie 来源改为你已登录 YouTube 的浏览器
- 确保该浏览器当前已登录 Google 账号

### ❓ ffmpeg not found

- 确保 ffmpeg 已安装并在系统 PATH 中
- Windows 用户: `winget install ffmpeg`
- macOS 用户: `brew install ffmpeg`
- Linux 用户: `sudo apt install ffmpeg`

### ❓ 下载速度慢

- 在下载页面右侧填入 **速度限制**（单位 KB/s）取消限制
- 或在设置中配置代理

---

## 📄 许可证

本项目基于 [MIT License](LICENSE) 开源。

## 🙏 致谢

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) — 强大的视频下载引擎
- [Pillow](https://python-pillow.org/) — Python 图像处理库
