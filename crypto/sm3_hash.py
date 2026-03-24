from gmssl import sm3, func
from gmssl import sm2
import binascii
import os


def calculate_sm3(file_path):
    """
    计算文件的 SM3 哈希值
    
    参数:
        file_path: 文件路径
    
    返回:
        文件的 SM3 哈希值（十六进制字符串）
    """
    with open(file_path, "rb") as f:
        data = f.read()
    
    # 转换成列表（SM3 要求）
    data_list = func.bytes_to_list(data)
    hash_value = sm3.sm3_hash(data_list)
    
    return hash_value


def sign_message(private_key, message):
    """
    使用 SM2 私钥对消息进行数字签名
    
    参数:
        private_key: SM2 私钥（十六进制字符串）
        message: 要签名的消息
    
    返回:
        数字签名（十六进制字符串）
    """
    # 计算消息的 SM3 哈希
    msg_bytes = message.encode()
    msg_list = func.bytes_to_list(msg_bytes)
    msg_hash = sm3.sm3_hash(msg_list)
    
    # 使用 SM2 私钥签名
    sm2_crypt = sm2.CryptSM2(
        public_key='',
        private_key=private_key
    )
    
    # SM3 哈希值转换为字节
    msg_hash_bytes = binascii.a2b_hex(msg_hash)
    
    # 生成随机数 K（签名必须）
    k = os.urandom(32).hex()
    
    # 签名
    signature = sm2_crypt.sign(msg_hash_bytes, k)
    
    # 如果签名是字节，转换为 hex 字符串
    if isinstance(signature, bytes):
        return binascii.b2a_hex(signature).decode()
    else:
        return signature


def verify_signature(public_key, signature, message):
    """
    使用 SM2 公钥验证数字签名
    
    参数:
        public_key: SM2 公钥（十六进制字符串或字节）
        signature: 数字签名（十六进制字符串）
        message: 原始消息
    
    返回:
        True 表示验证成功，False 表示失败
    """
    # 计算消息的 SM3 哈希
    msg_bytes = message.encode()
    msg_list = func.bytes_to_list(msg_bytes)
    msg_hash = sm3.sm3_hash(msg_list)
    
    # 转换为字节
    msg_hash_bytes = binascii.a2b_hex(msg_hash)
    
    # 处理签名格式 - gmssl 的 verify 期望 hex 字符串
    if isinstance(signature, bytes):
        signature_hex = binascii.b2a_hex(signature).decode()
    else:
        signature_hex = signature
    
    # 处理公钥格式
    if isinstance(public_key, str):
        public_key_bytes = binascii.a2b_hex(public_key)
    else:
        public_key_bytes = public_key
    
    # 验证签名
    sm2_crypt = sm2.CryptSM2(
        public_key=public_key_bytes.hex() if isinstance(public_key_bytes, bytes) else public_key_bytes,
        private_key=''
    )
    
    return sm2_crypt.verify(signature_hex, msg_hash_bytes)
