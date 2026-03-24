# 导入SM4 加密解密功能模块
import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crypto.sm4_crypto import *

# 生成SM4加密密钥
key = generate_sm4_key()

# 输出生成的密钥十六进制表示
print("SM4 Key:", key.hex())

# 使用指定密钥对文件进行加密操作
# 参数：源文件路径、加密后输出文件路径、加密密钥
encrypt_file("tests/test.txt", "tests/encrypted_test.txt", key)

# 使用相同密钥对已加密文件进行解密操作
# 参数：加密文件路径、解密后输出文件路径、解密密钥
decrypt_file("tests/encrypted_test.txt", "tests/decrypted_test.txt", key)

# 打印执行完成提示信息
print("加密解密完成")