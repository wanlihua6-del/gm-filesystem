# client/client_logic.py
import socket
import threading
import os
import sys
import json
import logging
from queue import Queue
import time
import configparser

# Add project root to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crypto.sm4_crypto import *
from crypto.sm3_hash import *
from crypto.sm2_crypto import *
from client.transfer_manager import TransferManager

def setup_logger(name, log_file, level=logging.INFO):
# ... (rest of the function is unchanged)
# ...

class ClientLogic:
    def __init__(self, log_callback=print, ui_update_callback=None):
        self.client = None
        self.user_info = {}
        self.private_key, self.public_key = None, None
        self.sm4_key = generate_sm4_key()
        self.user_public_keys = {}
        self.transfer_manager = None
        
        self.logger = setup_logger('CLIENT_LOGIC', 'client_logic.log')
        self.log_callback = log_callback
        self.ui_update_callback = ui_update_callback

        # 读取配置
        config = configparser.ConfigParser()
        config.read('config.ini')
        self.host = config.get('server', 'host', fallback='127.0.0.1')
        self.port = config.getint('server', 'port', fallback=12345)

    def _connect(self):
        try:
            self.client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client.connect((self.host, self.port))
            self.log_callback("✓ 已连接到服务器")
            return True
        except Exception as e:
            self.log_callback(f"✗ 连接服务器失败: {e}")
            return False

    def _load_or_create_keys(self, username):
        keys_file = f"keys_{username}.json"
        if os.path.exists(keys_file):
            with open(keys_file, "r") as f:
                data = json.load(f)
            self.private_key = data["private_key"]
            self.public_key = data["public_key"]
        else:
            self.private_key, self.public_key = generate_sm2_keypair()
            with open(keys_file, "w") as f:
                json.dump({"private_key": self.private_key, "public_key": self.public_key}, f)

    def register(self, username, password, role, department):
        if not self._connect():
            if self.ui_update_callback: self.ui_update_callback("register_fail", "无法连接到服务器")
            return

        self._load_or_create_keys(username)
        
        auth_msg = f"REGISTER|{username}|{password}|{role}|{department}"
        self.client.send(auth_msg.encode())
        
        response = self.client.recv(1024).decode()
        if response.startswith("SUCCESS"):
            if self.ui_update_callback: self.ui_update_callback("register_success", f"用户 {username} 注册成功!")
        else:
            error = response.split("|")[1] if "|" in response else response
            if self.ui_update_callback: self.ui_update_callback("register_fail", error)
        self.client.close()

    def login(self, username, password):
        if not self._connect():
            if self.ui_update_callback: self.ui_update_callback("login_fail", "无法连接到服务器")
            return

        self._load_or_create_keys(username)
        
        login_msg = f"LOGIN|{username}|{password}"
        self.client.send(login_msg.encode())
        
        key_exchange_msg = f"KEY_EXCHANGE|{username}|{self.public_key}"
        self.client.send(key_exchange_msg.encode())

        response = self.client.recv(1024).decode()
        if response.startswith("SUCCESS"):
            self.user_info['username'] = username
            
            # The server now sends user list right after login
            user_list_response = self.client.recv(4096).decode()
            if user_list_response.startswith("USER_LIST|"):
                users = json.loads(user_list_response.split("|", 1)[1])
                self.user_info.update(next((u for u in users if u['username'] == username), {}))
                for u in users:
                    self.user_public_keys[u['username']] = u['public_key']
                
                if self.ui_update_callback: self.ui_update_callback("user_list", users)

            self.log_callback(f"✓ 登录成功！欢迎 {username}")
            if self.ui_update_callback: self.ui_update_callback("login_success")
            
            # Start listening for messages
            threading.Thread(target=self._receive_message_loop, daemon=True).start()
            self.client.send(b"READY\n") # Tell server we are ready for offline content
        else:
            error = response.split("|")[1] if "|" in response else response
            if self.ui_update_callback: self.ui_update_callback("login_fail", error)
            self.client.close()

    def _receive_message_loop(self):
        buffer = b""
        while True:
            try:
                # 使用一个循环来确保我们能处理粘包问题
                data = self.client.recv(4096)
                if not data:
                    self.log_callback("[!] 与服务器连接断开")
                    break
                
                buffer += data

                # 持续处理缓冲区中的消息，直到没有完整的消息为止
                while b'\n' in buffer:
                    message_bytes, buffer = buffer.split(b'\n', 1)
                    message = message_bytes.decode()

                    if message.startswith("MSG_FROM"):
                        _, sender, msg = message.split("|", 2)
                        if self.ui_update_callback: self.ui_update_callback("new_message", {"sender": sender, "message": msg})
                    
                    elif message.startswith("ENC_MSG_FROM"):
                        _, sender, enc_msg_hex = message.split("|", 2)
                        decrypted_msg = sm4_decrypt_data(bytes.fromhex(enc_msg_hex), self.sm4_key)
                        if self.ui_update_callback: self.ui_update_callback("new_message", {"sender": sender, "message": f"(加密) {decrypted_msg}"})
                    
                    elif message.startswith("TX_"):
                        if self.transfer_manager:
                            self.transfer_manager.handle_server_command(message)
                            if self.ui_update_callback: self.ui_update_callback("task_update")
                    
                    elif message.startswith("USER_LIST|"):
                        users = json.loads(message.split("|", 1)[1])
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

                    elif message.startswith("FILE_DOWNLOAD_META|"):
                        # 这是文件下载的开始，将剩余的 buffer 交给下载处理器
                        # 注意：这里假设元数据头之后紧接着就是文件内容
                        self._handle_file_download(message_bytes + b'\n' + buffer)
                        buffer = b"" # 下载处理器会清空它需要的部分，这里重置
                        break # 跳出内层while，等待下一次recv

                    else:
                        self.log_callback(f"[*] 服务器通知: {message}")
            
            except Exception as e:
                self.log_callback(f"[!] 消息接收错误: {e}")
                break

    def get_user_list(self):
        if self.client:
            self.client.send(b"GET_USERS")

    def send_message(self, targets, message_content):
        # For simplicity, sending one by one. Batching would be better.
        for target in targets:
            # Check if we have the target's public key for encryption
            target_pubkey = self.user_public_keys.get(target)
            if target_pubkey:
                encrypted_key = sm2_encrypt(target_pubkey, self.sm4_key)
                encrypted_message = sm4_encrypt_data(message_content.encode(), self.sm4_key)
                msg = f"ENC_MSG|{target}|{encrypted_key.hex()}|{encrypted_message.hex()}"
                self.client.send(msg.encode())
            else:
                # Fallback to plain text if no key (or handle error)
                self.log_callback(f"警告: 未找到 {target} 的公钥，将发送明文消息。")
                msg = f"MSG|{target}|{message_content}"
                self.client.send(msg.encode())

    def start_file_transfer(self, targets, filepath):
        if not self.transfer_manager:
            self.log_callback("错误: TransferManager 未初始化。")
            return
        
        file_hash = calculate_sm3(filepath)
        self.transfer_manager.start_new_transfer(filepath, targets, file_hash)
        if self.ui_update_callback: self.ui_update_callback("task_update")

    def _handle_file_download(self, buffer):
        """处理文件下载逻辑，从缓冲区解析元数据并接收文件。"""
        try:
            header, content = buffer.split(b'\n', 1)
            meta_json = header.decode().split("|", 1)[1]
            meta = json.loads(meta_json)
            
            filename = meta['filename']
            filesize = int(meta['filesize'])
            file_hash = meta['file_hash']
            signature = meta['signature']
            from_user = meta['from_user']
            encrypted_key_hex = meta.get('encrypted_key_hex')

            self.log_callback(f"↓ 开始接收文件 '{filename}' (大小: {filesize} bytes) 来自 {from_user}")

            # 确保接收目录存在
            received_dir = os.path.join("client", "received", self.user_info['username'])
            os.makedirs(received_dir, exist_ok=True)
            filepath = os.path.join(received_dir, filename)

            received_size = 0
            with open(filepath, "wb") as f:
                if content:
                    f.write(content)
                    received_size += len(content)
                
                while received_size < filesize:
                    chunk = self.client.recv(4096)
                    if not chunk:
                        break
                    f.write(chunk)
                    received_size += len(chunk)

            self.log_callback(f"✓ 文件 '{filename}' 接收完成。正在校验...")

            # 校验文件
            received_hash = calculate_sm3(filepath)
            if received_hash != file_hash:
                self.log_callback(f"✗ 文件 '{filename}' 哈希校验失败！")
                os.remove(filepath)
                return

            sender_pubkey = self.user_public_keys.get(from_user)
            if not sender_pubkey:
                self.log_callback(f"✗ 未找到发送者 {from_user} 的公钥，无法验证签名。")
                # 根据安全策略，可以选择删除或保留文件
                return

            if not sm2_verify_signature(sender_pubkey, signature, file_hash):
                self.log_callback(f"✗ 文件 '{filename}' 签名校验失败！")
                os.remove(filepath)
                return

            self.log_callback(f"✓ 文件 '{filename}' 校验成功！")

            # 如果文件被加密，则解密
            if encrypted_key_hex:
                try:
                    sm4_key = sm2_decrypt(self.private_key, encrypted_key_hex)
                    decrypted_filepath = os.path.join(received_dir, f"decrypted_{filename}")
                    sm4_decrypt_file(filepath, decrypted_filepath, sm4_key)
                    self.log_callback(f"✓ 文件 '{filename}' 已解密为 'decrypted_{filename}'")
                    os.remove(filepath) # 删除加密的原始文件
                except Exception as e:
                    self.log_callback(f"✗ 文件解密失败: {e}")

        except Exception as e:
            self.log_callback(f"✗ 处理文件下载时出错: {e}")

    def download_file(self, file_id):
        """向服务器请求下载文件"""
        if self.client:
            self.log_callback(f"→ 请求下载文件 ID: {file_id}")
            msg = f"DOWNLOAD_FILE|{file_id}\n"
            self.client.send(msg.encode())

    def get_all_users_for_admin(self):
        if self.client:
            self.client.send(b"GET_ALL_USERS_ADMIN\n")

    def get_audit_logs(self):
        if self.client:
            self.client.send(b"GET_AUDIT_LOGS\n")
