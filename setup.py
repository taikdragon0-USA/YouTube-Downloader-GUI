# -*- coding: utf-8 -*-
"""
YouTube Downloader - 环境依赖自动检测安装脚本

自动检查并安装本项目所需的运行环境依赖：
  1. Python 版本
  2. pip 包（yt-dlp、pillow）
  3. ffmpeg（用于音视频合并）
  4. Node.js（用于 YouTube 验证码解析）

用法:
    python setup.py
"""

import subprocess
import sys
import os
import platform
import shutil
import importlib
import textwrap


# ========== 工具函数 ==========

def print_header(text: str):
    print(f"\n{'=' * 60}")
    print(f"  {text}")
    print(f"{'=' * 60}")


def print_step(text: str):
    print(f"  >> {text}")


def print_ok(text: str):
    print(f"  [✓] {text}")


def print_skip(text: str):
    print(f"  [-] {text}")


def print_fail(text: str):
    print(f"  [✗] {text}")


def run_cmd(cmd: list, capture: bool = True) -> tuple:
    """运行命令，返回 (ok, stdout)"""
    try:
        r = subprocess.run(cmd, capture_output=capture, text=True, timeout=30)
        ok = r.returncode == 0
        out = r.stdout.strip() if r.stdout else ""
        err = r.stderr.strip() if r.stderr else ""
        return ok, out if ok else err
    except FileNotFoundError:
        return False, ""
    except subprocess.TimeoutExpired:
        return False, "timeout"


def check_pip_package(name: str, install_name: str = None) -> bool:
    """检查 pip 包是否已安装，未安装则自动安装"""
    try:
        importlib.import_module(name.replace("-", "_"))
        print_ok(f"{name} 已安装")
        return True
    except ImportError:
        print_step(f"正在安装 {name}...")
        ok, out = run_cmd([sys.executable, "-m", "pip", "install", install_name or name, "-q"])
        if ok:
            print_ok(f"{name} 安装成功")
            return True
        else:
            print_fail(f"{name} 安装失败: {out}")
            return False


def which(name: str) -> str:
    """查找可执行文件路径"""
    return shutil.which(name) or ""


# ========== 检查项 ==========

def check_python():
    print_header("检查 Python")
    v = sys.version_info
    print_ok(f"Python {v.major}.{v.minor}.{v.micro} ({platform.architecture()[0]})")
    if v.major < 3 or (v.major == 3 and v.minor < 8):
        print_fail("需要 Python >= 3.8")
        return False
    return True


def check_pip():
    print_header("检查 pip")
    ok, out = run_cmd([sys.executable, "-m", "pip", "--version"])
    if ok:
        version = out.split(",")[0] if "," in out else out
        print_ok(f"pip: {version}")
        return True
    else:
        print_fail("pip 不可用")
        return False


def check_pip_packages():
    """检查并安装 Python 依赖"""
    print_header("检查 Python 依赖包")

    deps = [
        ("yt-dlp", None),
        ("PIL", "pillow"),
    ]
    all_ok = True
    for import_name, install_name in deps:
        if not check_pip_package(import_name, install_name):
            all_ok = False
    return all_ok


def check_ffmpeg():
    print_header("检查 ffmpeg")
    path = which("ffmpeg")
    if path:
        ok, out = run_cmd(["ffmpeg", "-version"])
        if ok:
            first_line = out.split("\n")[0] if "\n" in out else out
            print_ok(f"{first_line}")
            print_ok(f"路径: {path}")
            return True

    print_fail("ffmpeg 未安装")

    system = platform.system()
    if system == "Windows":
        print(textwrap.dedent("""\
            推荐安装方式：
              方案 A — winget (推荐):
                在终端执行: winget install ffmpeg

              方案 B — 手动下载:
                1. 打开 https://ffmpeg.org/download.html
                2. 下载 Windows 版本
                3. 解压后将 bin/ 目录添加到系统 PATH

              方案 C — Chocolatey:
                  choco install ffmpeg
        """))
    elif system == "Linux":
        print("  请使用包管理器安装: sudo apt install ffmpeg  (或 brew install ffmpeg)")
    elif system == "Darwin":
        print("  请使用: brew install ffmpeg")
    return False


def check_node():
    print_header("检查 Node.js")
    path = which("node")
    if path:
        ok, out = run_cmd(["node", "--version"])
        if ok:
            print_ok(f"Node.js {out}")
            print_ok(f"路径: {path}")
            return True

    print_fail("Node.js 未安装（YouTube 解析可能需要）")
    system = platform.system()
    if system == "Windows":
        print("  推荐: 在终端执行 winget install OpenJS.NodeJS")
    elif system == "Linux":
        print("  请使用: sudo apt install nodejs")
    elif system == "Darwin":
        print("  请使用: brew install node")
    return False


def check_git():
    """检查 git（仅提示，非必需）"""
    path = which("git")
    if path:
        print_ok(f"git 已安装")
    else:
        print_skip("git 未安装（仅开发需要，不影响运行）")


# ========== 主流程 ==========

def main():
    print()
    print("  ╔══════════════════════════════════════════╗")
    print("  ║   YouTube Downloader - 环境检测脚本      ║")
    print("  ╚══════════════════════════════════════════╝")
    print(f"  工作目录: {os.getcwd()}")
    print()

    results = {}

    results["python"] = check_python()
    results["pip"] = check_pip()
    results["packages"] = check_pip_packages() if results["pip"] else False
    results["ffmpeg"] = check_ffmpeg()
    results["node"] = check_node()
    check_git()

    # 汇总
    print(f"\n{'=' * 60}")
    print("  检查汇总")
    print(f"{'=' * 60}")

    all_pass = True
    for key, name in [
        ("python", "Python"),
        ("pip", "pip"),
        ("packages", "Python 依赖包"),
        ("ffmpeg", "ffmpeg"),
        ("node", "Node.js"),
    ]:
        status = results.get(key, False)
        ok_char = "✓" if status else "✗"
        print(f"  [{ok_char}] {name}")
        if not status:
            all_pass = False

    print()
    if all_pass:
        print("  ✅ 所有依赖已就绪！")
        print(f"\n  运行应用: python main.py")
    else:
        print("  ⚠️  部分依赖缺失，请按上方提示安装后重试")
        print(f"\n  pip 依赖已安装的话，可直接运行: python main.py")
    print()


if __name__ == "__main__":
    main()
