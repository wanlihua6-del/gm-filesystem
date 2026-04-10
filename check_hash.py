import hashlib

password = 'Admin@123'
hash1 = hashlib.sha256(password.encode()).hexdigest()
db_hash = 'e86f78a8a3caf0b60d8e74e5942aa6d86dc150cd3c03338aef25b7d2d7e3acc7'

print(f'我们计算的哈希: {hash1}')
print(f'数据库中的哈希: {db_hash}')
print(f'匹配: {hash1 == db_hash}')
