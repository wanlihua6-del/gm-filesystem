# 国密安全文件传输系统（GM Secure File System）

基于 Python 的 C/S 安全文件传输项目，核心能力包括：

- 用户注册/登录
- 基于角色的权限控制（RBAC）
- 消息发送与离线消息
- 文件分块传输与离线文件
- 国密算法支持（SM2/SM3/SM4）
- PyQt6 图形客户端

## 运行环境

- Windows（已验证）
- Python 3.10+（推荐 3.11）

## 安装依赖

### 方式 1（推荐）

```bash
python check_dependencies.py
```

脚本会检查并自动安装缺失依赖。

### 方式 2

```bash
python -m pip install -r requirements.txt
```

## 一键启动

- 服务端: 双击 start_server.bat
- 客户端: 双击 start_client.bat

## 命令行启动

在项目根目录执行：

```bash
python run_server.py
```

新开终端执行：

```bash
python run_client.py
```

## 账号与权限

### 默认管理员

- 用户名: admin
- 密码: Admin@123
- 角色: Admin

### 新建管理员

```bash
python create_admin.py create <username> <password> <department>
```

### 查看用户列表

```bash
python create_admin.py list
```

## GUI 使用流程

1. 启动服务端
2. 打开客户端登录窗口
3. 输入用户名和密码，点击登录
4. 若无账号，输入用户名和密码后点击注册，并选择角色与部门
5. 进入主界面后可选择联系人发送消息/文件
6. 管理员登录后可使用创建用户按钮直接新建账号

## 快速演示

请查看 QUICK_DEMO.md（2 分钟最小演示路径）。

## 常用校验脚本

```bash
python test_new_conn.py
python test_server_login.py
python test_login_detailed.py
```

## 项目关键入口

- 服务端入口: run_server.py
- 客户端入口: run_client.py
- PyQt 客户端主程序: run_client_qt.py
- 服务端主逻辑: server/server.py
- 客户端主逻辑: client/client_logic.py

## 常见问题

### 1) 客户端提示连接失败

- 确认服务端已先启动
- 确认 config.ini 中 host/port 与服务端一致
- 默认端口为 12345

### 2) 登录后看不到联系人

- 需要目标用户已登录
- 稍等 1-2 秒，等待 USER_LIST 广播刷新

### 3) 文件发送后未收到

- 先确认消息发送正常（用于验证链路）
- 检查服务端日志 server.log
- 检查接收目录 client/received/<username>

## 安全与数据提示

- 数据库文件: gmfs.db
- 服务端离线索引: server/data/offline_index.json
- 客户端本地密钥: keys_<username>.json

建议定期备份 gmfs.db 和 keys_<username>.json。
