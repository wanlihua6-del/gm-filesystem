"""
国密算法安全文件传输系统 - 端到端集成测试

测试场景：
1. 模拟发送方和接收方的完整流程
2. 测试 SM4 加密/解密
3. 测试 SM3 哈希计算和完整性验证
4. 测试 SM2 签名生成和验证
5. 测试 SM2 加密 SM4 密钥的密钥交换机制
"""

import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crypto.sm4_crypto import *
from crypto.sm3_hash import *
from crypto.sm2_crypto import *


def test_complete_workflow():
    """测试完整的加密文件传输工作流"""
    
    print("=" * 60)
    print("国密算法安全文件传输系统 - 端到端测试")
    print("=" * 60)
    
    # ========== 准备阶段 ==========
    print("\n【1. 准备阶段】")
    
    # 创建测试文件
    test_content = "这是一个机密文件测试内容！\nThis is a top secret message."
    test_file = "test_secret.txt"
    
    with open(test_file, "w", encoding="utf-8") as f:
        f.write(test_content)
    
    print(f"✓ 创建测试文件：{test_file}")
    
    # 生成密钥对
    alice_private, alice_public = generate_sm2_keypair()
    bob_private, bob_public = generate_sm2_keypair()
    
    print("✓ Alice 生成 SM2 密钥对")
    print("✓ Bob 生成 SM2 密钥对")
    
    # Alice 生成 SM4 会话密钥
    sm4_key = generate_sm4_key()
    print(f"✓ Alice 生成 SM4 会话密钥：{sm4_key.hex()}")
    
    # ========== 发送方（Alice）处理 ==========
    print("\n【2. 发送方（Alice）处理】")
    
    # 计算文件 SM3 哈希
    file_hash = calculate_sm3(test_file)
    print(f"✓ 计算文件 SM3 哈希：{file_hash}")
    
    # 生成数字签名
    signature = sign_message(alice_private, file_hash)
    print(f"✓ Alice 使用私钥生成数字签名：{signature[:40]}...")
    
    # 使用 Bob 的公钥加密 SM4 密钥（密钥交换）
    encrypted_sm4_key = sm2_encrypt(bob_public, sm4_key)
    print(f"✓ 使用 Bob 的公钥加密 SM4 密钥：{encrypted_sm4_key.hex()[:40]}...")
    
    # 使用 SM4 密钥加密文件
    encrypted_file = "encrypted_" + test_file
    encrypt_file(test_file, encrypted_file, sm4_key)
    print(f"✓ 使用 SM4 加密文件：{encrypted_file}")
    
    # ========== 模拟传输过程 ==========
    print("\n【3. 模拟网络传输】")
    print("→ 发送 KEY_EXCHANGE 消息（包含加密的 SM4 密钥）")
    print("→ 发送 FILE 消息（包含加密文件、哈希、签名）")
    
    # ========== 接收方（Bob）处理 ==========
    print("\n【4. 接收方（Bob）处理】")
    
    # Bob 使用自己的私钥解密 SM4 密钥
    decrypted_sm4_key = sm2_decrypt(bob_private, encrypted_sm4_key)
    print(f"✓ Bob 使用私钥解密获得 SM4 密钥：{decrypted_sm4_key.hex()}")
    
    # 验证密钥一致性
    if decrypted_sm4_key == sm4_key:
        print("✓ SM4 密钥解密成功，密钥一致！")
    else:
        print("✗ SM4 密钥解密失败，密钥不一致！")
        return False
    
    # Bob 使用 Alice 的公钥验证签名
    try:
        # 注意：verify_signature 期望 message 是原始字符串，不是 hex
        is_valid = verify_signature(alice_public, signature, file_hash)
        if is_valid:
            print("✓ 使用 Alice 公钥验证签名：验证通过 ✓")
        else:
            print("✗ 签名验证失败 ✗")
            return False
    except Exception as e:
        print(f"✗ 签名验证异常：{e}")
        import traceback
        traceback.print_exc()
        return False
    
    # Bob 使用 SM4 密钥解密文件
    decrypted_file = "decrypted_" + test_file
    decrypt_file(encrypted_file, decrypted_file, decrypted_sm4_key)
    print(f"✓ 使用 SM4 解密文件：{decrypted_file}")
    
    # ========== 完整性验证 ==========
    print("\n【5. 完整性验证】")
    
    # 计算解密文件的哈希
    decrypted_hash = calculate_sm3(decrypted_file)
    print(f"✓ 解密文件 SM3 哈希：{decrypted_hash}")
    print(f"  原始文件哈希：{file_hash}")
    
    if decrypted_hash == file_hash:
        print("✓ 文件完整性验证：通过 ✓")
    else:
        print("✗ 文件完整性验证：失败 ✗")
        return False
    
    # ========== 内容验证 ==========
    print("\n【6. 内容验证】")
    
    with open(decrypted_file, "r", encoding="utf-8") as f:
        decrypted_content = f.read()
    
    if decrypted_content == test_content:
        print("✓ 文件内容验证：完全一致 ✓")
    else:
        print("✗ 文件内容验证：不一致 ✗")
        return False
    
    # ========== 清理临时文件 ==========
    print("\n【7. 清理临时文件】")
    
    os.remove(test_file)
    os.remove(encrypted_file)
    os.remove(decrypted_file)
    
    print("✓ 已清理所有临时文件")
    
    # ========== 测试结果 ==========
    print("\n" + "=" * 60)
    print("🎉 测试全部通过！")
    print("=" * 60)
    print("\n安全特性验证：")
    print("✓ 机密性：SM4 加密保护文件内容")
    print("✓ 完整性：SM3 哈希验证文件未被篡改")
    print("✓ 身份认证：SM2 签名验证发送者身份")
    print("✓ 密钥交换：SM2 加密安全传输 SM4 密钥")
    print("\n系统功能正常，可以投入使用！✓")
    
    return True


if __name__ == "__main__":
    try:
        success = test_complete_workflow()
        if success:
            print("\n✅ 所有测试通过！")
            sys.exit(0)
        else:
            print("\n❌ 部分测试失败！")
            sys.exit(1)
    except Exception as e:
        print(f"\n❌ 测试异常：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
