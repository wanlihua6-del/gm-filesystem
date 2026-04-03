# client/client_logic.py
import socket
import threading
import os
import sys
import json
import logging
from queue import Queue
import time

# Add project root to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crypto.sm4_crypto import *
from crypto.sm3_hash import *
from crypto.sm2_crypto import *
from client.transfer_manager import TransferManager

HOST = '127.0.0.1'
PORT = 5000

def setup_logger(name, log_file, level=logging.INFO):
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setFormatter(formatter)
    logger = logging.getLogger(name)
    logger.setLevel(level)
    if not logger.handlers:
        logger.addHandler(file_handler)
    return logger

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

    def _connect(self):
        try:
            self.client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client.connect((HOST, PORT))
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
        while True:
            try:
                message = self.client.recv(4096).decode()
                if not message:
                    self.log_callback("[!] 与服务器连接断开")
                    break
                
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
