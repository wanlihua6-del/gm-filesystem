from gmssl.sm4 import CryptSM4, SM4_ENCRYPT, SM4_DECRYPT
import os


# 生成16字节SM4密钥
def generate_sm4_key():
    return os.urandom(16)


# SM4加密文件
def encrypt_file(input_path, output_path, key):

    # 创建SM4对象
    crypt_sm4 = CryptSM4()

    # 设置为加密模式
    crypt_sm4.set_key(key, SM4_ENCRYPT)

    with open(input_path, "rb") as f:
        data = f.read()

    # SM4加密
    encrypted_data = crypt_sm4.crypt_ecb(data)

    with open(output_path, "wb") as f:
        f.write(encrypted_data)


# SM4解密文件
def decrypt_file(input_path, output_path, key):

    crypt_sm4 = CryptSM4()

    crypt_sm4.set_key(key, SM4_DECRYPT)

    with open(input_path, "rb") as f:
        data = f.read()

    decrypted_data = crypt_sm4.crypt_ecb(data)

    with open(output_path, "wb") as f:
        f.write(decrypted_data)