import socket
import threading
import os
import json
import sqlite3
import hashlib
from datetime import datetime
import configparser
import sys

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from auth_module import rbac_control

class FileServer:
    def __init__(self, host, port, db_path='gmfs.db'):
        self.host = host
        self.port = port
        self.server_socket = None
        self.users = {}  # {username: {online: bool, conn: socket, pubkey: str, role: str, dept: str}}
        self.transfer_tasks = {} # {task_id: {info}}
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

    def _send_offline_files_list(self, conn, username):
        """检查并发送用户的离线文件列表"""
        self.cursor.execute(
            "SELECT id, from_user, filename, created_at FROM offline_files WHERE to_user = ? AND delivered_at IS NULL",
            (username,)
        )
        files = self.cursor.fetchall()
        if files:
            files_data = [dict(row) for row in files]
            response = f"OFFLINE_FILES|{json.dumps(files_data)}\n"
            conn.send(response.encode())
            print(f"Sent offline file list to {username}: {files_data}")

    def _handle_download_request(self, conn, username, file_id):
        """处理客户端的文件下载请求"""
        self.cursor.execute(
            "SELECT * FROM offline_files WHERE id = ? AND to_user = ?",
            (file_id, username)
        )
        file_info = self.cursor.fetchone()

        if not file_info:
            conn.send(f"DOWNLOAD_ERROR|File with ID {file_id} not found for you.\n".encode())
            return

        filepath = file_info["filepath"]
        if not os.path.exists(filepath):
            conn.send(f"DOWNLOAD_ERROR|File {file_info['filename']} is no longer available on the server.\n".encode())
            return

        try:
            # 1. 发送文件元数据
            file_meta = {
                "from_user": file_info["from_user"],
                "filename": file_info["filename"],
                "filesize": os.path.getsize(filepath),
                "file_hash": file_info["file_hash"],
                "signature": file_info["signature"],
                "encrypted_key_hex": file_info["encrypted_key_hex"]
            }
            header = f"FILE_DOWNLOAD_META|{json.dumps(file_meta)}\n"
            conn.send(header.encode())

            # 2. 发送文件内容
            with open(filepath, "rb") as f:
                while chunk := f.read(4096):
                    conn.send(chunk)
            
            print(f"Successfully sent file {file_info['filename']} to {username}")

            # 3. 标记为已送达
            self.cursor.execute(
                "UPDATE offline_files SET delivered_at = CURRENT_TIMESTAMP WHERE id = ?",
                (file_id,)
            )
            self.conn_db.commit()

        except Exception as e:
            print(f"Error during file download for {username}: {e}")
            conn.send(f"DOWNLOAD_ERROR|An unexpected error occurred: {e}\n".encode())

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

                # 登录成功后，发送离线文件列表
                self._send_offline_files_list(conn, username)

                # 广播用户列表更新
                self._broadcast_user_list()

        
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

                if message.startswith("DOWNLOAD_FILE|"):
                    try:
                        _, file_id_str = message.split("|", 1)
                        file_id = int(file_id_str)
                        self._handle_download_request(conn, username, file_id)
                    except (ValueError, IndexError) as e:
                        print(f"Invalid download request: {message}, error: {e}")
                    continue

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

                    # 目标不在线，将文件信息存入数据库
                    if not rbac_control.check_permission(self.users[username]['role'], 'send_offline_file'):
                        self._log_audit(username, 'send_offline_file', target, 'failed', 'Permission denied')
                        conn.send(b"ERROR|Permission denied to send offline files.\n")
                        os.remove(filepath) # 删除临时文件
                        continue

                    self.cursor.execute(
                        """
                        INSERT INTO offline_files (to_user, from_user, filename, filepath, file_hash, signature, encrypted_key_hex)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (target, username, filename, filepath, file_hash, signature, encrypted_key_hex)
                    )
                    self.conn_db.commit()
                    self._log_audit(username, 'send_offline_file', target, 'success', f"File: {filename}")
                    conn.send(f"INFO|User {target} is offline. File queued for delivery.\n".encode())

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
                    all_users_info = []
                    for u, u_info in self.users.items():
                        all_users_info.append({
                            "username": u,
                            "online": u_info['online'],
                            "public_key": u_info.get('pubkey', ''),
                            "role": u_info.get('role', 'Staff'),
                            "department": u_info.get('department', 'Default')
                        })
                    conn.sendall(f"USER_LIST|{json.dumps(all_users_info)}".encode())

                elif message == "GET_ALL_USERS_ADMIN":
                    if not rbac_control.check_permission(self.users[username]['role'], 'manage_users'):
                        self._log_audit(username, 'get_all_users', 'System', 'failed', 'Permission denied')
                        conn.send(b"ERROR|Permission denied.\n")
                        continue
                    
                    self.cursor.execute("SELECT username, role, department, created_at FROM users")
                    all_users = [dict(row) for row in self.cursor.fetchall()]
                    for user in all_users:
                        user['online'] = user['username'] in self.users and self.users[user['username']]['online']
                    
                    conn.send(f"ALL_USERS_LIST_ADMIN|{json.dumps(all_users)}\n".encode())
                    self._log_audit(username, 'get_all_users', 'System', 'success')

                elif message == "GET_AUDIT_LOGS":
                    if not rbac_control.check_permission(self.users[username]['role'], 'view_audit_log'):
                        self._log_audit(username, 'get_audit_logs', 'System', 'failed', 'Permission denied')
                        conn.send(b"ERROR|Permission denied.\n")
                        continue

                    self.cursor.execute("SELECT * FROM audit_logs ORDER BY timestamp DESC LIMIT 100") # Limit to recent 100
                    logs = [dict(row) for row in self.cursor.fetchall()]
                    conn.send(f"AUDIT_LOGS_DATA|{json.dumps(logs)}\n".encode())
                    self._log_audit(username, 'get_audit_logs', 'System', 'success')

                elif command == "FILE_INIT":
                    if not rbac_control.check_permission(self.users[current_user]["role"], "send_file"):
                        self._log_audit(current_user, "FILE_INIT", "N/A", "FAIL", "Permission denied")
                        conn.sendall(f"TX_REJECT|{params[0]}|Permission denied".encode())
                        continue
                    
                    try:
                        task_id, filename, file_size_str, file_hash, targets_str = params
                        file_size = int(file_size_str)
                        targets = targets_str.split(',')
                        
                        # Store task info
                        self.transfer_tasks[task_id] = {
                            "from": current_user,
                            "filename": filename,
                            "size": file_size,
                            "hash": file_hash,
                            "targets": targets,
                            "received_size": 0,
                            "chunks": {},
                            "status": "pending"
                        }
                        
                        # Create a temporary file to assemble chunks
                        temp_dir = os.path.join("server", "data", "temp")
                        os.makedirs(temp_dir, exist_ok=True)
                        self.transfer_tasks[task_id]["filepath"] = os.path.join(temp_dir, task_id)

                        self._log_audit(current_user, "FILE_INIT", f"{filename} to {targets_str}", "SUCCESS")
                        conn.sendall(f"TX_START|{task_id}".encode())
                        print(f"Task {task_id} initiated for {filename}.")

                    except (ValueError, IndexError) as e:
                        self._log_audit(current_user, "FILE_INIT", "N/A", "FAIL", f"Invalid format: {e}")
                        conn.sendall(b"FAIL|Invalid FILE_INIT format")

                elif command == "FILE_CHUNK":
                    try:
                        task_id, chunk_index_str, chunk_data = data.split("|", 2)
                        chunk_index = int(chunk_index_str)
                        task = self.transfer_tasks.get(task_id)

                        if not task or task["from"] != current_user:
                            # Security: ensure the sender is the task owner
                            conn.sendall(b"FAIL|Invalid task ID or permission denied")
                            continue
                        
                        # This is a simplified way to store chunks. For production, a more robust
                        # method (like writing directly to the file at offsets) would be better.
                        task["chunks"][chunk_index] = chunk_data.encode('latin-1') # Assuming data is sent raw
                        task["received_size"] += len(chunk_data)
                        
                        # Simple progress print on the server
                        progress = (task['received_size'] / task['size'] * 100) if task['size'] > 0 else 0
                        sys.stdout.write(f"\rTask {task_id[:8]}: Receiving '{task['filename']}' - {progress:.2f}%")
                        sys.stdout.flush()

                    except (ValueError, IndexError) as e:
                        print(f"\nError processing chunk: {e}")

                elif command == "TX_COMPLETE":
                    task_id = params[0]
                    task = self.transfer_tasks.get(task_id)
                    if not task or task["from"] != current_user:
                        continue

                    print(f"\nTask {task_id[:8]} completed by client. Verifying...")
                    
                    # Assemble the file from chunks
                    try:
                        with open(task["filepath"], "wb") as f:
                            for i in sorted(task["chunks"].keys()):
                                f.write(task["chunks"][i])
                        
                        # Verify file integrity
                        received_hash = calculate_sm3(task["filepath"])
                        if received_hash == task["hash"]:
                            print(f"File '{task['filename']}' hash verified.")
                            self._log_audit(current_user, "SEND_FILE", task['filename'], "SUCCESS")
                            # Distribute file to targets
                            self._distribute_file(task["from"], task["filename"], task["filepath"], task["targets"])
                        else:
                            print(f"File '{task['filename']}' hash mismatch! Expected {task['hash']}, got {received_hash}")
                            self._log_audit(current_user, "SEND_FILE", task['filename'], "FAIL", "Hash mismatch")
                        
                        # Clean up
                        del self.transfer_tasks[task_id]
                        os.remove(task["filepath"])

                    except Exception as e:
                        print(f"Error assembling file for task {task_id}: {e}")
                        self._log_audit(current_user, "SEND_FILE", task['filename'], "FAIL", f"Server error: {e}")

                elif command == "TX_CANCEL":
                    task_id = params[0]
                    if task_id in self.transfer_tasks and self.transfer_tasks[task_id]["from"] == current_user:
                        del self.transfer_tasks[task_id]
                        temp_filepath = os.path.join("server", "data", "temp", task_id)
                        if os.path.exists(temp_filepath):
                            os.remove(temp_filepath)
                        self._log_audit(current_user, "SEND_FILE", "N/A", "CANCELLED")
                        print(f"\nTask {task_id[:8]} cancelled by user.")

                elif command == "KEY_EXCHANGE":
                    _, username, pubkey = data.split("|", 2)
                    if username in self.users:
                        self.users[username]["public_key"] = pubkey
                        self._log_audit(username, "KEY_EXCHANGE", "System", "SUCCESS")
                        conn.sendall(f"KEY_EXCHANGE|{username}|{pubkey}".encode())
                    else:
                        self._log_audit(username, "KEY_EXCHANGE", "System", "FAIL", "User not found")
                        conn.sendall(b"FAIL|User not found")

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

def main():
    # 读取配置文件
    config = configparser.ConfigParser()
    config.read('config.ini')
    
    server_host = config.get('server', 'host', fallback='127.0.0.1')
    server_port = config.getint('server', 'port', fallback=12345)

    # 启动服务器
    file_server = FileServer(host=server_host, port=server_port)
    file_server.start()

if __name__ == "__main__":
    # 这个文件作为模块被导入时，不应该执行 main()
    # 启动服务器的逻辑已经移到根目录的 run_server.py
    pass