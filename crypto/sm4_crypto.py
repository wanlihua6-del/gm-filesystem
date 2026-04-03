from gmssl.sm4 import CryptSM4, SM4_ENCRYPT, SM4_DECRYPT
import os


# 生成16字节SM4密钥
def generate_sm4_key():
    return os.urandom(16)


# SM4-CBC加密文件（输出格式：IV(16字节) + 密文）
def encrypt_file(input_path, output_path, key):
    crypt_sm4 = CryptSM4()
    crypt_sm4.set_key(key, SM4_ENCRYPT)

    with open(input_path, "rb") as f:
        data = f.read()

    iv = os.urandom(16)
    encrypted_data = crypt_sm4.crypt_cbc(iv, data)

    with open(output_path, "wb") as f:
        f.write(iv + encrypted_data)


# SM4-CBC解密文件（读取头部16字节IV）
def decrypt_file(input_path, output_path, key):
    crypt_sm4 = CryptSM4()
    crypt_sm4.set_key(key, SM4_DECRYPT)

    with open(input_path, "rb") as f:
        iv = f.read(16)
        encrypted_data = f.read()

    decrypted_data = crypt_sm4.crypt_cbc(iv, encrypted_data)

    with open(output_path, "wb") as f:
        f.write(decrypted_data)


def encrypt_data(data, key):
    """
    SM4-CBC 加密字节数据（输出格式：IV(16字节) + 密文）
    """
    crypt_sm4 = CryptSM4()
    crypt_sm4.set_key(key, SM4_ENCRYPT)

    iv = os.urandom(16)
    encrypted_data = crypt_sm4.crypt_cbc(iv, data)
    return iv + encrypted_data


def decrypt_data(encrypted_bytes, key):
    """
    SM4-CBC 解密字节数据（输入格式：IV(16字节) + 密文）
    """
    if len(encrypted_bytes) < 16:
        raise ValueError("Encrypted data too short")

    iv = encrypted_bytes[:16]
    data = encrypted_bytes[16:]

    crypt_sm4 = CryptSM4()
    crypt_sm4.set_key(key, SM4_DECRYPT)

    return crypt_sm4.crypt_cbc(iv, data)
