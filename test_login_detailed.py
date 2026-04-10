#!/usr/bin/env python3
"""
详细的登录测试脚本
"""

import socket
import json
import time
import hashlib

def test_login_detailed(host='127.0.0.1', port=12345, username='admin', password='Admin@123'):
    try:
        # 连接到服务器
        client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        client.connect((host, port))
        print(f"✓ 已连接到服务器 {host}:{port}")
        
        # 验证密码哈希
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        print(f"\n密码验证:")
        print(f"  用户名: {username}")
        print(f"  密码: {password}")
        print(f"  密码哈希: {password_hash}")
        
        # 发送登录信息 - 格式应该是 "LOGIN|username|password"
        login_msg = f"LOGIN|{username}|{password}"
        print(f"\n发送登录消息:")
        print(f"  原始: {login_msg}")
        print(f"  字节: {login_msg.encode()}")
        print(f"  长度: {len(login_msg.encode())} 字节")
        
        client.send(login_msg.encode())
        
        # 等待响应
        print(f"\n等待登录响应...")
        response = client.recv(2048)
        print(f"  接收到 {len(response)} 字节")
        print(f"  原始字节: {response}")
        
        response_text = response.decode()
        print(f"  解码后: {response_text[:200]}")
        
        if response_text.startswith("LOGIN_SUCCESS"):
            print("\n✓ 登录成功！")
        elif response_text.startswith("FAIL"):
            print(f"\n✗ 登录失败: {response_text}")
        else:
            print(f"\n❓ 未知响应: {response_text[:100]}")
        
        client.close()
        
    except Exception as e:
        import traceback
        print(f"✗ 错误: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    test_login_detailed()
