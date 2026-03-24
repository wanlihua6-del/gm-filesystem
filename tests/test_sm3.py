from gmssl import sm3, func

data = b"Hello Graduation Project"

# 转换成列表（SM3要求）
data_list = func.bytes_to_list(data)

hash_value = sm3.sm3_hash(data_list)

print("SM3哈希值:")
print(hash_value)