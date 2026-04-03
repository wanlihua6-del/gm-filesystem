import socket
import threading
import os
import json
import sqlite3
import hashlib
from datetime import datetime

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from auth_module import rbac_control

class FileServer:
    def __init__(self, host='127.0.0.1', port=5000, db_path='gmfs.db'):
        self.host = host
        self.port = port
        self.db_path = db_path
        self.conn_db = None
        self.cursor = None

    def _log_audit(self, username, action, target, status, description=""):
        """记录审计日志"""
        try:
            user_info = self.users.get(username, {})
            role = user_info.get("role", "Unknown")
            self.cursor.execute(
                """
                INSERT INTO audit_logs (username, role, action, target, status, description)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (username, role, action, target, status, description)
            )
            self.conn_db.commit()
        except Exception as e:
            print(f"Error logging audit: {e}")

    def init_db(self):
        """初始化数据库和表"""
        conn = self.get_db_conn()
        cur = conn.cursor()

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL,
                public_key TEXT DEFAULT '',
                role TEXT DEFAULT 'Staff',
                department TEXT DEFAULT 'Default',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT,
                role TEXT,
                action TEXT,
                target TEXT,
                status TEXT,
                description TEXT,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS offline_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                to_user TEXT NOT NULL,
                from_user TEXT NOT NULL,
                msg_type TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                delivered_at TEXT
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS offline_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                to_user TEXT NOT NULL,
                from_user TEXT NOT NULL,
                filename TEXT NOT NULL,
                filepath TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                signature TEXT NOT NULL,
                encrypted_key_hex TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                delivered_at TEXT
            )
            """
        )

        conn.commit()
        conn.close()

    def get_db_conn(self):
        """获取 SQLite 连接（最小改造阶段使用）。"""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def load_offline_messages(self):
        if not os.path.exists(OFFLINE_MSG_FILE):
            return {}
        with open(OFFLINE_MSG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)

    def save_offline_messages(self, offline_msgs):
        with open(OFFLINE_MSG_FILE, "w", encoding="utf-8") as f:
            json.dump(offline_msgs, f, ensure_ascii=False, indent=2)

    def load_users(self):
        conn = self.get_db_conn()
        cur = conn.cursor()
        cur.execute("SELECT username, password_hash, public_key FROM users")
        rows = cur.fetchall()

        # 兼容首次迁移：若数据库为空且存在旧 JSON，则导入一次
        if not rows and os.path.exists(USERS_FILE):
            with open(USERS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for username, info in data.items():
                cur.execute(
                    """
                    INSERT INTO users (username, password_hash, public_key)
                    VALUES (?, ?, ?)
                    ON CONFLICT(username) DO UPDATE SET
                        password_hash=excluded.password_hash,
                        public_key=excluded.public_key
                    """,
                    (
                        username,
                        info.get("password_hash", ""),
                        info.get("public_key", ""),
                    ),
                )
            conn.commit()
            cur.execute("SELECT username, password_hash, public_key FROM users")
            rows = cur.fetchall()

        passwords = {row["username"]: row["password_hash"] for row in rows}
        pubkeys = {row["username"]: row["public_key"] for row in rows}
        conn.close()
        return passwords, pubkeys

    def save_users(self, passwords, pubkeys):
        conn = self.get_db_conn()
        cur = conn.cursor()
        for username, password_hash in passwords.items():
            cur.execute(
                """
                INSERT INTO users (username, password_hash, public_key)
                VALUES (?, ?, ?)
                ON CONFLICT(username) DO UPDATE SET
                    password_hash=excluded.password_hash,
                    public_key=excluded.public_key
                """,
                (username, password_hash, pubkeys.get(username, "")),
            )
        conn.commit()
        conn.close()

    def load_offline_index(self):
        if not os.path.exists(OFFLINE_INDEX_FILE):
            return {}
        with open(OFFLINE_INDEX_FILE, "r", encoding="utf-8") as f:
            return json.load(f)

    def save_offline_index(self, offline_files):
        # 只保存仍存在的文件记录
        serializable = {
            target: [
                list(record) for record in records
                if os.path.exists(record[2])
            ]
            for target, records in offline_files.items()
        }
        with open(OFFLINE_INDEX_FILE, "w", encoding="utf-8") as f:
            json.dump(serializable, f, ensure_ascii=False, indent=2)

# 配置日志系统
def setup_logger(name, log_file, level=logging.INFO):
    """
    设置日志记录器
    
    参数:
        name: 日志记录器名称
        log_file: 日志文件路径
        level: 日志级别
    
    返回:
        配置好的 logger 对象
    """
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # 创建文件处理器
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setFormatter(formatter)
    
    # 创建控制台处理器
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    
    # 创建 logger
    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    # 添加处理器
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logger

HOST = '127.0.0.1'
PORT = 5000

# 初始化日志记录器
server_logger = setup_logger('SERVER', 'server.log', logging.INFO)

# 创建 TCP socket
server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

# 绑定地址和端口
server.bind((HOST, PORT))

# 开始监听
server.listen()

server_logger.info("服务器启动，等待连接...")

# 用字典保存在线用户
# 格式：{用户名：连接对象}
clients = {}
# 从文件加载持久化数据
user_passwords, user_public_keys = load_users()
offline_files = load_offline_index()
# 暂存离线密钥交换 {(sender, target): encrypted_key_hex}
pending_keys = {}

def handle_client(conn, addr):
    server_logger.info(f"客户端连接：{addr}")
    
    # 初始化 username 为 None，防止未定义错误
    username = None

    try:
        # 接收登录/注册信息
        # 格式：操作类型 | 用户名 | 密码|公钥 (注册时) 或 操作类型 | 用户名 | 密码 (登录时)
        login_info = conn.recv(2048).decode()
        parts = login_info.split("|")
        
        if len(parts) < 3:
            server_logger.error(f"登录/注册格式错误：{addr}")
            conn.send("FORMAT_ERROR".encode())
            return
        
        action = parts[0]  # REGISTER 或 LOGIN
        username = parts[1]
        password = parts[2]
        
        # 处理注册
        if action == "REGISTER":
            if len(parts) != 4:
                server_logger.error(f"注册格式错误，缺少公钥：{username}")
                conn.send("FORMAT_ERROR".encode())
                return
                
            user_public_key = parts[3]
            
            if username in user_passwords:
                server_logger.warning(f"注册失败：用户 {username} 已存在")
                conn.send("USER_EXISTS".encode())
            else:
                # 保存用户信息
                user_passwords[username] = password
                user_public_keys[username] = user_public_key
                clients[username] = conn
                save_users(user_passwords, user_public_keys)

                server_logger.info(f"用户注册：{username}，公钥：{user_public_key[:20]}...")
                conn.send("REGISTER_SUCCESS".encode())
                server_logger.info(f"注册成功：{username}")
        
        # 处理登录
        elif action == "LOGIN":
            if username not in user_passwords:
                server_logger.warning(f"登录失败：用户 {username} 不存在")
                conn.send("USER_NOT_FOUND".encode())
            elif user_passwords[username] != password:
                server_logger.warning(f"登录失败：用户 {username} 密码错误")
                conn.send("WRONG_PASSWORD".encode())
            else:
                # 登录成功，更新在线状态和公钥
                if len(parts) == 4:
                    user_public_key = parts[3]
                    user_public_keys[username] = user_public_key
                    save_users(user_passwords, user_public_keys)

                clients[username] = conn
                server_logger.info(f"用户登录：{username}")
                conn.send("LOGIN_SUCCESS".encode())

                # 发送在线用户列表
                online_users = list(clients.keys())
                users_list = ",".join(online_users)
                conn.send(f"ONLINE_USERS|{users_list}".encode())
        
        else:
            server_logger.error(f"未知操作类型：{action}")
            conn.send("UNKNOWN_ACTION".encode())
            return

        # ===== 等待客户端就绪信号再发送离线文件 =====
        ready_signal = conn.recv(16).decode().strip()
        if ready_signal != "READY":
            server_logger.warning(f"未收到 READY 信号：{ready_signal}")

        # ===== 检查是否有离线消息 =====
        offline_msgs = load_offline_messages()
        if username in offline_msgs and offline_msgs[username]:
            for msg in offline_msgs[username]:
                conn.send((msg + "\n").encode())
            offline_msgs[username] = []
            save_offline_messages(offline_msgs)
            server_logger.info(f"向 {username} 发送了离线消息")

        # ===== 检查是否有离线文件 =====
        if username in offline_files:
            server_logger.info(f"用户 {username} 有离线文件，开始发送")

            for sender, filename, filepath, file_hash, signature, encrypted_key_hex in offline_files[username]:
                # 先发送 SM4 密钥（若有）
                if encrypted_key_hex:
                    key_header = f"KEY_EXCHANGE|{sender}|{encrypted_key_hex}\n"
                    conn.send(key_header.encode())
                    server_logger.info(f"转发离线 SM4 密钥：{sender} → {username}")

                filesize = os.path.getsize(filepath)
                header = f"FILE_FROM|{sender}|{filename}|{filesize}|{file_hash}|{signature}\n"
                conn.send(header.encode())

                with open(filepath, "rb") as f:
                    while True:
                        data = f.read(1024)
                        if not data:
                            break
                        conn.send(data)

            # 发送完删除记录
            offline_files.pop(username)
            save_offline_index(offline_files)
            server_logger.info(f"离线文件发送完成：{username}")
        # 用来缓存TCP数据（防止粘包）
        buffer = b""

        while True:
            chunk = conn.recv(1024)

            if not chunk:
                break

            buffer += chunk

            # 如果收到文件头（以 \n 结尾）
            if b"\n" in buffer:
                # 把文件头和后面的内容分开
                header, buffer = buffer.split(b"\n", 1)

                message = header.decode()

                # 处理密钥交换请求
                if message.startswith("KEY_EXCHANGE|"):
                    parts = message.split("|")
                    if len(parts) != 3:
                        server_logger.error(f"密钥交换格式错误：{message}")
                        continue
                        
                    _, target, encrypted_key_hex = parts
                    
                    server_logger.info(f"密钥交换请求：{username} → {target}")
                    
                    if target in clients:
                        target_conn = clients[target]
                        # 转发加密的密钥给接收方
                        key_header = f"KEY_EXCHANGE|{username}|{encrypted_key_hex}\n"
                        target_conn.send(key_header.encode())
                        server_logger.info(f"密钥已转发：{username} → {target}")
                    else:
                        # 目标不在线，暂存密钥供其上线后使用
                        pending_keys[(username, target)] = encrypted_key_hex
                        server_logger.info(f"目标 {target} 不在线，SM4 密钥已暂存")
                    continue

                # 处理文件
                if message.startswith("FILE|"):
                    parts = message.split("|")

                    if len(parts) != 6:
                        server_logger.error(f"文件头格式错误：{message}")
                        continue

                    _, target, filename, filesize, file_hash, signature = parts
                    filesize = int(filesize)

                    server_logger.info(f"文件传输：{username} → {target}，文件：{filename}，大小：{filesize} 字节")

                    # 接收加密文件到临时文件
                    filepath = "server_" + filename
                    received_size = 0
                    
                    with open(filepath, "wb") as f:
                        # 如果 buffer 里已经有部分文件数据，先写入（但不超过 filesize）
                        if len(buffer) > 0:
                            actual_write = min(len(buffer), filesize)
                            f.write(buffer[:actual_write])
                            received_size = actual_write
                            # 更新 buffer，移除已使用的数据
                            if actual_write < len(buffer):
                                buffer = buffer[actual_write:]
                            else:
                                buffer = b""

                        # 继续接收剩余部分
                        while received_size < filesize:
                            chunk = conn.recv(1024)
                            need = filesize - received_size
                            write_data = chunk[:need]
                            f.write(write_data)
                            received_size += len(write_data)
                            if len(chunk) > need:
                                buffer = chunk[need:] + buffer

                    server_logger.info(f"文件接收完成：{filename}")
                    # ===== 文件接收完成后处理转发 =====
                    filepath = "server_" + filename

                    if target in clients:
                        server_logger.info(f"目标 {target} 在线，开始转发")

                        target_conn = clients[target]

                        header = f"FILE_FROM|{username}|{filename}|{filesize}|{file_hash}|{signature}\n"
                        target_conn.send(header.encode())

                        with open(filepath, "rb") as f:
                            while True:
                                data = f.read(1024)
                                if not data:
                                    break
                                target_conn.send(data)

                        server_logger.info(f"文件已成功转发：{filename} → {target}")
                        # 清理服务器临时文件
                        os.remove(filepath)

                    else:
                        server_logger.info(f"目标 {target} 不在线，保存为离线文件")

                        if target not in offline_files:
                            offline_files[target] = []

                        # 取出之前暂存的 SM4 密钥（KEY_EXCHANGE 先于 FILE 到达）
                        encrypted_key_hex = pending_keys.pop((username, target), None)
                        offline_files[target].append(
                            (username, filename, filepath, file_hash, signature, encrypted_key_hex)
                        )
                        save_offline_index(offline_files)

                        server_logger.info(f"离线文件已保存：{filename}")
                        conn.send("对方不在线，文件已保存".encode())
                elif message.startswith("MSG|") or message.startswith("ENC_MSG|"):
                    parts = message.split("|")
                    if len(parts) >= 3:
                        msg_type = parts[0]
                        target_user = parts[1]
                        content = "|".join(parts[2:])

                        forward_msg = f"{msg_type}|{username}|{content}"

                        if target_user in clients:
                            clients[target_user].send((forward_msg + "\n").encode())
                            server_logger.info(f"已转发消息：{username} -> {target_user} ({msg_type})")
                        else:
                            # 存入离线消息
                            offline_msgs = load_offline_messages()
                            if target_user not in offline_msgs:
                                offline_msgs[target_user] = []
                            offline_msgs[target_user].append(forward_msg)
                            save_offline_messages(offline_msgs)
                            server_logger.info(f"已存入离线消息：{username} -> {target_user} ({msg_type})")
                # 处理获取用户列表请求
                if message == "GET_USERS":
                    if not rbac_control.check_permission(self.users[current_user]["role"], "view_all_users"):
                        self._log_audit(current_user, "GET_USERS", "System", "FAIL", "Permission denied")
                        conn.sendall(b"FAIL|Permission denied")
                        continue

                    self._log_audit(current_user, "GET_USERS", "System", "SUCCESS")
                    user_list = list(self.users.keys())
                    conn.sendall(f"USER_LIST|{','.join(user_list)}".encode())

                elif command == "FILE":
                    if not rbac_control.check_permission(self.users[current_user]["role"], "send_file"):
                        self._log_audit(current_user, "SEND_FILE", "N/A", "FAIL", "Permission denied")
                        conn.sendall(b"FAIL|Permission denied to send files.")
                        continue
                    
                    _, filename, file_size, targets_str, file_hash = data.split("|", 4)
                    targets = targets_str.split(',')
                    print(f"Receiving file '{filename}' ({file_size} bytes) for {targets} from {current_user}")
                    self._log_audit(current_user, "SEND_FILE", f"{filename} to {targets_str}", "PENDING")

                    # ... (rest of the file handling logic)

                elif command == "MSG" or command == "ENC_MSG":
                    if not rbac_control.check_permission(self.users[current_user]["role"], "send_message"):
                        self._log_audit(current_user, "SEND_MESSAGE", "N/A", "FAIL", "Permission denied")
                        conn.sendall(b"FAIL|Permission denied to send messages.")
                        continue

                    # ... (rest of the message handling logic)
                else:
                    server_logger.warning(f"未知消息类型：{message}")

    except Exception as e:
        server_logger.error(f"发生错误：{e}")

    finally:
        # 用户断开连接
        if username:
            server_logger.info(f"用户 {username} 下线")
            clients.pop(username, None)
        else:
            server_logger.info(f"客户端 {addr} 断开连接")
        conn.close()

# 主循环：不断接受新客户端
while True:
    conn, addr = server.accept()

    # 每个客户端一个线程
    thread = threading.Thread(target=handle_client, args=(conn, addr))
    thread.start()