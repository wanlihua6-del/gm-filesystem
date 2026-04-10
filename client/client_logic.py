# client/client_logic.py
import socket
import threading
import os
import sys
import json
import logging
import time
import configparser

# Add project root to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crypto.sm4_crypto import *
from crypto.sm3_hash import *
from crypto.sm2_crypto import *
from client.transfer_manager import TransferManager

def setup_logger(name, log_file, level=logging.INFO):
    """
    设置日志记录器。
    
    Args:
        name (str): 日志记录器名称。
        log_file (str): 日志文件路径。
        level (int): 日志级别，默认为 INFO。
    
    Returns:
        logging.Logger: 配置好的日志记录器。
    """
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

    log_path = os.path.abspath(log_file)
    log_dir = os.path.dirname(log_path)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir, exist_ok=True)

    handler = logging.FileHandler(log_path, encoding='utf-8')
    handler.setFormatter(formatter)

    logger = logging.getLogger(name)
    logger.setLevel(level)
    if not logger.handlers:
        logger.addHandler(handler)
    
    return logger

class ClientLogic:
    def __init__(self, log_callback=print, ui_update_callback=None):
        self.project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.client = None
        self.user_info = {}
        self.private_key, self.public_key = None, None
        self.sm4_key = generate_sm4_key()
        self.user_public_keys = {}
        self.download_save_paths = {}
        self.download_save_paths_lock = threading.Lock()
        self.transfer_manager = None
        
        log_file_path = os.path.join(self.project_root, 'client_logic.log')
        self.logger = setup_logger('CLIENT_LOGIC', log_file_path)
        self.log_callback = log_callback
        self.ui_update_callback = ui_update_callback

        # 读取配置
        config = configparser.ConfigParser()
        config_path = os.path.join(self.project_root, 'config.ini')
        with open(config_path, 'r', encoding='utf-8') as f:
            config.read_file(f)
        self.host = config.get('server', 'host', fallback='127.0.0.1')
        self.port = config.getint('server', 'port', fallback=12345)

    def _connect(self):
        try:
            self.client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client.settimeout(8)
            self.client.connect((self.host, self.port))
            self.client.settimeout(None)
            self.transfer_manager = TransferManager(self.client, self.logger)
            self.log_callback("已连接到服务器")
            return True
        except Exception as e:
            self.log_callback(f"连接服务器失败: {e}")
            return False

    def _load_or_create_keys(self, username):
        keys_file = os.path.join(self.project_root, f"keys_{username}.json")
        if os.path.exists(keys_file):
            with open(keys_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.private_key = data["private_key"]
            self.public_key = data["public_key"]
        else:
            self.private_key, self.public_key = generate_sm2_keypair()
            with open(keys_file, "w", encoding="utf-8") as f:
                json.dump({"private_key": self.private_key, "public_key": self.public_key}, f)

    def _validate_account_fields(self, username, password, enforce_username_policy=True):
        normalized_username = (username or "").strip()
        raw_password = password or ""

        if not normalized_username:
            return False, "用户名不能为空"
        if enforce_username_policy:
            if len(normalized_username) < 3 or len(normalized_username) > 32:
                return False, "用户名长度需在 3-32 之间"
            if not all(ch.isalnum() or ch == "_" for ch in normalized_username):
                return False, "用户名仅支持字母、数字和下划线"
        if len(raw_password) < 8:
            return False, "密码长度至少 8 位"
        if not any(ch.isalpha() for ch in raw_password):
            return False, "密码需包含至少 1 个字母"
        if not any(ch.isdigit() for ch in raw_password):
            return False, "密码需包含至少 1 个数字"

        return True, ""

    def register(self, username, password, role, department):
        valid, reason = self._validate_account_fields(
            username,
            password,
            enforce_username_policy=False,
        )
        if not valid:
            if self.ui_update_callback:
                self.ui_update_callback("register_fail", reason)
            return False, reason

        if not self._connect():
            error_msg = "无法连接到服务器"
            if self.ui_update_callback:
                self.ui_update_callback("register_fail", error_msg)
            return False, error_msg

        self._load_or_create_keys(username)
        
        auth_msg = f"REGISTER|{username}|{password}|{role}|{department}"
        self.client.send(auth_msg.encode())

        try:
            self.client.settimeout(10)
            response = self.client.recv(1024).decode()
        except socket.timeout:
            error = "注册请求超时，请稍后重试"
            if self.ui_update_callback:
                self.ui_update_callback("register_fail", error)
            try:
                self.client.close()
            except Exception:
                pass
            self.client = None
            return False, error
        finally:
            try:
                if self.client:
                    self.client.settimeout(None)
            except Exception:
                pass

        if response.startswith("SUCCESS"):
            ok_msg = f"用户 {username} 注册成功!"
            if self.ui_update_callback:
                self.ui_update_callback("register_success", ok_msg)
            try:
                self.client.close()
            except Exception:
                pass
            self.client = None
            return True, ok_msg
        else:
            error = response.split("|")[1] if "|" in response else response
            if self.ui_update_callback:
                self.ui_update_callback("register_fail", error)
            try:
                self.client.close()
            except Exception:
                pass
            self.client = None
            return False, error

    def fetch_departments_for_register(self):
        """注册前获取部门列表（无需登录）。"""
        if not self._connect():
            return False, []

        try:
            self.client.send(b"GET_DEPARTMENTS||")
            self.client.settimeout(8)
            response = self.client.recv(4096).decode(errors="replace")
            if not response.startswith("DEPARTMENTS|"):
                return False, []

            departments_json = response.split("|", 1)[1]
            departments = json.loads(departments_json)
            if not isinstance(departments, list):
                return False, []
            return True, [str(item).strip() for item in departments if str(item).strip()]
        except Exception as e:
            self.log_callback(f"获取部门列表失败: {e}")
            return False, []
        finally:
            try:
                if self.client:
                    self.client.settimeout(None)
            except Exception:
                pass
            try:
                self.client.close()
            except Exception:
                pass
            self.client = None

    def login(self, username, password):
        try:
            if not self._connect():
                if self.ui_update_callback: self.ui_update_callback("login_fail", "无法连接到服务器")
                return

            self._load_or_create_keys(username)
            
            login_msg = f"LOGIN|{username}|{password}"
            self.client.send(login_msg.encode())

            self.client.settimeout(10)
            response = self.client.recv(1024).decode()
            if response.startswith("LOGIN_SUCCESS"):
                self.user_info['username'] = username
                
                # Parse user info from LOGIN_SUCCESS response
                try:
                    json_part = response.split("|", 1)[1]
                    user_info = json.loads(json_part)
                    self.user_info.update(user_info)
                except Exception as e:
                    self.log_callback(f"警告: 无法解析用户信息: {e}")
                
                self.log_callback(f"登录成功，欢迎 {username}")
                if self.ui_update_callback: self.ui_update_callback("login_success")
                
                # Start listening for messages
                self.client.settimeout(None)
                threading.Thread(target=self._receive_message_loop, daemon=True).start()

                # 登录成功后再进行密钥交换，避免与首次认证包粘连
                key_exchange_msg = f"KEY_EXCHANGE|{username}|{self.public_key}\n"
                self.client.send(key_exchange_msg.encode())

                self.client.send(b"READY\n") # Tell server we are ready for offline content
                self.get_user_list()
            else:
                error = response.split("|")[1] if "|" in response else response
                if self.ui_update_callback: self.ui_update_callback("login_fail", error)
                self.client.close()
        except socket.timeout:
            error_msg = "登录请求超时，请稍后重试"
            self.log_callback(error_msg)
            if self.ui_update_callback:
                self.ui_update_callback("login_fail", error_msg)
            try:
                self.client.close()
            except Exception:
                pass
            self.client = None
        except Exception as e:
            error_msg = f"登录错误: {str(e)}"
            self.log_callback(error_msg)
            if self.ui_update_callback: self.ui_update_callback("login_fail", error_msg)
            try:
                self.client.close()
            except:
                pass
            self.client = None

    def _receive_message_loop(self):
        buffer = b""
        while True:
            try:
                if not self.client:
                    break

                # 使用一个循环来确保我们能处理粘包问题
                data = self.client.recv(4096)
                if not data:
                    self.log_callback("[!] 与服务器连接断开")
                    break
                
                buffer += data

                # 持续处理缓冲区中的消息，直到没有完整的消息为止
                while b'\n' in buffer:
                    message_bytes, buffer = buffer.split(b'\n', 1)
                    message = message_bytes.decode(errors='replace')

                    if message.startswith("NEW_MSG|"):
                        payload = json.loads(message.split("|", 1)[1])
                        sender = payload.get("sender")
                        msg = payload.get("message", "")
                        if self.ui_update_callback:
                            self.ui_update_callback("new_message", {"sender": sender, "message": msg})

                    elif message.startswith("MSG_FROM"):
                        _, sender, msg = message.split("|", 2)
                        if self.ui_update_callback: self.ui_update_callback("new_message", {"sender": sender, "message": msg})
                    
                    elif message.startswith("ENC_MSG_FROM"):
                        _, sender, enc_msg_hex = message.split("|", 2)
                        try:
                            decrypted_msg_bytes = decrypt_data(bytes.fromhex(enc_msg_hex), self.sm4_key)
                            decrypted_msg = decrypted_msg_bytes.decode(errors='replace')
                            if self.ui_update_callback:
                                self.ui_update_callback("new_message", {"sender": sender, "message": f"(加密) {decrypted_msg}"})
                        except Exception as e:
                            self.log_callback(f"加密消息解密失败: {e}")
                    
                    elif message.startswith("TX_"):
                        if self.transfer_manager:
                            self.transfer_manager.handle_server_command(message)
                            if self.ui_update_callback: self.ui_update_callback("task_update")
                    
                    elif message.startswith("USER_LIST|"):
                        users = json.loads(message.split("|", 1)[1])
                        # 同步用户公钥缓存，供签名校验和后续加密使用
                        for user in users:
                            username = user.get("username")
                            public_key = user.get("public_key")
                            if username and public_key:
                                self.user_public_keys[username] = public_key
                        if self.ui_update_callback: self.ui_update_callback("user_list", users)

                    elif message.startswith("OFFLINE_FILES|"):
                        files_json = message.split("|", 1)[1]
                        files = json.loads(files_json)
                        if self.ui_update_callback: self.ui_update_callback("offline_files_list", files)

                    elif message.startswith("ALL_USERS_LIST_ADMIN|"):
                        users_json = message.split("|", 1)[1]
                        users = json.loads(users_json)
                        if self.ui_update_callback: self.ui_update_callback("admin_user_list", users)

                    elif message.startswith("AUDIT_LOGS_DATA|"):
                        logs_json = message.split("|", 1)[1]
                        logs = json.loads(logs_json)
                        if self.ui_update_callback: self.ui_update_callback("admin_audit_logs", logs)

                    elif message.startswith("BROADCAST|"):
                        _, sender, content = message.split("|", 2)
                        if self.ui_update_callback: 
                            self.ui_update_callback("broadcast_message", {"sender": sender, "content": content})

                    elif message.startswith("SCHEDULED_FILE|"):
                        _, sender, filename, file_hash = message.split("|", 3)
                        if self.ui_update_callback:
                            self.ui_update_callback("scheduled_file", {
                                "sender": sender,
                                "filename": filename,
                                "file_hash": file_hash
                            })

                    elif message.startswith("SCHEDULE_SUCCESS|"):
                        task_id = message.split("|", 1)[1]
                        if self.ui_update_callback:
                            self.ui_update_callback("schedule_success", task_id)

                    elif message.startswith("SCHEDULED_TASKS|"):
                        tasks_json = message.split("|", 1)[1]
                        tasks = json.loads(tasks_json)
                        if self.ui_update_callback:
                            self.ui_update_callback("scheduled_tasks_list", tasks)

                    elif message.startswith("SEARCH_RESULTS|"):
                        results_json = message.split("|", 1)[1]
                        results = json.loads(results_json)
                        if self.ui_update_callback:
                            self.ui_update_callback("search_results", results)

                    elif message.startswith("CREATE_USER_SUCCESS|"):
                        result_msg = message.split("|", 1)[1]
                        if self.ui_update_callback:
                            self.ui_update_callback("create_user_success", result_msg)

                    elif message.startswith("CREATE_USER_FAIL|"):
                        error_msg = message.split("|", 1)[1]
                        if self.ui_update_callback:
                            self.ui_update_callback("create_user_fail", error_msg)

                    elif message.startswith("DEPARTMENTS_LIST|"):
                        departments_json = message.split("|", 1)[1]
                        departments = json.loads(departments_json)
                        if self.ui_update_callback:
                            self.ui_update_callback("departments_list", departments)

                    elif message.startswith("CREATE_DEPARTMENT_SUCCESS|"):
                        result_msg = message.split("|", 1)[1]
                        if self.ui_update_callback:
                            self.ui_update_callback("create_department_success", result_msg)

                    elif message.startswith("CREATE_DEPARTMENT_FAIL|"):
                        error_msg = message.split("|", 1)[1]
                        if self.ui_update_callback:
                            self.ui_update_callback("create_department_fail", error_msg)

                    elif message.startswith("FILE_DOWNLOAD_META|"):
                        # 这是文件下载的开始，将剩余的 buffer 交给下载处理器
                        # 注意：这里假设元数据头之后紧接着就是文件内容
                        remaining_buffer = self._handle_file_download(message_bytes + b'\n' + buffer)
                        buffer = remaining_buffer if isinstance(remaining_buffer, bytes) else b""
                        continue

                    else:
                        self.log_callback(f"[*] 服务器通知: {message}")
            
            except (ConnectionResetError, ConnectionAbortedError, OSError) as e:
                # 主动断开连接时可能触发 10053/10054，不作为异常噪音输出。
                winerror = getattr(e, "winerror", None)
                if winerror in (10053, 10054) or self.client is None:
                    self.log_callback("与服务器连接已关闭")
                else:
                    self.log_callback(f"[!] 消息接收错误: {e}")
                break
            except Exception as e:
                self.log_callback(f"[!] 消息接收错误: {e}")
                break

    def get_user_list(self):
        if self.client:
            self.client.send(b"GET_USERS\n")

    def get_offline_files_list(self):
        """主动请求离线文件列表。"""
        if self.client:
            self.client.send(b"GET_OFFLINE_FILES\n")

    def get_departments(self):
        """已登录会话拉取部门列表。"""
        if self.client:
            self.client.send(b"GET_DEPARTMENTS\n")

    def send_message(self, targets, message_content):
        if not self.client:
            self.log_callback("未连接服务器，无法发送消息")
            return

        if isinstance(targets, str):
            targets = [targets]

        normalized_targets = [t.strip() for t in targets if t and t.strip()]
        if not normalized_targets:
            self.log_callback("未提供有效接收方")
            return

        # 当前服务端协议使用 SEND_MSG；换行用于与其他命令边界对齐。
        safe_message = message_content.replace("\n", "\\n")
        msg = f"SEND_MSG|{','.join(normalized_targets)}|{safe_message}\n"
        self.client.send(msg.encode())

    def send_department_message(self, department, message_content):
        """发送部门群消息。"""
        if not self.client:
            self.log_callback("未连接服务器，无法发送部门群消息")
            return

        normalized_department = (department or "").strip()
        if not normalized_department:
            self.log_callback("部门名称不能为空")
            return

        safe_message = message_content.replace("\n", "\\n")
        msg = f"SEND_DEPT_MSG|{normalized_department}|{safe_message}\n"
        self.client.send(msg.encode())

    def start_file_transfer(self, targets, filepath):
        if not self.transfer_manager:
            self.log_callback("错误: TransferManager 未初始化。")
            return
        
        file_hash = calculate_sm3(filepath)
        self.transfer_manager.start_new_transfer(filepath, targets, file_hash)
        if self.ui_update_callback: self.ui_update_callback("task_update")

    def _handle_file_download(self, buffer):
        """处理文件下载逻辑，从缓冲区解析元数据并接收文件。

        返回:
            bytes: 多读取到的后续协议字节（如果有），交回主接收循环继续解析。
        """
        overflow_buffer = b""
        previous_timeout = None
        filepath = None
        download_completed = False
        try:
            header, content = buffer.split(b'\n', 1)
            meta_json = header.decode().split("|", 1)[1]
            meta = json.loads(meta_json)
            
            filename = os.path.basename(meta['filename'])
            filesize = int(meta['filesize'])
            file_hash = meta['file_hash']
            signature = meta['signature']
            from_user = meta['from_user']
            encrypted_key_hex = meta.get('encrypted_key_hex')
            file_id = meta.get('id')

            self.log_callback(f"开始接收文件 '{filename}' (大小: {filesize} bytes) 来自 {from_user}")

            # 确保接收目录存在
            received_dir = os.path.join(self.project_root, "client", "received", self.user_info['username'])
            os.makedirs(received_dir, exist_ok=True)

            custom_save_path = None
            try:
                if file_id is not None:
                    file_id = int(file_id)
                    with self.download_save_paths_lock:
                        custom_save_path = self.download_save_paths.pop(file_id, None)
            except (TypeError, ValueError):
                custom_save_path = None

            if custom_save_path:
                filepath = os.path.abspath(custom_save_path)
                target_dir = os.path.dirname(filepath)
                if target_dir:
                    os.makedirs(target_dir, exist_ok=True)
                self.log_callback(f"文件 '{filename}' 将保存到用户选择路径: {filepath}")
            else:
                filepath = os.path.join(received_dir, filename)

            received_size = 0
            previous_timeout = self.client.gettimeout()
            # 下载过程设置读超时，避免网络异常时永久阻塞。
            self.client.settimeout(30)

            with open(filepath, "wb") as f:
                if content:
                    remain_need = max(filesize - received_size, 0)
                    if len(content) <= remain_need:
                        f.write(content)
                        received_size += len(content)
                    else:
                        f.write(content[:remain_need])
                        received_size += remain_need
                        overflow_buffer += content[remain_need:]
                
                while received_size < filesize:
                    chunk = self.client.recv(4096)
                    if not chunk:
                        break
                    remain_need = filesize - received_size
                    if len(chunk) <= remain_need:
                        f.write(chunk)
                        received_size += len(chunk)
                    else:
                        f.write(chunk[:remain_need])
                        received_size += remain_need
                        overflow_buffer += chunk[remain_need:]
                        break

            if received_size != filesize:
                self.log_callback(
                    f"文件 '{filename}' 接收不完整，期望 {filesize} 字节，实际 {received_size} 字节"
                )
                if os.path.exists(filepath):
                    os.remove(filepath)
                return overflow_buffer

            download_completed = True

            self.log_callback(f"文件 '{filename}' 接收完成，正在校验...")

            # 校验文件
            received_hash = calculate_sm3(filepath)
            if received_hash != file_hash:
                self.log_callback(f"文件 '{filename}' 哈希校验失败")
                os.remove(filepath)
                return

            if signature and signature != "SIGNATURE_PLACEHOLDER":
                sender_pubkey = self.user_public_keys.get(from_user)
                if not sender_pubkey:
                    self.log_callback(f"未找到发送者 {from_user} 的公钥，无法验证签名")
                    return

                if not verify_signature(sender_pubkey, signature, file_hash):
                    self.log_callback(f"文件 '{filename}' 签名校验失败")
                    os.remove(filepath)
                    return
            else:
                self.log_callback(f"文件 '{filename}' 未携带有效签名，已跳过签名校验")

            self.log_callback(f"文件 '{filename}' 校验成功")
            final_saved_path = filepath

            # 如果文件被加密，则解密
            if encrypted_key_hex:
                try:
                    sm4_key = sm2_decrypt(self.private_key, encrypted_key_hex)
                    if custom_save_path:
                        decrypted_filepath = filepath
                    else:
                        decrypted_filepath = os.path.join(received_dir, f"decrypted_{filename}")
                    decrypt_file(filepath, decrypted_filepath, sm4_key)
                    self.log_callback(f"文件 '{filename}' 已解密到: {decrypted_filepath}")
                    if decrypted_filepath != filepath:
                        os.remove(filepath) # 删除加密的原始文件
                    final_saved_path = decrypted_filepath
                except Exception as e:
                    self.log_callback(f"文件解密失败: {e}")

            if self.ui_update_callback:
                self.ui_update_callback("file_received", {
                    "sender": from_user,
                    "filename": filename,
                    "saved_path": final_saved_path
                })

            return overflow_buffer

        except socket.timeout:
            self.log_callback("接收文件超时，请重试下载")
            try:
                if filepath and os.path.exists(filepath) and not download_completed:
                    os.remove(filepath)
            except Exception:
                pass
            return overflow_buffer

        except Exception as e:
            self.log_callback(f"处理文件下载时出错: {e}")
            try:
                if filepath and os.path.exists(filepath) and not download_completed:
                    os.remove(filepath)
            except Exception:
                pass
            return overflow_buffer

        finally:
            try:
                if self.client:
                    self.client.settimeout(previous_timeout)
            except Exception:
                pass

    def download_file(self, file_id, save_path=None):
        """向服务器请求下载文件"""
        if self.client:
            try:
                normalized_file_id = int(file_id)
            except (TypeError, ValueError):
                self.log_callback(f"无效的文件 ID: {file_id}")
                return

            if save_path:
                with self.download_save_paths_lock:
                    self.download_save_paths[normalized_file_id] = os.path.abspath(save_path)

            self.log_callback(f"请求下载文件 ID: {normalized_file_id}")
            msg = f"DOWNLOAD_FILE|{normalized_file_id}\n"
            self.client.send(msg.encode())

    def search_files(self, keyword):
        """搜索文件"""
        if self.client:
            self.client.send(f"SEARCH_FILES|{keyword}\n".encode())

    def get_all_users_for_admin(self):
        if self.client:
            self.client.send(b"GET_ALL_USERS_ADMIN\n")

    def get_audit_logs(self):
        if self.client:
            self.client.send(b"GET_AUDIT_LOGS\n")

    def schedule_task(self, targets, file_hash, execute_time):
        """创建定时任务。"""
        if not self.client:
            self.log_callback("未连接服务器，无法创建定时任务")
            return False

        normalized_targets = []
        if isinstance(targets, str):
            normalized_targets = [item.strip() for item in targets.split(",") if item.strip()]
        elif isinstance(targets, list):
            normalized_targets = [str(item).strip() for item in targets if str(item).strip()]

        normalized_hash = (file_hash or "").strip()
        normalized_time = (execute_time or "").strip()
        if not normalized_targets or not normalized_hash or not normalized_time:
            self.log_callback("定时任务参数不完整")
            return False

        msg = (
            f"SCHEDULE_TASK|{','.join(normalized_targets)}|"
            f"{normalized_hash}|{normalized_time}\n"
        )
        self.client.send(msg.encode())
        return True

    def get_scheduled_tasks(self):
        """获取定时任务列表。"""
        if self.client:
            self.client.send(b"GET_SCHEDULED_TASKS\n")

    def create_user(self, username, password, role, department):
        """通过已登录会话创建用户（由服务端做权限校验）。"""
        if not self.client:
            self.log_callback("未连接服务器，无法创建用户")
            if self.ui_update_callback:
                self.ui_update_callback("create_user_fail", "当前未连接服务器")
            return False

        normalized_username = (username or "").strip()
        normalized_password = (password or "").strip()
        normalized_role = (role or "Employee").strip() or "Employee"
        normalized_department = (department or "Default").strip() or "Default"

        if not normalized_username or not normalized_password:
            if self.ui_update_callback:
                self.ui_update_callback("create_user_fail", "用户名和密码不能为空")
            return False

        valid, reason = self._validate_account_fields(normalized_username, normalized_password)
        if not valid:
            if self.ui_update_callback:
                self.ui_update_callback("create_user_fail", reason)
            return False

        msg = (
            f"CREATE_USER|{normalized_username}|{normalized_password}|"
            f"{normalized_role}|{normalized_department}\n"
        )
        self.client.send(msg.encode())
        return True

    def create_department(self, department_name):
        """管理员创建部门。"""
        if not self.client:
            self.log_callback("未连接服务器，无法创建部门")
            if self.ui_update_callback:
                self.ui_update_callback("create_department_fail", "当前未连接服务器")
            return False

        normalized_department = (department_name or "").strip()
        if not normalized_department:
            if self.ui_update_callback:
                self.ui_update_callback("create_department_fail", "部门名称不能为空")
            return False

        self.client.send(f"CREATE_DEPARTMENT|{normalized_department}\n".encode())
        return True

    def send_file(self, receiver, filepath):
        """兼容 UI 的单目标文件发送接口。"""
        self.start_file_transfer([receiver], filepath)

    def send_file_to_department(self, department, filepath):
        """发送文件到部门群。"""
        normalized_department = (department or "").strip()
        if not normalized_department:
            self.log_callback("部门名称不能为空，无法发送部门群文件")
            return
        self.start_file_transfer([f"DEPT:{normalized_department}"], filepath)

    def send_broadcast(self, content):
        """发送系统公告。"""
        if self.client:
            self.client.send(f"BROADCAST_MSG|{content}\n".encode())

    def disconnect(self):
        """断开客户端连接。"""
        if self.client:
            try:
                self.client.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                self.client.close()
            except Exception:
                pass
            self.client = None
        with self.download_save_paths_lock:
            self.download_save_paths.clear()
