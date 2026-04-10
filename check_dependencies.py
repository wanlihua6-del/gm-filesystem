#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
依赖检查脚本
检查项目所需的所有 Python 包是否已安装
"""

import sys
import subprocess
import os

def check_and_install_packages():
    """检查并安装缺失的包"""
    # 定义必需的包及其导入名称
    required_packages = [
        ("PyQt6", "PyQt6"),           # GUI 框架
        ("gmssl", "gmssl"),           # 国密算法库
        ("pycryptodomex", "Cryptodome"),  # 密码学增强
        ("pillow", "PIL"),            # 图像处理  
        ("requests", "requests"),     # HTTP 请求
        ("darkdetect", "darkdetect")  # 系统主题检测
    ]
    
    missing_packages = []
    
    for package_name, import_name in required_packages:
        try:
            __import__(import_name)
            print(f"✓ {package_name} 已安装")
        except ImportError:
            print(f"✗ {package_name} 未安装")
            missing_packages.append(package_name)
    
    if missing_packages:
        print(f"\n发现 {len(missing_packages)} 个缺失的包，正在安装...")
        # 使用清华源加速安装
        install_cmd = [sys.executable, "-m", "pip", "install"] + missing_packages + ["-i", "https://pypi.tuna.tsinghua.edu.cn/simple"]
        result = subprocess.run(install_cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✓ 所有依赖包安装成功！")
            return True
        else:
            print("✗ 依赖包安装失败:")
            print(result.stderr)
            return False
    else:
        print("✓ 所有依赖包都已安装！")
        return True

if __name__ == "__main__":
    success = check_and_install_packages()
    if not success:
        sys.exit(1)