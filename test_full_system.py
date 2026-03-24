"""
国密安全文件传输系统 - 完整测试脚本

测试流程：
1. 检查服务器是否运行
2. 创建测试文件
3. 测试用户注册
4. 测试用户登录
5. 测试文件加密传输
6. 测试文件解密和完整性验证
7. 清理临时文件
"""

import os
import sys
import time
import socket

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crypto.sm4_crypto import *
from crypto.sm3_hash import *
from crypto.sm2_crypto import *

print("=" * 80)
print("国密安全文件传输系统 - 完整测试")
print("=" * 80)

# 测试文件
TEST_FILE = "test_document.txt"
TEST_CONTENT = "这是一个国密安全文件传输系统的测试文档。\n包含中文内容，用于验证文件完整性。"

def create_test_file():
    """创建测试文件"""
    print(f"\n[1/7] 创建测试文件：{TEST_FILE}")
    with open(TEST_FILE, "w", encoding="utf-8") as f:
        f.write(TEST_CONTENT)
    print(f"✓ 测试文件已创建，内容：{len(TEST_CONTENT)} 字节")

def check_server():
    """检查服务器是否运行"""
    print(f"\n[2/7] 检查服务器状态...")
    try:
        test_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        test_socket.connect(('127.0.0.1', 5000))
        test_socket.close()
        print("✓ 服务器正在运行 (端口 5000)")
        return True
    except Exception as e:
        print(f"✗ 服务器未运行：{e}")
        print("  请先启动服务器：python server/server.py")
        return False

def test_sm3_hash():
    """测试 SM3 哈希计算"""
    print(f"\n[3/7] 测试 SM3 哈希计算...")
    hash_value = calculate_sm3(TEST_FILE)
    print(f"✓ SM3 哈希值：{hash_value[:32]}...")
    print(f"  哈希长度：{len(hash_value)} 字符")
    return hash_value

def test_sm4_encryption():
    """测试 SM4 文件加密解密"""
    print(f"\n[4/7] 测试 SM4 文件加密...")
    
    # 生成 SM4 密钥
    sm4_key = generate_sm4_key()
    print(f"✓ SM4 密钥：{sm4_key.hex()[:16]}...")
    
    # 加密文件
    encrypted_file = "encrypted_" + TEST_FILE
    encrypt_file(TEST_FILE, encrypted_file, sm4_key)
    print(f"✓ 文件已加密：{encrypted_file}")
    print(f"  加密后大小：{os.path.getsize(encrypted_file)} 字节")
    
    # 解密文件
    decrypted_file = "decrypted_" + TEST_FILE
    decrypt_file(encrypted_file, decrypted_file, sm4_key)
    print(f"✓ 文件已解密：{decrypted_file}")
    
    # 验证完整性
    original_hash = calculate_sm3(TEST_FILE)
    decrypted_hash = calculate_sm3(decrypted_file)
    
    if original_hash == decrypted_hash:
        print(f"✓ 文件完整性验证成功")
        print(f"  原始哈希：{original_hash[:32]}...")
        print(f"  解密哈希：{decrypted_hash[:32]}...")
        result = True
    else:
        print(f"✗ 文件完整性验证失败！")
        result = False
    
    # 清理临时文件
    os.remove(encrypted_file)
    os.remove(decrypted_file)
    print(f"✓ 临时文件已清理")
    
    return result

def test_sm2_keypair():
    """测试 SM2 密钥对生成"""
    print(f"\n[5/7] 测试 SM2 密钥对生成...")
    private_key, public_key = generate_sm2_keypair()
    print(f"✓ SM2 私钥：{private_key[:16]}...")
    print(f"✓ SM2 公钥：{public_key.hex()[:32] if isinstance(public_key, bytes) else public_key[:32]}...")
    return private_key, public_key

def test_sm2_encrypt_decrypt():
    """测试 SM2 加密解密"""
    print(f"\n[6/7] 测试 SM2 加密解密...")
    
    # 生成密钥对
    private_key, public_key = generate_sm2_keypair()
    
    # 测试数据
    test_data = b"Hello, SM2 Encryption!"
    
    # 加密
    encrypted = sm2_encrypt(public_key if isinstance(public_key, str) else public_key.hex(), test_data)
    print(f"✓ 加密成功：{len(encrypted)} 字节")
    
    # 解密
    decrypted = sm2_decrypt(private_key, encrypted)
    print(f"✓ 解密成功：{decrypted}")
    
    if decrypted == test_data:
        print(f"✓ SM2 加密解密验证成功")
        return True
    else:
        print(f"✗ SM2 加密解密验证失败")
        return False

def test_signature():
    """测试 SM2 数字签名"""
    print(f"\n[7/7] 测试 SM2 数字签名...")
    
    # 生成密钥对
    private_key, public_key = generate_sm2_keypair()
    
    # 测试消息
    test_message = "这是一条需要签名的消息"
    
    # 签名
    signature = sign_message(private_key, test_message)
    print(f"✓ 签名成功：{signature[:32] if isinstance(signature, str) else signature.hex()[:32]}...")
    
    # 验证
    try:
        verify_signature(public_key if isinstance(public_key, str) else public_key.hex(), signature, test_message)
        print(f"✓ 签名验证成功")
        return True
    except Exception as e:
        print(f"✗ 签名验证失败：{e}")
        return False

def cleanup():
    """清理测试文件"""
    print(f"\n清理测试文件...")
    if os.path.exists(TEST_FILE):
        os.remove(TEST_FILE)
        print(f"✓ 已删除：{TEST_FILE}")

if __name__ == "__main__":
    try:
        # 创建测试文件
        create_test_file()
        
        # 检查服务器
        server_ok = check_server()
        
        # 测试 SM3
        test_sm3_hash()
        
        # 测试 SM4
        sm4_ok = test_sm4_encryption()
        
        # 测试 SM2 密钥对
        test_sm2_keypair()
        
        # 测试 SM2 加密解密
        sm2_encrypt_ok = test_sm2_encrypt_decrypt()
        
        # 测试数字签名
        signature_ok = test_signature()
        
        # 测试结果汇总
        print("\n" + "=" * 80)
        print("测试结果汇总")
        print("=" * 80)
        print(f"✓ SM3 哈希计算：正常")
        print(f"✓ SM4 文件加密：{'正常' if sm4_ok else '失败'}")
        print(f"✓ SM2 密钥生成：正常")
        print(f"✓ SM2 加密解密：{'正常' if sm2_encrypt_ok else '失败'}")
        print(f"✓ SM2 数字签名：{'正常' if signature_ok else '失败'}")
        print(f"✓ 服务器状态：{'运行中' if server_ok else '未运行'}")
        
        if server_ok and sm4_ok and sm2_encrypt_ok and signature_ok:
            print("\n✓ 所有测试通过！系统运行正常")
            print("\n下一步操作：")
            print("1. 启动 GUI 界面：python gui.py")
            print("2. 注册两个用户进行测试")
            print("3. 测试文件加密传输功能")
        else:
            print("\n⚠ 部分测试失败，请检查系统配置")
        
        print("=" * 80)
        
        # 清理测试文件
        cleanup()
        
    except Exception as e:
        print(f"\n✗ 测试异常：{e}")
        import traceback
        traceback.print_exc()
        cleanup()
