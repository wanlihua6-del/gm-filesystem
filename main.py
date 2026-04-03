#!/usr/bin/env python3
"""
国密安全文件传输系统 - 启动入口
"""

import sys
import os
import subprocess

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    print("=" * 50)
    print("  国密安全文件传输系统")
    print("=" * 50)
    print("\n请选择启动模式：")
    print("  1. 启动服务器")
    print("  2. 启动图形界面客户端（GUI）")
    print("  3. 启动命令行客户端（CLI）")
    print("  0. 退出")

    choice = input("\n请输入选项: ").strip()

    root = os.path.dirname(os.path.abspath(__file__))

    if choice == "1":
        print("\n正在启动服务器...")
        subprocess.run([sys.executable, os.path.join(root, "server", "server.py")])
    elif choice == "2":
        print("\n正在启动图形界面客户端...")
        subprocess.run([sys.executable, os.path.join(root, "gui.py")])
    elif choice == "3":
        print("\n正在启动命令行客户端...")
        subprocess.run([sys.executable, os.path.join(root, "client", "client.py")])
    elif choice == "0":
        sys.exit(0)
    else:
        print("无效的选项")
        sys.exit(1)


if __name__ == "__main__":
    main()
