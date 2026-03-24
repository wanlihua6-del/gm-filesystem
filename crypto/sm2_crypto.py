from gmssl import sm2
import os

# 生成SM2密钥对
def generate_sm2_keypair():

    private_key = os.urandom(32).hex()

    sm2_crypt = sm2.CryptSM2(
        public_key='',
        private_key=private_key
    )

    public_key = sm2_crypt._kg(
        int(private_key, 16),
        sm2.default_ecc_table['g']
    )

    return private_key, public_key


# SM2加密
def sm2_encrypt(public_key, data):

    sm2_crypt = sm2.CryptSM2(
        public_key=public_key,
        private_key=""
    )

    return sm2_crypt.encrypt(data)


# SM2解密
def sm2_decrypt(private_key, data):

    sm2_crypt = sm2.CryptSM2(
        public_key="",
        private_key=private_key
    )

    return sm2_crypt.decrypt(data)