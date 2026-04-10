import socket
import threading
import os
import json
import sqlite3
import hashlib
from datetime import datetime
import configparser
import sys
import logging
import time  # 添加 time 模块导入
from crypto.sm3_hash import calculate_sm3

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from auth_module import rbac_control

class FileServer:
    def __init__(self, host, port, db_path='gmfs.db'):
        self.host = host
        self.port = port
        self.server_socket = None
        # 在线用户字典: {username: {online: bool, conn: socket, role: str, dept: str}}
        self.users = {}
        self.transfer_tasks = {}  # {task_id: {info}}
        self.scheduled_tasks = []  # 定时任务列表
        self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.server_dir = os.path.dirname(os.path.abspath(__file__))
        self.data_dir = os.path.join(self.server_dir, "data")
        self.files_dir = os.path.join(self.data_dir, "files")
        self.tmp_dir = os.path.join(self.data_dir, "tmp")
        self.offline_index_path = os.path.join(self.data_dir, "offline_index.json")
        self.scheduled_tasks_path = os.path.join(self.base_dir, "scheduled_tasks.json")

        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(self.files_dir, exist_ok=True)
        os.makedirs(self.tmp_dir, exist_ok=True)

        if not os.path.isabs(db_path):
            self.db_path = os.path.join(self.base_dir, db_path)
        else:
            self.db_path = db_path
        self.conn_db = None
        self.cursor = None
        # 数据库访问锁，防止并发问题
        self.db_lock = threading.RLock()
        # 在线会话锁，避免同账号并发登录导致状态竞争
        self.users_lock = threading.RLock()
        # 配置日志
        logging.basicConfig(level=logging.INFO,
                            format='%(asctime)s - %(levelname)s - %(message)s')

    def _normalize_role(self, role):
        """统一角色值，兼容历史 Staff 和中文角色名。"""
        return rbac_control.normalize_role(role)

    def _normalize_department(self, department):
        """统一部门值，空值回落到 Default。"""
        normalized_department = (department or "").strip()
        return normalized_department or "Default"

    def _list_departments(self, cursor=None):
        """获取当前可用部门列表。"""
        local_conn = None
        if cursor is None:
            local_conn = self.get_db_conn()
            cursor = local_conn.cursor()

        try:
            cursor.execute("SELECT name FROM departments ORDER BY name COLLATE NOCASE ASC")
            departments = [row["name"] for row in cursor.fetchall() if row["name"]]
            return departments
        finally:
            if local_conn:
                local_conn.close()

    def _department_exists(self, department, cursor=None):
        """检查部门是否已创建。"""
        normalized_department = (department or "").strip()
        if not normalized_department:
            return False

        local_conn = None
        if cursor is None:
            local_conn = self.get_db_conn()
            cursor = local_conn.cursor()

        try:
            cursor.execute("SELECT 1 FROM departments WHERE name = ? LIMIT 1", (normalized_department,))
            return cursor.fetchone() is not None
        finally:
            if local_conn:
                local_conn.close()

    def _validate_username(self, username):
        """校验用户名格式。"""
        normalized_username = (username or "").strip()
        if len(normalized_username) < 3 or len(normalized_username) > 32:
            return False, "用户名长度需在 3-32 之间"
        if not all(ch.isalnum() or ch == "_" for ch in normalized_username):
            return False, "用户名仅支持字母、数字和下划线"
        return True, ""

    def _validate_password(self, password):
        """校验密码强度。"""
        raw_password = password or ""
        if len(raw_password) < 8:
            return False, "密码长度至少 8 位"
        if not any(ch.isalpha() for ch in raw_password):
            return False, "密码需包含至少 1 个字母"
        if not any(ch.isdigit() for ch in raw_password):
            return False, "密码需包含至少 1 个数字"
        return True, ""

    def _validate_account_fields(self, username, password, enforce_username_policy=True):
        """统一账号字段校验。"""
        normalized_username = (username or "").strip()
        if not normalized_username:
            return False, "用户名不能为空"
        if enforce_username_policy:
            ok, msg = self._validate_username(normalized_username)
            if not ok:
                return False, msg
        ok, msg = self._validate_password(password)
        if not ok:
            return False, msg
        return True, ""

    def _log_audit(self, username, action, target, status, description=""):
        """记录审计日志"""
        try:
            user_info = self.users.get(username, {})
            role = user_info.get("role", "Unknown")

            with self.db_lock:
                conn = self.get_db_conn()
                cur = conn.cursor()
                cur.execute(
                    """
                    INSERT INTO audit_logs (username, role, action, target, status, description)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (username, role, action, target, status, description)
                )
                conn.commit()
                conn.close()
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
                role TEXT DEFAULT 'Employee',
                department TEXT DEFAULT 'Default',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS departments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                created_by TEXT DEFAULT 'system',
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

        # 兼容历史数据：将旧角色/空部门标准化，避免前后端出现多套角色值。
        cur.execute("SELECT username, role, department FROM users")
        normalized_updates = []
        for row in cur.fetchall():
            normalized_role = self._normalize_role(row["role"])
            normalized_department = self._normalize_department(row["department"])
            if row["role"] != normalized_role or row["department"] != normalized_department:
                normalized_updates.append((normalized_role, normalized_department, row["username"]))

        if normalized_updates:
            cur.executemany(
                "UPDATE users SET role = ?, department = ? WHERE username = ?",
                normalized_updates,
            )

        # 同步历史 users 中已有部门到部门表，确保升级后可直接使用。
        cur.execute("INSERT OR IGNORE INTO departments (name, created_by) VALUES ('Default', 'system')")
        cur.execute("SELECT DISTINCT department FROM users")
        department_rows = cur.fetchall()
        department_inserts = []
        for row in department_rows:
            normalized_department = self._normalize_department(row["department"])
            department_inserts.append((normalized_department, "system"))

        if department_inserts:
            cur.executemany(
                "INSERT OR IGNORE INTO departments (name, created_by) VALUES (?, ?)",
                department_inserts,
            )

        conn.commit()
        conn.close()

    def get_db_conn(self):
        """获取 SQLite 连接（最小改造阶段使用）。"""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def start(self):
        """启动服务器"""
        self.init_db()
        self.conn_db = self.get_db_conn()
        self.cursor = self.conn_db.cursor()
        
        # 加载定时任务
        self._load_scheduled_tasks()
        
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen()
        logging.info(f"服务器已在 {self.host}:{self.port} 启动，等待连接...")

        # 启动定时任务检查线程
        task_checker = threading.Thread(target=self._scheduled_task_checker, daemon=True)
        task_checker.start()

        try:
            while True:
                conn, addr = self.server_socket.accept()
                logging.info(f"新的客户端连接：{addr}")
                thread = threading.Thread(target=self.handle_client, args=(conn, addr))
                thread.start()
        except KeyboardInterrupt:
            logging.info("服务器正在关闭...")
        finally:
            if self.server_socket:
                self.server_socket.close()
            if self.conn_db:
                self.conn_db.close()

    def _scheduled_task_checker(self):
        """定时任务检查器线程"""
        while True:
            try:
                self._check_scheduled_tasks()
                time.sleep(30)  # 每30秒检查一次
            except Exception as e:
                logging.error(f"定时任务检查器错误: {e}")
                time.sleep(30)

    def handle_client(self, conn, addr):
        """处理单个客户端连接"""
        # 为每个客户端创建独立的数据库连接，避免并发问题
        conn_db = self.get_db_conn()
        cursor = conn_db.cursor()
        
        current_user = None
        try:
            # 认证前设置超时，避免连接建立后长期不发首包导致线程被占用。
            conn.settimeout(15)
            # 接收登录/注册信息
            login_info = conn.recv(2048).decode()
            parts = login_info.split("|")

            if not parts:
                logging.error(f"登录/注册格式错误：{addr}")
                conn.send("FORMAT_ERROR".encode())
                return

            action = (parts[0] or "").strip()

            # 注册前部门查询：允许未登录客户端读取部门列表。
            if action == "GET_DEPARTMENTS":
                departments = self._list_departments(cursor)
                conn.sendall(f"DEPARTMENTS|{json.dumps(departments)}".encode())
                return
            
            if len(parts) < 3:
                logging.error(f"登录/注册格式错误：{addr}")
                conn.send("FORMAT_ERROR".encode())
                return

            username = (parts[1] or "").strip()

            if not username:
                logging.error(f"登录/注册用户名为空：{addr}")
                conn.sendall(b"FAIL|Username is required")
                return
            
            if action == "REGISTER":
                if len(parts) != 5:
                    logging.error(f"注册格式错误: {login_info}")
                    conn.sendall(b"FAIL|Invalid registration format")
                    return
                
                password = parts[2]
                role = self._normalize_role(parts[3])
                department_raw = (parts[4] or "").strip()

                if not department_raw:
                    conn.sendall(b"FAIL|Department is required")
                    return
                if not self._department_exists(department_raw, cursor):
                    conn.sendall(b"FAIL|Department does not exist. Please contact admin.")
                    return
                department = self._normalize_department(department_raw)

                valid, reason = self._validate_account_fields(
                    username,
                    password,
                    enforce_username_policy=False,
                )
                if not valid:
                    conn.sendall(f"FAIL|{reason}".encode())
                    return

                # 自助注册仅允许创建部门员工，管理角色请使用已登录会话创建。
                if role != "Employee":
                    logging.warning(f"注册失败：用户 {username} 尝试自助注册高权限角色 {role}")
                    conn.sendall(b"FAIL|Self-registration only allows Employee role")
                    return
                
                cursor.execute("SELECT username FROM users WHERE username = ?", (username,))
                if cursor.fetchone():
                    logging.warning(f"注册失败：用户 {username} 已存在")
                    conn.sendall(b"FAIL|User already exists")
                else:
                    password_hash = hashlib.sha256(password.encode()).hexdigest()
                    cursor.execute(
                        "INSERT INTO users (username, password_hash, role, department) VALUES (?, ?, ?, ?)",
                        (username, password_hash, role, department)
                    )
                    conn_db.commit()
                    logging.info(f"用户注册成功: {username}")
                    conn.sendall(b"SUCCESS|Registration successful")

            elif action == "LOGIN":
                password = parts[2]
                password_hash = hashlib.sha256(password.encode()).hexdigest()

                # 使用锁保护数据库查询
                with self.db_lock:
                    cursor.execute("SELECT * FROM users WHERE username = ? AND password_hash = ?", (username, password_hash))
                    user_data = cursor.fetchone()

                if user_data:
                    normalized_role = self._normalize_role(user_data["role"])
                    normalized_department = self._normalize_department(user_data["department"])

                    if normalized_role != user_data["role"] or normalized_department != user_data["department"]:
                        cursor.execute(
                            "UPDATE users SET role = ?, department = ? WHERE username = ?",
                            (normalized_role, normalized_department, username)
                        )
                        conn_db.commit()

                    with self.users_lock:
                        existing_session = self.users.get(username)
                        if existing_session and existing_session.get("online"):
                            logging.warning(f"登录拒绝：用户 {username} 已在线")
                            conn.sendall(b"FAIL|User already online")
                            return

                        current_user = username
                        self.users[current_user] = {
                            "online": True,
                            "conn": conn,
                            "role": normalized_role,
                            "department": normalized_department,
                            "username": user_data["username"]
                        }
                    logging.info(f"用户登录成功: {current_user} ({normalized_role})")
                    
                    user_info = dict(user_data)
                    user_info["role"] = normalized_role
                    user_info["department"] = normalized_department
                    user_info_json = json.dumps(user_info)
                    conn.sendall(f"LOGIN_SUCCESS|{user_info_json}".encode())
                    
                    self._send_offline_messages(conn, current_user, cursor)
                    self._send_offline_files_list(conn, current_user, cursor)
                    self._broadcast_user_list(cursor)
                else:
                    logging.warning(f"登录失败：用户 {username} 密码错误或不存在")
                    conn.sendall(b"FAIL|Invalid username or password")
            
            else:
                logging.error(f"未知操作: {action}")
                conn.sendall(b"FAIL|Unknown action")
                return

            if not current_user:
                return

            # 认证完成后恢复阻塞模式，后续由协议循环处理。
            conn.settimeout(None)

            buffer = b""
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                
                buffer += chunk
                
                while b"\n" in buffer:
                    message_raw, buffer = buffer.split(b"\n", 1)
                    self._process_message(current_user, message_raw.decode(), cursor, conn_db)

        except socket.timeout:
            logging.info(f"客户端 {addr} 首包超时，已断开连接。")
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            logging.info(f"客户端 {addr} 意外断开连接。")
        except Exception as e:
            logging.error(f"处理客户端 {addr} 时发生错误: {e}", exc_info=True)
        finally:
            # 关闭此连接的数据库连接
            try:
                cursor.close()
                conn_db.close()
            except:
                pass
            
            should_broadcast_user_list = False
            if current_user:
                with self.users_lock:
                    user_session = self.users.get(current_user)
                    # 仅清理本连接对应的在线会话，避免误删同名新连接
                    if user_session and user_session.get("conn") is conn:
                        self.users[current_user]["online"] = False
                        del self.users[current_user]
                        should_broadcast_user_list = True
            if should_broadcast_user_list:
                logging.info(f"用户 {current_user} 下线。")
                self._broadcast_user_list()
            conn.close()

    def _process_message(self, current_user, message, cursor=None, conn_db=None):
        """处理来自客户端的单条消息"""
        if cursor is None:
            cursor = self.cursor
        if conn_db is None:
            conn_db = self.conn_db
        
        conn = self.users[current_user]["conn"]
        try:
            message = message.strip()
            if not message:
                return

            command, *params = message.split("|")
            
            if command == "KEY_EXCHANGE":
                # 处理客户端的公钥交换
                if len(params) >= 2:
                    username = params[0]
                    public_key = params[1]
                    if username == current_user:
                        # 保存用户的公钥到内存和数据库
                        if current_user in self.users:
                            self.users[current_user]["public_key"] = public_key
                        # 同时保存到数据库
                        cursor.execute(
                            "UPDATE users SET public_key = ? WHERE username = ?",
                            (public_key, current_user)
                        )
                        conn_db.commit()
                        logging.info(f"用户 {current_user} 的公钥已保存")
                        # 广播更新后的用户列表
                        self._broadcast_user_list(cursor)
            
            elif command == "GET_USERS":
                if not rbac_control.check_permission(self.users[current_user]["role"], "view_all_users"):
                    self._log_audit(current_user, "GET_USERS", "System", "FAIL", "Permission denied")
                    conn.sendall(b"ERROR|Permission denied.\n")
                    return

                online_users = {u for u in self.users if self.users[u]["online"]}
                cursor.execute("SELECT username, public_key, role, department FROM users")
                users_from_db = cursor.fetchall()
                
                all_users_info = [
                    {
                        "username": row['username'],
                        "online": row['username'] in online_users,
                        "public_key": row['public_key'] or "",
                        "role": self._normalize_role(row['role']),
                        "department": self._normalize_department(row['department']),
                    }
                    for row in users_from_db
                ]
                conn.sendall(f"USER_LIST|{json.dumps(all_users_info)}\n".encode())

            elif command == "GET_ALL_USERS_ADMIN":
                if not rbac_control.check_permission(self.users[current_user]['role'], 'manage_users'):
                    self._log_audit(current_user, 'get_all_users', 'System', 'failed', 'Permission denied')
                    conn.send(b"ERROR|Permission denied.\n")
                    return
                
                cursor.execute("SELECT username, role, department, created_at FROM users")
                all_users = [dict(row) for row in cursor.fetchall()]
                for user in all_users:
                    user['role'] = self._normalize_role(user.get('role'))
                    user['department'] = self._normalize_department(user.get('department'))
                    user['online'] = user['username'] in self.users and self.users[user['username']]['online']
                
                conn.send(f"ALL_USERS_LIST_ADMIN|{json.dumps(all_users)}\n".encode())
                self._log_audit(current_user, 'get_all_users', 'System', 'success')

            elif command == "GET_DEPARTMENTS":
                departments = self._list_departments(cursor)
                conn.sendall(f"DEPARTMENTS_LIST|{json.dumps(departments)}\n".encode())

            elif command == "CREATE_DEPARTMENT":
                requester_role = self._normalize_role(self.users[current_user].get('role'))
                if requester_role != "Admin":
                    self._log_audit(current_user, 'CREATE_DEPARTMENT', 'N/A', 'FAIL', 'Permission denied')
                    conn.sendall(b"CREATE_DEPARTMENT_FAIL|Only Admin can create departments.\n")
                    return

                if len(params) < 1:
                    conn.sendall(b"CREATE_DEPARTMENT_FAIL|Invalid CREATE_DEPARTMENT format.\n")
                    return

                new_department = (params[0] or "").strip()
                if not new_department:
                    conn.sendall(b"CREATE_DEPARTMENT_FAIL|Department name cannot be empty.\n")
                    return
                if len(new_department) > 64:
                    conn.sendall(b"CREATE_DEPARTMENT_FAIL|Department name is too long.\n")
                    return
                if self._department_exists(new_department, cursor):
                    conn.sendall(b"CREATE_DEPARTMENT_FAIL|Department already exists.\n")
                    return

                cursor.execute(
                    "INSERT INTO departments (name, created_by) VALUES (?, ?)",
                    (new_department, current_user),
                )
                conn_db.commit()
                self._log_audit(current_user, 'CREATE_DEPARTMENT', new_department, 'SUCCESS')
                conn.sendall(f"CREATE_DEPARTMENT_SUCCESS|部门 {new_department} 创建成功\n".encode())

            elif command == "CREATE_USER":
                if len(params) < 4:
                    conn.sendall(b"CREATE_USER_FAIL|Invalid CREATE_USER format.\n")
                    return

                requester_role = self._normalize_role(self.users[current_user].get('role'))
                requester_department = self._normalize_department(self.users[current_user].get('department'))

                new_username = (params[0] or "").strip()
                new_password = params[1] or ""
                new_role = self._normalize_role(params[2])
                new_department = self._normalize_department(params[3])

                if not new_username or not new_password:
                    conn.sendall(b"CREATE_USER_FAIL|Username or password cannot be empty.\n")
                    return

                if not self._department_exists(new_department, cursor):
                    conn.sendall(b"CREATE_USER_FAIL|Department does not exist. Please create it first.\n")
                    return

                valid, reason = self._validate_account_fields(new_username, new_password)
                if not valid:
                    conn.sendall(f"CREATE_USER_FAIL|{reason}\n".encode())
                    return

                can_manage_all = rbac_control.check_permission(requester_role, 'manage_users')
                can_manage_department = rbac_control.check_permission(requester_role, 'manage_department_users')

                if not can_manage_all and not can_manage_department:
                    self._log_audit(current_user, 'CREATE_USER', new_username, 'FAIL', 'Permission denied')
                    conn.sendall(b"CREATE_USER_FAIL|Permission denied.\n")
                    return

                if can_manage_department and not can_manage_all:
                    if new_role != "Employee":
                        self._log_audit(current_user, 'CREATE_USER', new_username, 'FAIL', 'Manager role escalation denied')
                        conn.sendall(b"CREATE_USER_FAIL|Manager can only create Employee users.\n")
                        return
                    if new_department != requester_department:
                        self._log_audit(current_user, 'CREATE_USER', new_username, 'FAIL', 'Cross-department create denied')
                        conn.sendall(b"CREATE_USER_FAIL|Manager can only create users in own department.\n")
                        return

                cursor.execute("SELECT username FROM users WHERE username = ?", (new_username,))
                if cursor.fetchone():
                    conn.sendall(b"CREATE_USER_FAIL|User already exists.\n")
                    return

                password_hash = hashlib.sha256(new_password.encode()).hexdigest()
                cursor.execute(
                    "INSERT INTO users (username, password_hash, role, department) VALUES (?, ?, ?, ?)",
                    (new_username, password_hash, new_role, new_department)
                )
                conn_db.commit()

                self._log_audit(
                    current_user,
                    'CREATE_USER',
                    f"{new_username}({new_role}/{new_department})",
                    'SUCCESS'
                )
                conn.sendall(f"CREATE_USER_SUCCESS|用户 {new_username} 创建成功\n".encode())
                self._broadcast_user_list(cursor)

            elif command == "GET_AUDIT_LOGS":
                if not rbac_control.check_permission(self.users[current_user]['role'], 'view_audit_logs'):
                    self._log_audit(current_user, 'get_audit_logs', 'System', 'failed', 'Permission denied')
                    conn.send(b"ERROR|Permission denied.\n")
                    return

                cursor.execute("SELECT * FROM audit_logs ORDER BY timestamp DESC LIMIT 100")
                logs = [dict(row) for row in cursor.fetchall()]
                conn.send(f"AUDIT_LOGS_DATA|{json.dumps(logs)}\n".encode())
                self._log_audit(current_user, 'get_audit_logs', 'System', 'success')

            elif command == "BROADCAST_MSG":
                # 处理群组广播消息 - 仅 Admin 和 Manager 可发起
                if not rbac_control.check_permission(self.users[current_user]['role'], 'send_broadcast'):
                    self._log_audit(current_user, 'BROADCAST_MSG', 'System', 'FAIL', 'Permission denied')
                    conn.sendall(b"ERROR|Permission denied. Only Admin/Manager can send broadcasts.\n")
                    return
                
                if len(params) < 1:
                    conn.sendall(b"ERROR|Invalid broadcast format.\n")
                    return
                
                broadcast_content = params[0]
                self._handle_broadcast_message(current_user, broadcast_content)
                self._log_audit(current_user, 'BROADCAST_MSG', 'All Users', 'SUCCESS')

            elif command == "SCHEDULE_TASK":
                # 处理定时任务创建 - 仅 Admin 可发起
                if not rbac_control.check_permission(self.users[current_user]['role'], 'manage_users'):
                    self._log_audit(current_user, 'SCHEDULE_TASK', 'System', 'FAIL', 'Permission denied')
                    conn.sendall(b"ERROR|Permission denied. Only Admin can schedule tasks.\n")
                    return
                
                if len(params) < 3:
                    conn.sendall(b"ERROR|Invalid schedule format.\n")
                    return
                
                targets_str, file_hash, execute_time = params[0], params[1], params[2]
                targets = targets_str.split(',')
                task_id = f"task_{int(time.time())}"
                
                task_info = {
                    "task_id": task_id,
                    "creator": current_user,
                    "targets": targets,
                    "file_hash": file_hash,
                    "execute_time": execute_time,
                    "status": "pending"
                }
                
                self.scheduled_tasks.append(task_info)
                self._save_scheduled_tasks()
                conn.sendall(f"SCHEDULE_SUCCESS|{task_id}\n".encode())
                self._log_audit(current_user, 'SCHEDULE_TASK', f"Targets: {targets}", 'SUCCESS')

            elif command == "GET_SCHEDULED_TASKS":
                # 获取定时任务列表 - 仅 Admin 可查看
                if not rbac_control.check_permission(self.users[current_user]['role'], 'manage_users'):
                    self._log_audit(current_user, 'GET_SCHEDULED_TASKS', 'System', 'FAIL', 'Permission denied')
                    conn.sendall(b"ERROR|Permission denied.\n")
                    return
                
                conn.sendall(f"SCHEDULED_TASKS|{json.dumps(self.scheduled_tasks)}\n".encode())

            elif command == "SEARCH_FILES":
                # 处理文件搜索请求
                if len(params) < 1:
                    conn.sendall(b"ERROR|Invalid search format.\n")
                    return
                
                keyword = params[0].lower()
                results = []
                
                if os.path.exists(self.offline_index_path):
                    with open(self.offline_index_path, 'r', encoding='utf-8') as f:
                        offline_index = json.load(f)
                    
                    for file_hash, file_info in offline_index.items():
                        # 搜索文件名和标签
                        filename_match = keyword in file_info.get("filename", "").lower()
                        tags_match = any(keyword in tag.lower() for tag in file_info.get("tags", []))
                        
                        if filename_match or tags_match:
                            results.append({
                                "hash": file_hash,
                                "filename": file_info["filename"],
                                "uploader": file_info["uploader"],
                                "upload_time": file_info["upload_time"],
                                "tags": file_info.get("tags", [])
                            })
                
                conn.sendall(f"SEARCH_RESULTS|{json.dumps(results)}\n".encode())

            elif command == "DOWNLOAD_FILE":
                if len(params) < 1:
                    conn.sendall(b"ERROR|Invalid download format.\n")
                    return
                file_id = int(params[0])
                self._handle_download_request(conn, current_user, file_id, cursor, conn_db)

            elif command == "GET_OFFLINE_FILES":
                self._send_offline_files_list(conn, current_user, cursor)
            
            elif command == "SEND_MSG":
                if not rbac_control.check_permission(self.users[current_user]['role'], 'send_message'):
                    self._log_audit(current_user, 'SEND_MSG', 'System', 'FAIL', 'Permission denied')
                    conn.sendall(b"ERROR|Permission denied.\n")
                    return
                
                if len(params) < 2:
                    conn.sendall(b"ERROR|Invalid SEND_MSG format.\n")
                    return

                targets_str = params[0]
                msg_content = "|".join(params[1:])
                targets = targets_str.split(',')
                self._handle_send_message(current_user, targets, msg_content)

            elif command == "SEND_DEPT_MSG":
                if len(params) < 2:
                    conn.sendall(b"ERROR|Invalid SEND_DEPT_MSG format.\n")
                    return

                department = params[0].strip()
                msg_content = "|".join(params[1:])
                self._handle_department_message(current_user, department, msg_content, cursor)

            elif command == "MSG":
                # 兼容旧客户端协议: MSG|target|content
                if len(params) < 2:
                    conn.sendall(b"ERROR|Invalid MSG format.\n")
                    return
                target = params[0]
                msg_content = "|".join(params[1:])
                self._handle_send_message(current_user, [target], msg_content)

            elif command == "ENC_MSG":
                # 兼容旧客户端协议: ENC_MSG|target|encrypted_key|encrypted_message
                if len(params) < 3:
                    conn.sendall(b"ERROR|Invalid ENC_MSG format.\n")
                    return
                target = params[0]
                encrypted_message = params[2]

                if target in self.users and self.users[target]["online"]:
                    self.users[target]["conn"].sendall(f"ENC_MSG_FROM|{current_user}|{encrypted_message}\n".encode())
                    self._log_audit(current_user, "SEND_ENC_MSG", target, "SUCCESS")
                else:
                    with self.db_lock:
                        temp_conn = self.get_db_conn()
                        temp_cursor = temp_conn.cursor()
                        temp_cursor.execute(
                            "INSERT INTO offline_messages (to_user, from_user, msg_type, content) VALUES (?, ?, ?, ?)",
                            (target, current_user, 'enc', encrypted_message)
                        )
                        temp_conn.commit()
                        temp_conn.close()
                    self._log_audit(current_user, "SEND_ENC_MSG", target, "OFFLINE")

            elif command == "FILE_INIT":
                self._handle_file_init(current_user, params, cursor)
            
            elif command == "FILE_CHUNK":
                self._handle_file_chunk(current_user, params)

            elif command == "TX_COMPLETE":
                self._handle_tx_complete(current_user, params)

            elif command == "TX_CANCEL":
                self._handle_tx_cancel(current_user, params)

            elif command == "TX_ERROR":
                logging.warning(f"客户端 {current_user} 报告传输错误: {'|'.join(params)}")

            elif command == "READY":
                # 客户端就绪通知，用于协议对齐，当前无需额外处理
                pass

            else:
                logging.warning(f"收到来自 {current_user} 的未知命令: {command}")

        except Exception as e:
            logging.error(f"处理来自 {current_user} 的消息 '{message}' 时出错: {e}", exc_info=True)
            conn.sendall(b"ERROR|An internal error occurred.\n")

    def _send_offline_messages(self, conn, username, cursor=None):
        """补发离线消息并标记已投递。"""
        if cursor is None:
            cursor = self.cursor

        cursor.execute(
            """
            SELECT id, from_user, msg_type, content
            FROM offline_messages
            WHERE to_user = ? AND delivered_at IS NULL
            ORDER BY id ASC
            """,
            (username,)
        )
        rows = cursor.fetchall()
        if not rows:
            return

        delivered_ids = []
        for row in rows:
            from_user = row["from_user"]
            content = row["content"]
            msg_type = row["msg_type"]
            if msg_type == "enc":
                conn.sendall(f"ENC_MSG_FROM|{from_user}|{content}\n".encode())
            else:
                conn.sendall(f"MSG_FROM|{from_user}|{content}\n".encode())
            delivered_ids.append(row["id"])

        cursor.executemany(
            "UPDATE offline_messages SET delivered_at = CURRENT_TIMESTAMP WHERE id = ?",
            [(msg_id,) for msg_id in delivered_ids]
        )
        if cursor.connection:
            cursor.connection.commit()

    def _send_offline_files_list(self, conn, username, cursor=None):
        """检查并发送用户的离线文件列表"""
        if cursor is None:
            cursor = self.cursor
        
        cursor.execute(
            "SELECT id, from_user, filename, created_at FROM offline_files WHERE to_user = ? AND delivered_at IS NULL",
            (username,)
        )
        files = cursor.fetchall()
        if files:
            files_data = [dict(row) for row in files]
            files_list_json = json.dumps(files_data)
            conn.sendall(f"OFFLINE_FILES|{files_list_json}\n".encode())

    def _broadcast_user_list(self, cursor=None):
        """向所有在线用户广播最新的用户列表"""
        close_conn = None
        close_cursor = None
        if cursor is None:
            close_conn = self.get_db_conn()
            close_cursor = close_conn.cursor()
            cursor = close_cursor
        
        online_users = {u for u in self.users if self.users[u]["online"]}
        cursor.execute("SELECT username, public_key, role, department FROM users")
        users_from_db = cursor.fetchall()
        
        full_user_list = [
            {
                "username": row['username'],
                "online": row['username'] in online_users,
                "public_key": row['public_key'] or "",
                "role": self._normalize_role(row['role']),
                "department": self._normalize_department(row['department']),
            }
            for row in users_from_db
        ]
        
        user_list_json = json.dumps(full_user_list)
        
        for username, user_data in list(self.users.items()): # Use list to avoid runtime dict change errors
            if user_data["online"]:
                try:
                    user_data["conn"].sendall(f"USER_LIST|{user_list_json}\n".encode())
                except Exception as e:
                    logging.error(f"向 {username} 广播用户列表失败: {e}")

        if close_cursor:
            close_cursor.close()
        if close_conn:
            close_conn.close()

    def _get_department_members(self, department, cursor=None):
        """获取指定部门成员列表。"""
        local_conn = None
        if cursor is None:
            local_conn = self.get_db_conn()
            cursor = local_conn.cursor()

        try:
            cursor.execute("SELECT username FROM users WHERE department = ?", (department,))
            return [row["username"] for row in cursor.fetchall()]
        finally:
            if local_conn:
                local_conn.close()

    def _can_use_department(self, username, department):
        """判断用户是否有权限操作目标部门。"""
        user_info = self.users.get(username, {})
        role = self._normalize_role(user_info.get("role"))
        own_department = self._normalize_department(user_info.get("department"))

        if rbac_control.check_permission(role, "cross_department_communication"):
            return True
        return own_department == self._normalize_department(department)

    def _handle_department_message(self, from_user, department, message, cursor=None):
        """处理部门群消息发送。"""
        sender_conn = self.users.get(from_user, {}).get("conn")
        sender_role = self._normalize_role(self.users.get(from_user, {}).get("role"))

        if not rbac_control.check_permission(sender_role, "send_department_message"):
            self._log_audit(from_user, "SEND_DEPT_MSG", department, "FAIL", "Permission denied")
            if sender_conn:
                sender_conn.sendall(b"ERROR|Permission denied for department message.\n")
            return

        normalized_department = (department or "").strip()
        if not normalized_department:
            if sender_conn:
                sender_conn.sendall(b"ERROR|Department is required.\n")
            return

        if not self._can_use_department(from_user, normalized_department):
            self._log_audit(from_user, "SEND_DEPT_MSG", normalized_department, "FAIL", "Cross-department denied")
            if sender_conn:
                sender_conn.sendall(b"ERROR|Cross-department messaging is not allowed.\n")
            return

        targets = [u for u in self._get_department_members(normalized_department, cursor) if u != from_user]
        if not targets:
            if sender_conn:
                sender_conn.sendall(b"ERROR|No available users in this department.\n")
            return

        tagged_message = f"[部门群:{normalized_department}] {message}"
        self._handle_send_message(from_user, targets, tagged_message)
        self._log_audit(from_user, "SEND_DEPT_MSG", normalized_department, "SUCCESS")

    def _resolve_transfer_targets(self, current_user, raw_targets, cursor=None):
        """解析文件发送目标，支持 DEPT:部门 语法。"""
        sender_role = self._normalize_role(self.users.get(current_user, {}).get("role"))
        sender_conn = self.users.get(current_user, {}).get("conn")
        resolved_targets = []

        for target in raw_targets:
            normalized_target = (target or "").strip()
            if not normalized_target:
                continue

            if normalized_target.upper().startswith("DEPT:"):
                department = normalized_target.split(":", 1)[1].strip()
                if not department:
                    continue

                if not rbac_control.check_permission(sender_role, "send_department_file"):
                    self._log_audit(current_user, "SEND_DEPT_FILE", department, "FAIL", "Permission denied")
                    if sender_conn:
                        sender_conn.sendall(b"ERROR|Permission denied for department file.\n")
                    return []

                if not self._can_use_department(current_user, department):
                    self._log_audit(current_user, "SEND_DEPT_FILE", department, "FAIL", "Cross-department denied")
                    if sender_conn:
                        sender_conn.sendall(b"ERROR|Cross-department file transfer is not allowed.\n")
                    return []

                members = [u for u in self._get_department_members(department, cursor) if u != current_user]
                if not members:
                    if sender_conn:
                        sender_conn.sendall(b"ERROR|No available users in this department.\n")
                    return []

                resolved_targets.extend(members)
            else:
                resolved_targets.append(normalized_target)

        unique_targets = []
        seen = set()
        for target in resolved_targets:
            if target == current_user or target in seen:
                continue
            seen.add(target)
            unique_targets.append(target)

        return unique_targets

    def _handle_send_message(self, from_user, targets, message):
        """处理发送消息的逻辑"""
        message_preview = (message or "").replace("\n", "\\n")
        if len(message_preview) > 80:
            message_preview = f"{message_preview[:80]}..."

        for target in targets:
            target = target.strip()
            if not target:
                continue

            if target in self.users and self.users[target]["online"]:
                try:
                    # 使用 MSG_FROM 兼容现有客户端处理逻辑
                    self.users[target]["conn"].sendall(f"MSG_FROM|{from_user}|{message}\n".encode())
                    self._log_audit(
                        from_user,
                        "SEND_MSG",
                        target,
                        "SUCCESS",
                        f"message={message_preview}",
                    )
                except Exception as e:
                    logging.error(f"向 {target} 发送在线消息失败: {e}")
            else:
                # 存入数据库作为离线消息
                with self.db_lock:
                    conn = self.get_db_conn()
                    cur = conn.cursor()
                    cur.execute(
                        "INSERT INTO offline_messages (to_user, from_user, msg_type, content) VALUES (?, ?, ?, ?)",
                        (target, from_user, 'text', message)
                    )
                    conn.commit()
                    conn.close()
                self._log_audit(
                    from_user,
                    "SEND_MSG",
                    target,
                    "OFFLINE",
                    f"message={message_preview}",
                )

    def _handle_file_init(self, current_user, params, cursor=None):
        """处理文件传输初始化"""
        if len(params) < 4:
            return

        if not rbac_control.check_permission(self.users[current_user]['role'], 'send_file'):
            possible_task_id = params[0] if params else "FILE_INIT"
            sender_conn = self.users.get(current_user, {}).get("conn")
            if sender_conn:
                sender_conn.sendall(f"TX_REJECT|{possible_task_id}|Permission denied.\n".encode())
            self._log_audit(current_user, "FILE_INIT", "N/A", "FAIL", "Permission denied")
            return

        # 新协议: FILE_INIT|task_id|filename|file_size|file_hash|targets
        if len(params) >= 5:
            task_id = params[0]
            filename = os.path.basename(params[1])
            try:
                file_size = int(params[2])
            except ValueError:
                file_size = 0
            file_hash = params[3]
            targets_str = params[4]
            encrypted_key_hex = params[5] if len(params) > 5 else ""
        else:
            # 兼容旧协议: FILE_INIT|filename|file_hash|encrypted_key|targets
            task_id = f"legacy_{int(time.time() * 1000)}"
            filename = os.path.basename(params[0])
            file_hash = params[1]
            encrypted_key_hex = params[2]
            targets_str = params[3]
            file_size = 0

        targets = targets_str.split(',') if targets_str else []
        targets = self._resolve_transfer_targets(current_user, targets, cursor)
        if not targets:
            sender_conn = self.users.get(current_user, {}).get("conn")
            if sender_conn:
                sender_conn.sendall(f"TX_REJECT|{task_id}|No valid targets.\n".encode())
            self._log_audit(current_user, "FILE_INIT", filename, "FAIL", "No valid targets")
            return
        
        filepath = os.path.join(self.tmp_dir, f"{task_id}_{filename}")
        with open(filepath, "wb"):
            pass

        self.transfer_tasks[task_id] = {
            "from": current_user,
            "filename": filename,
            "filepath": filepath,
            "hash": file_hash,
            "encrypted_key": encrypted_key_hex,
            "targets": [target for target in targets if target],
            "size": file_size,
            "received_size": 0,
        }

        sender_conn = self.users.get(current_user, {}).get("conn")
        if sender_conn:
            sender_conn.sendall(f"TX_START|{task_id}\n".encode())
        
        # 更新离线索引（添加标签支持）
        offline_index = {}
        
        if os.path.exists(self.offline_index_path):
            with open(self.offline_index_path, 'r', encoding='utf-8') as f:
                offline_index = json.load(f)
        
        # 提取文件扩展名作为默认标签
        file_ext = os.path.splitext(filename)[1].lower().lstrip('.')
        default_tags = [file_ext] if file_ext else ["file"]
        
        offline_index[file_hash] = {
            "filename": filename,
            "filepath": filepath,
            "uploader": current_user,
            "upload_time": datetime.now().isoformat(),
            "targets": targets,
            "encrypted_key": encrypted_key_hex,
            "tags": default_tags,  # 添加标签字段
            "size": file_size
        }
        
        with open(self.offline_index_path, 'w', encoding='utf-8') as f:
            json.dump(offline_index, f, ensure_ascii=False, indent=2)

    def _handle_file_chunk(self, current_user, params):
        try:
            if len(params) < 3:
                return

            task_id = params[0]
            # chunk_index 保留用于未来乱序组包，此处按顺序追加写入
            _chunk_index = int(params[1])
            chunk_data = bytes.fromhex(params[2])

            task = self.transfer_tasks.get(task_id)

            if not task or task["from"] != current_user:
                return
            
            with open(task["filepath"], "ab") as f:
                f.write(chunk_data)
            
            task["received_size"] += len(chunk_data)
            
            progress = (task['received_size'] / task['size'] * 100) if task['size'] > 0 else 0
            sys.stdout.write(f"\rTask {task_id[:8]}: Receiving '{task['filename']}' - {progress:.2f}%")
            sys.stdout.flush()

        except (ValueError, IndexError, KeyError) as e:
            logging.error(f"处理文件块时出错: {e}")

    def _handle_tx_complete(self, current_user, params):
        if not params:
            return

        task_id = params[0]
        task = self.transfer_tasks.get(task_id)
        if not task or task["from"] != current_user:
            return

        logging.info(f"\nTask {task_id[:8]} completed by client. Verifying...")
        
        try:
            if task['size'] > 0 and task['received_size'] != task['size']:
                logging.warning(
                    f"Task {task_id[:8]} size mismatch: expected {task['size']}, received {task['received_size']}"
                )

            received_hash = self._calculate_sm3(task["filepath"])
            if received_hash == task["hash"]:
                logging.info(f"File '{task['filename']}' hash verified.")
                self._log_audit(current_user, "SEND_FILE", task['filename'], "SUCCESS")
                self._distribute_file(task)
            else:
                logging.error(f"File '{task['filename']}' hash mismatch! Expected {task['hash']}, got {received_hash}")
                self._log_audit(current_user, "SEND_FILE", task['filename'], "FAIL", "Hash mismatch")
            
        except Exception as e:
            logging.error(f"Error assembling file for task {task_id}: {e}")
            self._log_audit(current_user, "SEND_FILE", task['filename'], "FAIL", f"Server error: {e}")
        finally:
            if os.path.exists(task["filepath"]):
                os.remove(task["filepath"])
            self.transfer_tasks.pop(task_id, None)

    def _handle_tx_cancel(self, current_user, params):
        task_id = params[0]
        if task_id in self.transfer_tasks and self.transfer_tasks[task_id]["from"] == current_user:
            task = self.transfer_tasks.pop(task_id)
            if os.path.exists(task["filepath"]):
                os.remove(task["filepath"])
            self._log_audit(current_user, "SEND_FILE", task.get('filename', 'N/A'), "CANCELLED")
            logging.info(f"\nTask {task_id[:8]} cancelled by user.")

    def _distribute_file(self, task):
        """将验证通过的文件分发给目标用户"""
        from_user = task['from']
        filename = task['filename']
        
        # 移动文件到永久存储位置
        perm_filepath = os.path.join(self.files_dir, f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{filename}")
        os.rename(task['filepath'], perm_filepath)

        for target in task['targets']:
            with self.db_lock:
                conn = self.get_db_conn()
                cur = conn.cursor()
                cur.execute(
                    """
                    INSERT INTO offline_files (to_user, from_user, filename, filepath, file_hash, signature, encrypted_key_hex)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (target, from_user, filename, perm_filepath, task['hash'], "SIGNATURE_PLACEHOLDER", task['encrypted_key'])
                )
                conn.commit()
                conn.close()
            self._log_audit(from_user, "DISTRIBUTE_FILE", f"{filename} to {target}", "SUCCESS")

            # 目标在线时即时提示
            if target in self.users and self.users[target].get("online"):
                try:
                    notify_msg = f"SCHEDULED_FILE|{from_user}|{filename}|{task['hash']}\n".encode()
                    self.users[target]["conn"].sendall(notify_msg)
                except Exception as e:
                    logging.warning(f"向在线用户 {target} 发送文件通知失败: {e}")

    def _handle_download_request(self, conn, current_user, file_id, cursor=None, conn_db=None):
        """处理离线文件下载请求。"""
        local_opened = False
        try:
            if cursor is None:
                conn_db = self.get_db_conn()
                cursor = conn_db.cursor()
                local_opened = True

            cursor.execute(
                """
                SELECT id, from_user, filename, filepath, file_hash, signature, encrypted_key_hex
                FROM offline_files
                WHERE id = ? AND to_user = ?
                """,
                (file_id, current_user)
            )
            row = cursor.fetchone()
            if not row:
                conn.sendall(b"ERROR|File not found.\n")
                return

            file_path = row["filepath"]
            if not os.path.exists(file_path):
                conn.sendall(b"ERROR|File content missing on server.\n")
                return

            file_size = os.path.getsize(file_path)
            metadata = {
                "id": row["id"],
                "filename": row["filename"],
                "filesize": file_size,
                "file_hash": row["file_hash"],
                "signature": row["signature"],
                "from_user": row["from_user"],
                "encrypted_key_hex": row["encrypted_key_hex"],
            }

            conn.sendall(f"FILE_DOWNLOAD_META|{json.dumps(metadata)}\n".encode())
            with open(file_path, "rb") as f:
                while True:
                    chunk = f.read(4096)
                    if not chunk:
                        break
                    conn.sendall(chunk)

            cursor.execute(
                "UPDATE offline_files SET delivered_at = CURRENT_TIMESTAMP WHERE id = ?",
                (file_id,)
            )
            if conn_db:
                conn_db.commit()
            self._log_audit(current_user, "DOWNLOAD_FILE", row["filename"], "SUCCESS")
        except Exception as e:
            logging.error(f"处理下载请求失败 (file_id={file_id}, user={current_user}): {e}", exc_info=True)
            try:
                conn.sendall(b"ERROR|Download failed.\n")
            except Exception:
                pass
        finally:
            # 仅在该方法内部创建连接时负责关闭。
            if local_opened and conn_db and cursor:
                cursor.close()
                conn_db.close()

    def _handle_broadcast_message(self, sender, content):
        """向所有在线用户发送广播消息"""
        broadcast_msg = f"BROADCAST|{sender}|{content}\n".encode()
        failed_users = []
        
        # 遍历所有在线用户并发送消息
        for username, user_info in list(self.users.items()):
            if user_info.get("online", False) and user_info.get("conn"):
                try:
                    user_info["conn"].sendall(broadcast_msg)
                except (ConnectionResetError, BrokenPipeError, OSError) as e:
                    logging.warning(f"向用户 {username} 发送广播失败: {e}")
                    failed_users.append(username)
        
        # 清理发送失败的连接
        for username in failed_users:
            if username in self.users:
                del self.users[username]
                logging.info(f"已移除离线用户: {username}")

    def _save_scheduled_tasks(self):
        """保存定时任务到文件"""
        try:
            with open(self.scheduled_tasks_path, 'w', encoding='utf-8') as f:
                json.dump(self.scheduled_tasks, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logging.error(f"保存定时任务失败: {e}")

    def _load_scheduled_tasks(self):
        """从文件加载定时任务"""
        try:
            if os.path.exists(self.scheduled_tasks_path):
                with open(self.scheduled_tasks_path, 'r', encoding='utf-8') as f:
                    self.scheduled_tasks = json.load(f)
            else:
                self.scheduled_tasks = []
        except Exception as e:
            logging.error(f"加载定时任务失败: {e}")
            self.scheduled_tasks = []

    def _check_scheduled_tasks(self):
        """检查并执行到期的定时任务"""
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        executed_tasks = []
        
        for task in self.scheduled_tasks:
            if task["status"] == "pending" and task["execute_time"] <= current_time:
                # 执行任务
                self._execute_scheduled_task(task)
                task["status"] = "executed"
                executed_tasks.append(task["task_id"])
        
        if executed_tasks:
            self._save_scheduled_tasks()

    def _execute_scheduled_task(self, task):
        """执行单个定时任务"""
        creator = task["creator"]
        targets = task["targets"]
        file_hash = task["file_hash"]
        
        # 查找文件信息
        if os.path.exists(self.offline_index_path):
            with open(self.offline_index_path, 'r', encoding='utf-8') as f:
                offline_index = json.load(f)
            
            if file_hash in offline_index:
                file_info = offline_index[file_hash]
                filename = file_info["filename"]
                filepath = file_info["filepath"]
                encrypted_key = file_info.get("encrypted_key", "")
                
                # 为每个目标用户创建离线文件记录
                for target in targets:
                    with self.db_lock:
                        conn = self.get_db_conn()
                        cur = conn.cursor()
                        cur.execute(
                            """
                            INSERT INTO offline_files (to_user, from_user, filename, filepath, file_hash, signature, encrypted_key_hex)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (target, creator, filename, filepath, file_hash, "SIGNATURE_PLACEHOLDER", encrypted_key)
                        )
                        conn.commit()
                        conn.close()
                    self._log_audit(creator, "SCHEDULED_FILE_DISTRIBUTE", f"{filename} to {target}", "SUCCESS")
                    
                    # 如果目标用户在线，立即发送通知
                    if target in self.users and self.users[target].get("online", False):
                        try:
                            notify_msg = f"SCHEDULED_FILE|{creator}|{filename}|{file_hash}\n".encode()
                            self.users[target]["conn"].sendall(notify_msg)
                        except Exception as e:
                            logging.warning(f"向在线用户 {target} 发送定时文件通知失败: {e}")

    def _calculate_sm3(self, filepath):
        """计算文件的 SM3 哈希值"""
        return calculate_sm3(filepath)