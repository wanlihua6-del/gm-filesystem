from gmssl.sm4 import CryptSM4, SM4_ENCRYPT, SM4_DECRYPT
import os

# 生成16字节随机密钥
key = os.urandom(16)

# 创建SM4对象
crypt_sm4 = CryptSM4()

# 设置加密密钥
crypt_sm4.set_key(key, SM4_ENCRYPT)

data = b"Hello Graduation Project"

# 加密
encrypt_value = crypt_sm4.crypt_ecb(data)
print("加密结果:", encrypt_value)

# 解密
crypt_sm4.set_key(key, SM4_DECRYPT)
decrypt_value = crypt_sm4.crypt_ecb(encrypt_value)
print("解密结果:", decrypt_value)