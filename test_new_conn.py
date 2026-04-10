import sqlite3

# 创建新连接
conn = sqlite3.connect('gmfs.db', check_same_thread=False)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# 检查users表是否存在
cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
if cursor.fetchone():
    print("✓ users 表存在")
else:
    print("✗ users 表不存在")

# 列出所有用户
cursor.execute("SELECT username, password_hash FROM users")
users = cursor.fetchall()
print(f"\n找到 {len(users)} 个用户:")
for user in users:
    print(f"  - {user['username']}")

# 检查admin用户是否存在
import hashlib
password = 'Admin@123'
password_hash = hashlib.sha256(password.encode()).hexdigest()

cursor.execute("SELECT * FROM users WHERE username = ? AND password_hash = ?", ('admin', password_hash))
admin = cursor.fetchone()

if admin:
    print(f"\n✓ Admin 用户存在或密码匹配")
    print(f"  用户名: {admin['username']}")
    print(f"  密码哈希: {admin['password_hash']}")
else:
    print(f"\n✗ Admin 用户不存在或密码不匹配")
    
    # 检查管理员用户是否存在
    cursor.execute("SELECT * FROM users WHERE username = ?", ('admin',))
    admin_check = cursor.fetchone()
    if admin_check:
        print(f"  找到管理员用户，但密码哈希不匹配")
        print(f"  数据库密码哈希: {admin_check['password_hash']}")
        print(f"  计算的密码哈希: {password_hash}")
    else:
        print(f"  没有找到管理员用户")

conn.close()
