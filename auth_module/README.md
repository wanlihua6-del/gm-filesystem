# 用户注册登录模块使用说明

## 📁 模块位置
`auth_module/user_auth.py`

## 🎯 功能说明

### 1. **独立使用方式**

```bash
# 直接运行测试
python auth_module/user_auth.py
```

### 2. **集成到现有客户端**

在你的 `client/client.py` 中导入并使用：

```python
from auth_module import UserAuth, auth_flow

# 执行认证流程
auth = auth_flow()

if auth:
    # 认证成功，获取连接和密钥
    client_socket = auth.client
    username = auth.username
    private_key = auth.private_key
    public_key = auth.public_key
    
    # 继续你的文件传输逻辑...
    
    # 需要时获取其他用户公钥
    target_pubkey = auth.get_user_pubkey("target_username")
    
    # 查看注册用户列表
    users = auth.get_user_list()
```

## 🔧 API 接口

### UserAuth 类

#### 初始化
```python
auth = UserAuth(host='127.0.0.1', port=5000)
```

#### 主要方法

**connect()** - 连接服务器
```python
if auth.connect():
    print("连接成功")
```

**generate_keys()** - 生成 SM2 密钥对
```python
auth.generate_keys()
print(f"公钥：{auth.public_key}")
```

**register(username, password)** - 注册用户
```python
if auth.register("alice", "password123"):
    print("注册成功")
```

**login(username, password)** - 用户登录
```python
if auth.login("alice", "password123"):
    print("登录成功")
```

**get_user_list()** - 获取所有注册用户
```python
users = auth.get_user_list()
print(f"用户列表：{users}")
```

**get_user_pubkey(target_username)** - 获取指定用户公钥
```python
pubkey = auth.get_user_pubkey("bob")
if pubkey:
    print(f"Bob 的公钥：{pubkey}")
```

**close()** - 关闭连接
```python
auth.close()
```

## 📝 使用示例

### 完整示例
```python
from auth_module import UserAuth

# 创建认证对象
auth = UserAuth()

# 连接服务器
if not auth.connect():
    exit(1)

# 生成密钥对
auth.generate_keys()

# 注册或登录
choice = input("注册 (1) 或登录 (2): ")

if choice == "1":
    auth.register("alice", "password123")
elif choice == "2":
    auth.login("alice", "password123")

# 获取用户列表
users = auth.get_user_list()
print(f"注册用户：{users}")

# 获取 Bob 的公钥
bob_pubkey = auth.get_user_pubkey("bob")
if bob_pubkey:
    print(f"Bob 的公钥：{bob_pubkey}")

# 使用完毕后关闭连接
auth.close()
```

## ⚠️ 注意事项

1. **先启动服务器**：确保 `python server/server.py` 已启动
2. **密钥管理**：私钥仅在本地保存，不要泄露
3. **错误处理**：检查所有方法的返回值
4. **连接复用**：认证后的 `auth.client` 可直接用于后续通信

## 🔐 安全特性

- ✅ SM2 非对称加密密钥对
- ✅ 密码验证（简化版，生产环境建议使用哈希）
- ✅ 公钥自动上传和管理
- ✅ 支持在线用户查询
