from gmssl import sm2
import os

# 生成随机私钥（64位16进制字符串）
private_key = os.urandom(32).hex()

# 公钥可以从私钥计算得到
# 但gmssl需要你手动生成
# 这里我们用固定方式生成
from gmssl import func
sm2_crypt = sm2.CryptSM2(public_key='', private_key=private_key)
public_key = sm2_crypt._kg(int(private_key, 16), sm2_crypt.ecc_table['g'])

# 创建SM2对象
sm2_crypt = sm2.CryptSM2(public_key=public_key, private_key=private_key)

data = b"Hello Graduation Project"

# 生成随机数（签名必须）
random_hex_str = os.urandom(32).hex()

# 签名
sign = sm2_crypt.sign(data, random_hex_str)

print("签名值:")
print(sign)

# 验证签名
verify = sm2_crypt.verify(sign, data)

print("验证结果:")
print(verify)