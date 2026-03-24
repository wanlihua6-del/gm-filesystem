"""
客户端日志功能测试 - 验证客户端日志记录功能
"""

import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crypto.sm4_crypto import *
from crypto.sm3_hash import *
from crypto.sm2_crypto import *


def test_client_logging():
    """测试客户端日志记录功能"""
    
    print("=" * 60)
    print("客户端日志功能测试")
    print("=" * 60)
    
    # 导入客户端的日志配置
    from client.client import setup_logger, client_logger
    
    print("\n【1. 测试密钥生成日志】")
    key = generate_sm4_key()
    client_logger.info(f"生成新的 SM4 会话密钥：{key.hex()}")
    print("✓ SM4 密钥已生成并记录日志")
    
    private_key, public_key = generate_sm2_keypair()
    client_logger.info(f"生成新的 SM2 密钥对")
    print("✓ SM2 密钥对已生成并记录日志")
    
    print("\n【2. 测试文件操作日志】")
    # 创建测试文件
    test_content = "测试日志功能的文件内容"
    test_file = "test_log_function.txt"
    
    with open(test_file, "w", encoding="utf-8") as f:
        f.write(test_content)
    
    # 计算文件哈希
    file_hash = calculate_sm3(test_file)
    client_logger.info(f"计算文件 {test_file} 的 SM3 哈希：{file_hash}")
    print(f"✓ 文件哈希已计算：{file_hash[:32]}...")
    
    # 生成数字签名
    signature = sign_message(private_key, file_hash)
    client_logger.info(f"生成文件 {test_file} 的数字签名")
    print(f"✓ 数字签名已生成：{signature[:32]}...")
    
    print("\n【3. 测试加密解密日志】")
    # 加密文件
    encrypted_path = "encrypted_test_log.txt"
    encrypt_file(test_file, encrypted_path, key)
    client_logger.info(f"使用 SM4 加密文件：{encrypted_path}")
    print(f"✓ 文件已加密：{encrypted_path}")
    
    # 解密文件
    decrypted_path = "decrypted_test_log.txt"
    decrypt_file(encrypted_path, decrypted_path, key)
    client_logger.info(f"文件已解密：{decrypted_path}")
    print(f"✓ 文件已解密：{decrypted_path}")
    
    # 验证完整性
    new_hash = calculate_sm3(decrypted_path)
    if new_hash == file_hash:
        client_logger.info(f"文件完整性验证成功：{test_file}")
        print("✓ 文件完整性验证通过")
    else:
        client_logger.error(f"文件完整性验证失败！原始：{file_hash}, 计算：{new_hash}")
        print("✗ 文件完整性验证失败")
    
    print("\n【4. 清理测试文件】")
    if os.path.exists(test_file):
        os.remove(test_file)
    if os.path.exists(encrypted_path):
        os.remove(encrypted_path)
    if os.path.exists(decrypted_path):
        os.remove(decrypted_path)
    
    print("✓ 测试文件已清理")
    
    print("\n" + "=" * 60)
    print("✅ 客户端日志功能测试完成！")
    print("=" * 60)
    print("\n日志文件位置：client.log")
    print("请在当前目录下查看生成的日志文件")
    
    return True


if __name__ == "__main__":
    try:
        success = test_client_logging()
        if success:
            sys.exit(0)
        else:
            sys.exit(1)
    except Exception as e:
        print(f"\n❌ 测试异常：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
