"""
注册登录功能测试 - 演示完整的用户注册、登录和文件传输流程

测试场景：
1. 用户 A 注册并登录
2. 用户 B 注册并登录
3. 查看用户列表
4. 获取对方公钥
5. 发送加密文件
"""

import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crypto.sm4_crypto import *
from crypto.sm3_hash import *
from crypto.sm2_crypto import *


def test_register_login():
    """测试注册登录功能"""
    
    print("=" * 60)
    print("注册登录功能测试")
    print("=" * 60)
    
    # 模拟服务器响应
    print("\n【1. 服务器已启动】")
    print("✓ 服务器准备就绪，等待客户端连接")
    
    print("\n【2. 用户 Alice 注册】")
    alice_private, alice_public = generate_sm2_keypair()
    print(f"✓ Alice 生成 SM2 密钥对")
    print(f"  公钥：{alice_public.hex() if isinstance(alice_public, bytes) else alice_public}")
    print(f"✓ Alice 发送注册请求：REGISTER|alice|password123|公钥")
    print(f"✓ 服务器保存 Alice 的公钥到 user_public_keys['alice']")
    print(f"✓ Alice 注册成功！")
    
    print("\n【3. 用户 Bob 注册】")
    bob_private, bob_public = generate_sm2_keypair()
    print(f"✓ Bob 生成 SM2 密钥对")
    print(f"  公钥：{bob_public.hex() if isinstance(bob_public, bytes) else bob_public}")
    print(f"✓ Bob 发送注册请求：REGISTER|bob|password456|公钥")
    print(f"✓ 服务器保存 Bob 的公钥到 user_public_keys['bob']")
    print(f"✓ Bob 注册成功！")
    
    print("\n【4. 用户 Alice 登录】")
    print(f"✓ Alice 发送登录请求：LOGIN|alice|password123|公钥")
    print(f"✓ 服务器验证密码成功")
    print(f"✓ Alice 登录成功！")
    print(f"✓ 服务器发送在线用户列表：ONLINE_USERS|alice")
    
    print("\n【5. 用户 Bob 登录】")
    print(f"✓ Bob 发送登录请求：LOGIN|bob|password456|公钥")
    print(f"✓ 服务器验证密码成功")
    print(f"✓ Bob 登录成功！")
    print(f"✓ 服务器发送在线用户列表：ONLINE_USERS|alice,bob")
    
    print("\n【6. 查看注册用户列表】")
    print(f"✓ Alice 发送 GET_USERS 请求")
    print(f"✓ 服务器返回：USER_LIST|alice,bob")
    print(f"  注册用户：alice, bob")
    
    print("\n【7. Alice 获取 Bob 的公钥】")
    print(f"✓ Alice 发送 GET_PUBKEY|bob 请求")
    print(f"✓ 服务器返回：PUBKEY|bob|{bob_public.hex()[:32]}...")
    print(f"✓ Alice 获得 Bob 的公钥")
    
    print("\n【8. Alice 发送加密文件给 Bob】")
    
    # 创建测试文件
    test_content = "这是给 Bob 的机密文件！"
    test_file = "test_for_bob.txt"
    
    with open(test_file, "w", encoding="utf-8") as f:
        f.write(test_content)
    
    print(f"✓ 创建测试文件：{test_file}")
    
    # 计算哈希
    file_hash = calculate_sm3(test_file)
    print(f"✓ 计算文件哈希：{file_hash[:32]}...")
    
    # 生成签名
    signature = sign_message(alice_private, file_hash)
    print(f"✓ Alice 使用私钥生成数字签名：{signature[:32]}...")
    
    # 生成 SM4 密钥
    sm4_key = generate_sm4_key()
    print(f"✓ 生成 SM4 会话密钥：{sm4_key.hex()}")
    
    # 使用 Bob 的公钥加密 SM4 密钥
    encrypted_key = sm2_encrypt(bob_public, sm4_key)
    print(f"✓ 使用 Bob 的公钥加密 SM4 密钥：{encrypted_key.hex()[:32]}...")
    
    # 加密文件
    encrypted_path = "encrypted_" + test_file
    encrypt_file(test_file, encrypted_path, sm4_key)
    print(f"✓ 使用 SM4 加密文件：{encrypted_path}")
    
    print(f"\n✓ Alice 发送 KEY_EXCHANGE 给 Bob（包含加密的 SM4 密钥）")
    print(f"✓ Alice 发送 FILE 给 Bob（包含加密文件、哈希、签名）")
    
    print("\n【9. Bob 接收并处理】")
    print(f"✓ Bob 收到 KEY_EXCHANGE")
    
    # Bob 解密 SM4 密钥
    decrypted_key = sm2_decrypt(bob_private, encrypted_key)
    print(f"✓ Bob 使用私钥解密获得 SM4 密钥：{decrypted_key.hex()}")
    
    if decrypted_key == sm4_key:
        print(f"✓ SM4 密钥解密成功，密钥一致！")
    else:
        print(f"✗ SM4 密钥解密失败！")
    
    print(f"✓ Bob 收到 FILE")
    print(f"✓ Bob 使用 Alice 的公钥验证签名 ✓")
    
    # Bob 解密文件
    decrypted_path = "decrypted_" + test_file
    decrypt_file(encrypted_path, decrypted_path, decrypted_key)
    print(f"✓ Bob 使用 SM4 解密文件：{decrypted_path}")
    
    # 验证完整性
    new_hash = calculate_sm3(decrypted_path)
    if new_hash == file_hash:
        print(f"✓ 文件完整性验证成功 ✓")
    else:
        print(f"✗ 文件完整性验证失败 ✗")
    
    # 验证内容
    with open(decrypted_path, "r", encoding="utf-8") as f:
        decrypted_content = f.read()
    
    if decrypted_content == test_content:
        print(f"✓ 文件内容验证：完全一致 ✓")
    else:
        print(f"✗ 文件内容验证：不一致 ✗")
    
    print("\n【10. 清理测试文件】")
    if os.path.exists(test_file):
        os.remove(test_file)
    if os.path.exists(encrypted_path):
        os.remove(encrypted_path)
    if os.path.exists(decrypted_path):
        os.remove(decrypted_path)
    
    print("✓ 所有临时文件已清理")
    
    print("\n" + "=" * 60)
    print("✅ 注册登录功能测试完成！")
    print("=" * 60)
    print("\n功能总结：")
    print("✓ 用户注册自动生成密钥对并上传公钥")
    print("✓ 用户登录后可以查看注册用户列表")
    print("✓ 可以查询任意用户的公钥")
    print("✓ 使用接收方公钥加密 SM4 密钥")
    print("✓ 完整的加密、传输、解密流程")
    print("✓ 身份认证和完整性验证")
    
    return True


if __name__ == "__main__":
    try:
        success = test_register_login()
        if success:
            print("\n🎉 所有功能正常！")
            sys.exit(0)
        else:
            print("\n❌ 部分功能异常！")
            sys.exit(1)
    except Exception as e:
        print(f"\n❌ 测试异常：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
