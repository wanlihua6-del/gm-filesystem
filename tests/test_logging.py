"""
日志功能测试 - 验证服务器和客户端的日志记录功能

测试内容：
1. 服务器端日志记录
2. 客户端日志记录
3. 密钥交换日志
4. 文件传输日志
5. 签名验证日志
"""

import sys
import os
import time
import socket
import threading

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crypto.sm4_crypto import *
from crypto.sm3_hash import *
from crypto.sm2_crypto import *


def test_logging():
    """测试日志记录功能"""
    
    print("=" * 60)
    print("日志功能测试")
    print("=" * 60)
    
    # 模拟服务器启动
    print("\n【1. 模拟服务器启动】")
    from server.server import setup_logger as server_setup_logger
    import logging
    
    server_logger = server_setup_logger('TEST_SERVER', 'test_server.log', logging.INFO)
    server_logger.info("测试：服务器启动")
    server_logger.info("测试：等待客户端连接")
    print("✓ 服务器日志已生成：test_server.log")
    
    # 模拟客户端操作
    print("\n【2. 模拟客户端操作】")
    from client.client import setup_logger as client_setup_logger
    
    client_logger = client_setup_logger('TEST_CLIENT', 'test_client.log', logging.INFO)
    
    # 模拟密钥生成
    key = generate_sm4_key()
    client_logger.info("生成新的 SM4 会话密钥")
    
    private_key, public_key = generate_sm2_keypair()
    client_logger.info("生成新的 SM2 密钥对")
    
    # 模拟登录
    client_logger.info("用户输入用户名：test_user")
    client_logger.info("用户 test_user 登录成功，公钥已发送")
    
    # 模拟文件发送
    test_file = "test_log.txt"
    with open(test_file, "w", encoding="utf-8") as f:
        f.write("测试日志功能的文件内容")
    
    file_hash = calculate_sm3(test_file)
    client_logger.info(f"计算文件 test_log.txt 的 SM3 哈希：{file_hash}")
    
    signature = sign_message(private_key, file_hash)
    client_logger.info(f"生成文件 test_log.txt 的数字签名")
    
    encrypted_key = sm2_encrypt(public_key, key)
    client_logger.info(f"使用公钥加密 SM4 密钥")
    client_logger.info(f"已发送加密的 SM4 密钥给接收方")
    
    # 模拟文件加密
    encrypted_path = "encrypted_test_log.txt"
    encrypt_file(test_file, encrypted_path, key)
    client_logger.info(f"使用 SM4 加密文件：{encrypted_path}")
    client_logger.info(f"发送文件 test_log.txt，大小：{os.path.getsize(encrypted_path)} 字节")
    client_logger.info(f"加密文件发送完成：test_log.txt")
    client_logger.info(f"临时文件已清理：{encrypted_path}")
    
    # 模拟接收方操作
    print("\n【3. 模拟接收方操作】")
    
    # 模拟接收密钥
    client_logger.info(f"从发送方接收并解密 SM4 会话密钥成功")
    
    # 模拟签名验证
    client_logger.info(f"签名验证成功：发送者身份已确认")
    
    # 模拟文件解密
    decrypted_path = "decrypted_test_log.txt"
    decrypt_file(encrypted_path, decrypted_path, key)
    client_logger.info(f"文件已解密：{decrypted_path}")
    
    # 模拟完整性验证
    new_hash = calculate_sm3(decrypted_path)
    if new_hash == file_hash:
        client_logger.info(f"文件完整性验证成功：test_log.txt")
    else:
        client_logger.error(f"文件完整性验证失败！原始：{file_hash}, 计算：{new_hash}")
    
    client_logger.info(f"临时文件已清理：{decrypted_path}")
    
    print("✓ 客户端日志已生成：test_client.log")
    
    # 清理测试文件
    print("\n【4. 清理测试文件】")
    if os.path.exists(test_file):
        os.remove(test_file)
    if os.path.exists(encrypted_path):
        os.remove(encrypted_path)
    if os.path.exists(decrypted_path):
        os.remove(decrypted_path)
    
    print("✓ 测试文件已清理")
    
    # 显示日志文件内容
    print("\n【5. 查看生成的日志文件】")
    print("\n" + "=" * 60)
    print("服务器日志示例 (test_server.log):")
    print("=" * 60)
    
    if os.path.exists("test_server.log"):
        with open("test_server.log", "r", encoding="utf-8") as f:
            print(f.read())
    
    print("\n" + "=" * 60)
    print("客户端日志示例 (test_client.log):")
    print("=" * 60)
    
    if os.path.exists("test_client.log"):
        with open("test_client.log", "r", encoding="utf-8") as f:
            print(f.read())
    
    print("\n" + "=" * 60)
    print("✅ 日志功能测试完成！")
    print("=" * 60)
    print("\n日志文件位置：")
    print("- 服务器日志：test_server.log")
    print("- 客户端日志：test_client.log")
    print("\n日志格式：")
    print("YYYY-MM-DD HH:MM:SS - LOGGER_NAME - LEVEL - MESSAGE")
    
    return True


if __name__ == "__main__":
    try:
        success = test_logging()
        if success:
            sys.exit(0)
        else:
            sys.exit(1)
    except Exception as e:
        print(f"\n❌ 测试异常：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
