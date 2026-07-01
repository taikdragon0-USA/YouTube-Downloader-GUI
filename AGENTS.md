 # 仓库指南
 
 ## 项目结构与模块组织
 
 本项目是一个基于 Python 3 的桌面应用，使用 `tkinter` 和 `yt-dlp` 实现 YouTube 视频下载功能。
 
 ```
 YouTubeDownloader/
   main.py          # 入口文件 —— 初始化并启动 App
   app.py           # 主 GUI：下载页、队列页、历史页、设置页
   downloader.py    # 核心下载模块，封装 yt-dlp（VideoInfo, FormatGroup, Downloader）
   queue.py         # 下载队列管理（DownloadTask, DownloadQueue, TaskStatus）
   requirements.txt # Python 依赖（yt-dlp, pillow）
   settings.json    # 用户偏好设置（自动生成）
   history.json     # 下载历史记录（自动生成）
 ```
 
 各模块职责单一。`app.py` 负责所有 UI 布局和事件绑定；`downloader.py` 处理视频信息提取和下载执行；`queue.py` 管理任务生命周期和并发控制。
 
 ## 构建、测试与开发命令
 
 **运行应用：**
 ```
 python main.py
 ```
 **安装依赖：**
 ```
 pip install -r requirements.txt
 ```
 无需构建步骤。项目目前没有测试套件或代码格式化工具，欢迎贡献者随项目增长逐步补充。
 
 ## 编码风格与命名规范
 
 - **缩进：** 4 个空格，不使用制表符。
 - **命名：** 函数、方法和变量使用 `snake_case`；类名使用 `PascalCase`；模块级常量使用 `UPPER_SNAKE_CASE`。
 - **导入顺序：** 标准库 → 第三方库 → 本地模块，每组之间空一行。
 - **字符串：** 短标识符优先使用单引号；文档字符串使用三重双引号。
 - **未配置自动格式化工具或 linter**，请手动遵循 PEP 8 规范。
 
 ## 测试指南
 
 项目目前尚未包含测试套件。添加测试时：
 - 使用 `unittest` 或 `pytest`。
 - 测试文件放在项目根目录的 `tests/` 文件夹下。
 - 测试文件命名为 `test_<模块名>.py`（如 `test_downloader.py`、`test_queue.py`）。
 - 测试函数命名为 `test_<场景>`。
 - 运行测试：`python -m unittest discover tests` 或 `pytest`。
 
 ## 提交与 Pull Request 规范
 
 项目目前尚未纳入版本控制。引入 Git 后：
 - 使用约定式提交：`feat:`、`fix:`、`refactor:`、`docs:`、`chore:`。
 - 提交信息主题行不超过 72 个字符。
 - Pull request 应包含变更说明、相关截图（如涉及 UI 改动），以及人工测试情况。
 
 ## 配置说明
 
 - **设置** 保存在项目根目录的 `settings.json` 中，采用扁平的键值结构，schema 定义在 `app.py` 的 `DEFAULT_SETTINGS` 中。
 - **下载历史** 保存在 `history.json` 中（最多保留 200 条记录）。
 - **Cookie：** 应用可通过 yt-dlp 的 `cookiesfrombrowser` 选项从浏览器（Firefox、Chrome、Edge 等）导入 cookie，或使用手动指定的 `cookies.txt` 文件。
 - **依赖：** 格式合并和后处理依赖系统中可用的 `ffmpeg`。
