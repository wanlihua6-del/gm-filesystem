#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
客户端入口脚本 - 使用 PyQt6 界面
"""

import sys
import os

# 将项目根目录添加到 Python 路径中，并固定当前工作目录。
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if os.getcwd() != PROJECT_ROOT:
    os.chdir(PROJECT_ROOT)
sys.path.insert(0, PROJECT_ROOT)

from run_client_qt import QtClientApp

if __name__ == "__main__":
    app = QtClientApp()
    app.start()