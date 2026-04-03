"""
国密安全文件传输系统 - 可视化界面

提供图形化用户界面用于用户注册、登录和文件传输
"""

import socket
import sys
import os
import json
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog
import threading

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crypto.sm4_crypto import *
from crypto.sm3_hash import *
from crypto.sm2_crypto import *


class SecureFileTransferGUI:
    """
    安全文件传输系统 GUI 主窗口类
    
    属性:
        root: Tkinter 根窗口
        client: Socket 连接对象
        username: 当前用户名
        private_key: SM2 私钥
        public_key: SM2 公钥
        sm4_key: SM4 会话密钥
    """
    
    def __init__(self, root):
        """
        初始化 GUI 主窗口
        
        参数:
            root: Tkinter 根窗口对象
        """
        self.root = root
        self.root.title("国密安全文件传输系统")
        self.root.geometry("900x700")
        
        # 连接状态
        self.client = None
        self.username = None
        self.private_key = None
        self.public_key = None
        self.sm4_key = None
        self.send_lock = threading.Lock()
        
        # 创建界面
        self.create_login_frame()
        self.create_main_frame()
        
        # 启动消息接收线程
        self.running = True
    
    def create_login_frame(self):
        """创建登录框架"""
        self.login_frame = tk.Frame(self.root, bg="#f0f0f0")
        self.login_frame.pack(fill=tk.BOTH, expand=True, padx=50, pady=50)
        
        # 标题
        title_label = tk.Label(
            self.login_frame,
            text="🔐 国密安全文件传输系统",
            font=("微软雅黑", 20, "bold"),
            bg="#2c3e50",
            fg="white",
            pady=20
        )
        title_label.pack(fill=tk.X)
        
        # 登录表单框架
        form_frame = tk.Frame(self.login_frame, bg="#f0f0f0")
        form_frame.pack(pady=40, padx=60)
        
        # 用户名
        tk.Label(form_frame, text="用户名:", font=("微软雅黑", 12), bg="#f0f0f0").grid(row=0, column=0, sticky=tk.W, pady=10)
        self.username_entry = tk.Entry(form_frame, width=30, font=("微软雅黑", 11))
        self.username_entry.grid(row=0, column=1, pady=10, padx=10)
        
        # 密码
        tk.Label(form_frame, text="密码:", font=("微软雅黑", 12), bg="#f0f0f0").grid(row=1, column=0, sticky=tk.W, pady=10)
        self.password_entry = tk.Entry(form_frame, width=30, font=("微软雅黑", 11), show="*")
        self.password_entry.grid(row=1, column=1, pady=10, padx=10)
        
        # 按钮框架
        btn_frame = tk.Frame(form_frame, bg="#f0f0f0")
        btn_frame.grid(row=2, column=0, columnspan=2, pady=20)
        
        # 注册按钮
        self.register_btn = tk.Button(
            btn_frame, text="注册", font=("微软雅黑", 11),
            bg="#3498db", fg="white", width=12,
            command=self.register_user
        )
        self.register_btn.pack(side=tk.LEFT, padx=10)
        
        # 登录按钮
        self.login_btn = tk.Button(
            btn_frame, text="登录", font=("微软雅黑", 11),
            bg="#2ecc71", fg="white", width=12,
            command=self.login_user
        )
        self.login_btn.pack(side=tk.LEFT, padx=10)
        
        # 状态标签
        self.status_label = tk.Label(
            self.login_frame, text="",
            font=("微软雅黑", 10),
            bg="#f0f0f0", fg="red"
        )
        self.status_label.pack(pady=10)
    
    def create_main_frame(self):
        """创建主界面框架（登录后显示）"""
        self.main_frame = tk.Frame(self.root, bg="#ecf0f1")
        # 初始不显示，登录后再 pack
        
        # 顶部信息栏
        top_frame = tk.Frame(self.main_frame, bg="#34495e", height=60)
        top_frame.pack(fill=tk.X)
        
        self.user_info_label = tk.Label(
            top_frame, text="",
            font=("微软雅黑", 11),
            bg="#34495e", fg="white"
        )
        self.user_info_label.pack(pady=15, padx=20)
        
        # 主体内容（左右分栏）
        content_frame = tk.Frame(self.main_frame, bg="#ecf0f1")
        content_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)
        
        # 左侧 - 用户列表和操作
        left_frame = tk.LabelFrame(content_frame, text="操作面板", font=("微软雅黑", 11, "bold"))
        left_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        
        # 用户列表
        tk.Label(left_frame, text="注册用户列表（可多选）:", font=("微软雅黑", 10, "bold")).pack(pady=5)

        self.users_listbox = tk.Listbox(left_frame, width=20, height=10, font=("微软雅黑", 10), selectmode=tk.MULTIPLE)
        self.users_listbox.pack(pady=5)
        
        # 刷新按钮
        tk.Button(
            left_frame, text="刷新用户列表",
            font=("微软雅黑", 9), width=15,
            command=self.refresh_user_list
        ).pack(pady=5)
        
        # 分隔线
        ttk.Separator(left_frame, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=10)
        
        # 发送文件
        tk.Label(left_frame, text="文件传输:", font=("微软雅黑", 10, "bold")).pack(pady=5)

        tk.Button(
            left_frame, text="选择并发送文件",
            font=("微软雅黑", 9), width=15,
            command=self.send_file
        ).pack(pady=5)

        # 发送消息
        tk.Label(left_frame, text="加密聊天:", font=("微软雅黑", 10, "bold")).pack(pady=5)

        self.msg_entry = tk.Entry(left_frame, width=18, font=("微软雅黑", 9))
        self.msg_entry.pack(pady=5)
        self.msg_entry.bind("<Return>", lambda e: self.send_chat_message())

        tk.Button(
            left_frame, text="发送安全消息",
            font=("微软雅黑", 9), width=15,
            command=self.send_chat_message
        ).pack(pady=5)
        
        # 退出按钮
        tk.Button(
            left_frame, text="退出系统",
            font=("微软雅黑", 9), width=15,
            bg="#e74c3c", fg="white",
            command=self.exit_system
        ).pack(pady=20)
        
        # 右侧 - 日志显示
        right_frame = tk.LabelFrame(content_frame, text="系统日志", font=("微软雅黑", 11, "bold"))
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        # 日志文本框
        self.log_text = scrolledtext.ScrolledText(
            right_frame, wrap=tk.WORD, width=60, height=30,
            font=("Consolas", 9), bg="#1e272e", fg="#00ff00"
        )
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
    
    def log_message(self, message):
        """
        在日志区域显示消息
        
        参数:
            message: 要显示的消息
        """
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
    
    def connect_to_server(self):
        """连接到服务器"""
        try:
            self.client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client.connect(('127.0.0.1', 5000))
            self.log_message("✓ 已连接到服务器")
            return True
        except Exception as e:
            self.log_message(f"✗ 连接服务器失败：{e}")
            return False
    
    def generate_keys(self, username):
        """加载或生成 SM2 密钥对和 SM4 会话密钥（SM2 密钥对按用户名持久化）"""
        keys_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"keys_{username}.json")
        if os.path.exists(keys_file):
            with open(keys_file, "r") as f:
                data = json.load(f)
            self.private_key = data["private_key"]
            self.public_key = data["public_key"]
            self.log_message("✓ 已加载持久化 SM2 密钥对")
        else:
            self.private_key, self.public_key = generate_sm2_keypair()
            with open(keys_file, "w") as f:
                json.dump({"private_key": self.private_key, "public_key": self.public_key}, f)
            self.log_message("✓ 已生成并保存新的 SM2 密钥对")
        self.sm4_key = generate_sm4_key()
        self.log_message("✓ 已生成 SM4 会话密钥")
    
    def register_user(self):
        """处理用户注册"""
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()
        
        if not username or not password:
            messagebox.showerror("错误", "用户名和密码不能为空！")
            return
        
        # 禁用按钮防止重复点击
        self.register_btn.config(state=tk.DISABLED)
        self.login_btn.config(state=tk.DISABLED)
        self.status_label.config(text="正在连接服务器...", fg="orange")
        
        # 使用后台线程处理注册，避免阻塞 GUI
        threading.Thread(target=self._register_thread, args=(username, password), daemon=True).start()
    
    def _register_thread(self, username, password):
        """注册后台线程"""
        try:
            if not self.connect_to_server():
                self.root.after(0, lambda: self.status_label.config(text="连接服务器失败", fg="red"))
                self.root.after(0, lambda: self.register_btn.config(state=tk.NORMAL))
                self.root.after(0, lambda: self.login_btn.config(state=tk.NORMAL))
                return
            
            self.generate_keys(username)

            # 发送注册请求
            pubkey_str = self.public_key.hex() if isinstance(self.public_key, bytes) else self.public_key
            password_hash = sm3.sm3_hash(func.bytes_to_list(password.encode()))
            register_msg = f"REGISTER|{username}|{password_hash}|{pubkey_str}"
            self.client.send(register_msg.encode())
            
            response = self.client.recv(1024).decode()
            
            # 在主线程中更新 UI
            if response == "REGISTER_SUCCESS":
                self.username = username
                self.root.after(0, lambda: messagebox.showinfo("成功", f"注册成功！欢迎 {username}"))
                self.root.after(0, self.show_main_interface)
            elif response == "USER_EXISTS":
                self.root.after(0, lambda: messagebox.showerror("错误", f"用户 {username} 已存在！"))
                self.root.after(0, lambda: self.client.close())
                self.root.after(0, lambda: setattr(self, 'client', None))
                self.root.after(0, lambda: self.status_label.config(text="用户已存在", fg="red"))
                self.root.after(0, lambda: self.register_btn.config(state=tk.NORMAL))
                self.root.after(0, lambda: self.login_btn.config(state=tk.NORMAL))
            else:
                self.root.after(0, lambda: messagebox.showerror("错误", f"注册失败：{response}"))
                self.root.after(0, lambda: self.client.close())
                self.root.after(0, lambda: setattr(self, 'client', None))
                self.root.after(0, lambda: self.status_label.config(text="注册失败", fg="red"))
                self.root.after(0, lambda: self.register_btn.config(state=tk.NORMAL))
                self.root.after(0, lambda: self.login_btn.config(state=tk.NORMAL))
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("错误", f"注册异常：{str(e)}"))
            self.root.after(0, lambda: self.status_label.config(text="连接异常", fg="red"))
            self.root.after(0, lambda: self.register_btn.config(state=tk.NORMAL))
            self.root.after(0, lambda: self.login_btn.config(state=tk.NORMAL))
    
    def login_user(self):
        """处理用户登录"""
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()
        
        if not username or not password:
            messagebox.showerror("错误", "用户名和密码不能为空！")
            return
        
        # 禁用按钮防止重复点击
        self.register_btn.config(state=tk.DISABLED)
        self.login_btn.config(state=tk.DISABLED)
        self.status_label.config(text="正在连接服务器...", fg="orange")
        
        # 使用后台线程处理登录，避免阻塞 GUI
        threading.Thread(target=self._login_thread, args=(username, password), daemon=True).start()
    
    def _login_thread(self, username, password):
        """登录后台线程"""
        try:
            if not self.connect_to_server():
                self.root.after(0, lambda: self.status_label.config(text="连接服务器失败", fg="red"))
                self.root.after(0, lambda: self.register_btn.config(state=tk.NORMAL))
                self.root.after(0, lambda: self.login_btn.config(state=tk.NORMAL))
                return
            
            self.generate_keys(username)

            # 发送登录请求
            pubkey_str = self.public_key.hex() if isinstance(self.public_key, bytes) else self.public_key
            password_hash = sm3.sm3_hash(func.bytes_to_list(password.encode()))
            login_msg = f"LOGIN|{username}|{password_hash}|{pubkey_str}"
            self.client.send(login_msg.encode())
            
            response = self.client.recv(1024).decode()
            
            # 在主线程中更新 UI
            if response == "LOGIN_SUCCESS":
                self.username = username
                self.root.after(0, lambda: messagebox.showinfo("成功", f"登录成功！欢迎 {username}"))
                self.root.after(0, self.show_main_interface)
            elif response == "USER_NOT_FOUND":
                self.root.after(0, lambda: messagebox.showerror("错误", f"用户 {username} 不存在！"))
                self.root.after(0, lambda: self.client.close())
                self.root.after(0, lambda: setattr(self, 'client', None))
                self.root.after(0, lambda: self.status_label.config(text="用户不存在", fg="red"))
                self.root.after(0, lambda: self.register_btn.config(state=tk.NORMAL))
                self.root.after(0, lambda: self.login_btn.config(state=tk.NORMAL))
            elif response == "WRONG_PASSWORD":
                self.root.after(0, lambda: messagebox.showerror("错误", "密码错误！"))
                self.root.after(0, lambda: self.client.close())
                self.root.after(0, lambda: setattr(self, 'client', None))
                self.root.after(0, lambda: self.status_label.config(text="密码错误", fg="red"))
                self.root.after(0, lambda: self.register_btn.config(state=tk.NORMAL))
                self.root.after(0, lambda: self.login_btn.config(state=tk.NORMAL))
            else:
                self.root.after(0, lambda: messagebox.showerror("错误", f"登录失败：{response}"))
                self.root.after(0, lambda: self.client.close())
                self.root.after(0, lambda: setattr(self, 'client', None))
                self.root.after(0, lambda: self.status_label.config(text="登录失败", fg="red"))
                self.root.after(0, lambda: self.register_btn.config(state=tk.NORMAL))
                self.root.after(0, lambda: self.login_btn.config(state=tk.NORMAL))
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("错误", f"登录异常：{str(e)}"))
            self.root.after(0, lambda: self.status_label.config(text="连接异常", fg="red"))
            self.root.after(0, lambda: self.register_btn.config(state=tk.NORMAL))
            self.root.after(0, lambda: self.login_btn.config(state=tk.NORMAL))
    
    def show_main_interface(self):
        """显示主界面"""
        self.login_frame.pack_forget()
        self.main_frame.pack(fill=tk.BOTH, expand=True)
        
        pubkey_str = self.public_key.hex() if isinstance(self.public_key, bytes) else self.public_key
        self.user_info_label.config(text=f"当前用户：{self.username} | SM4 密钥：{self.sm4_key.hex()[:16]}...")
        
        # 先启动消息接收线程，然后发送 READY 信号通知服务器可以发送离线文件
        threading.Thread(target=self.receive_messages, daemon=True).start()
        self.client.send(b"READY\n")
        
        # 等待 100ms 让消息接收线程准备好，然后刷新用户列表
        def refresh_later():
            self.refresh_user_list()
        
        self.root.after(100, refresh_later)
    
    def _refresh_user_list_thread(self):
        """刷新用户列表的后台线程"""
        try:
            if not self.client:
                return
            
            self.client.send("GET_USERS".encode())
            response = self.client.recv(4096).decode()
            
            # 在主线程中更新 UI
            def update_ui():
                self.users_listbox.delete(0, tk.END)
                
                if response.startswith("USER_LIST|"):
                    users = response.split("|")[1].split(",")
                    for user in users:
                        if user:
                            self.users_listbox.insert(tk.END, user)
                    
                    self.log_message(f"✓ 获取到 {len(users)} 个注册用户")
            
            self.root.after(0, update_ui)
        except Exception as e:
            self.root.after(0, lambda: self.log_message(f"✗ 获取用户列表失败：{e}"))
    
    def refresh_user_list(self):
        """刷新用户列表（公共方法，调用后台线程）"""
        threading.Thread(target=self._refresh_user_list_thread, daemon=True).start()
    
    def _get_user_pubkey_thread(self, target_username, callback):
        """获取用户公钥的后台线程"""
        try:
            if not self.client:
                self.root.after(0, lambda: callback(None))
                return
            
            self.client.send(f"GET_PUBKEY|{target_username}".encode())
            response = self.client.recv(4096).decode()
            
            if response.startswith("PUBKEY|"):
                parts = response.split("|")
                if len(parts) == 3:
                    self.root.after(0, lambda: callback(parts[2]))
                    return
            
            self.root.after(0, lambda: callback(None))
        except Exception as e:
            self.root.after(0, lambda: callback(None))
    
    def get_user_pubkey_sync(self, target_username):
        """同步获取用户公钥（用于 send_file 方法）"""
        result = {'pubkey': None}
        event = threading.Event()
        
        def callback(pubkey):
            result['pubkey'] = pubkey
            event.set()
        
        threading.Thread(target=self._get_user_pubkey_thread, args=(target_username, callback), daemon=True).start()
        event.wait(timeout=5)  # 等待最多 5 秒
        
        return result['pubkey']
    
    def send_file(self):
        """发送加密文件（支持一对多）"""
        selections = self.users_listbox.curselection()
        if not selections:
            messagebox.showwarning("警告", "请先选择目标用户！")
            return

        targets = [self.users_listbox.get(i) for i in selections]
        targets = [t for t in targets if t != self.username]
        if not targets:
            messagebox.showwarning("警告", "不能发送给自己！")
            return

        filepath = filedialog.askopenfilename(title="选择要发送的文件")
        if not filepath:
            return

        for target in targets:
            self.log_message(f"正在获取 {target} 的公钥...")
            target_pubkey = self.get_user_pubkey_sync(target)
            if not target_pubkey:
                messagebox.showerror("错误", f"未找到用户 {target} 的公钥！")
                continue
            threading.Thread(target=self._send_file_thread, args=(target, target_pubkey, filepath), daemon=True).start()

    def _send_file_thread(self, target, target_pubkey, filepath):
        """发送文件的后台线程"""
        filename = os.path.basename(filepath)
        self.log_message(f"📤 准备发送文件：{filename} → {target}")

        # 计算文件哈希
        file_hash = calculate_sm3(filepath)
        self.log_message(f"  └─ SM3 哈希：{file_hash[:32]}...")

        # 生成数字签名
        signature = sign_message(self.private_key, file_hash)
        self.log_message(f"  └─ 已生成数字签名")

        # 快照当前 sm4_key，避免并发时被 KEY_EXCHANGE 覆盖
        sm4_key_snapshot = self.sm4_key

        # 使用目标用户公钥加密 SM4 密钥
        encrypted_key = sm2_encrypt(target_pubkey, sm4_key_snapshot)
        self.log_message(f"  └─ 已加密 SM4 密钥")

        # 加密文件（在锁外完成，不占用 socket）
        encrypted_path = f"encrypted_{target}_{filename}"
        encrypt_file(filepath, encrypted_path, sm4_key_snapshot)
        filesize = os.path.getsize(encrypted_path)
        self.log_message(f"  └─ 文件已加密")

        # 用锁保证单次完整发送不与其他线程交错
        with self.send_lock:
            key_header = f"KEY_EXCHANGE|{target}|{encrypted_key.hex()}\n"
            self.client.send(key_header.encode())

            header = f"FILE|{target}|{filename}|{filesize}|{file_hash}|{signature}\n"
            self.client.send(header.encode())

            with open(encrypted_path, "rb") as f:
                while True:
                    chunk = f.read(1024)
                    if not chunk:
                        break
                    self.client.send(chunk)

        self.log_message(f"✓ 文件发送完成：{filename} → {target}")
        os.remove(encrypted_path)
    
    def receive_messages(self):
        """接收消息的后台线程"""
        buffer = b""
        
        while self.running and self.client:
            try:
                chunk = self.client.recv(1024)
                if not chunk:
                    break
                
                buffer += chunk
                
                if b"\n" in buffer:
                    header, buffer = buffer.split(b"\n", 1)
                    message = header.decode()
                    
                    # 处理不同类型的消息
                    if message.startswith("KEY_EXCHANGE|"):
                        self.handle_key_exchange(message)
                    elif message.startswith("FILE_FROM|"):
                        buffer = self.handle_file_receive(message, buffer)
                    elif message.startswith("MSG|") or message.startswith("ENC_MSG|"):
                        self.handle_incoming_message(message)
                    elif message.startswith("ONLINE_USERS|"):
                        self.refresh_user_list()
                    
            except Exception as e:
                if self.running:
                    self.log_message(f"✗ 接收错误：{e}")
                break
    
    def handle_key_exchange(self, message):
        """
        处理密钥交换消息

        参数:
            message: KEY_EXCHANGE 消息字符串
        """
        parts = message.split("|")
        sender = parts[1]
        encrypted_key_hex = parts[2]

        self.log_message(f"📥 收到来自 {sender} 的加密密钥")

        # 解密 SM4 密钥
        encrypted_key = bytes.fromhex(encrypted_key_hex)
        try:
            self.sm4_key = sm2_decrypt(self.private_key, encrypted_key)
            self.log_message(f"✓ 已解密获得 SM4 会话密钥")
        except Exception as e:
            self.log_message(f"✗ 会话密钥解密失败：{e}")

    def handle_incoming_message(self, message):
        """处理收到的文本消息"""
        parts = message.split("|")
        msg_type = parts[0]
        sender = parts[1]
        content = "|".join(parts[2:])

        if msg_type == "ENC_MSG":
            try:
                encrypted_bytes = bytes.fromhex(content)
                decrypted_bytes = decrypt_data(encrypted_bytes, self.sm4_key)
                text = decrypted_bytes.decode("utf-8")
                self.log_message(f"💬 [密] {sender}: {text}")
            except Exception as e:
                self.log_message(f"💬 [密] 收到来自 {sender} 的加密消息，但解密失败：{e}")
        else:
            self.log_message(f"💬 {sender}: {content}")

    def send_chat_message(self):
        """发送加密聊天消息"""
        content = self.msg_entry.get().strip()
        if not content:
            return

        indices = self.users_listbox.curselection()
        if not indices:
            messagebox.showwarning("提示", "请先在左侧选择消息接收者！")
            return

        targets = [self.users_listbox.get(i) for i in indices]
        self.msg_entry.delete(0, tk.END)

        for target in targets:
            self.log_message(f"📤 正在发送消息给 {target}...")

            # 获取目标公钥并发送
            threading.Thread(target=self._send_chat_thread, args=(target, content), daemon=True).start()

    def _send_chat_thread(self, target, content):
        """发送消息的后台线程"""
        target_pubkey = self.get_user_pubkey_sync(target)
        if not target_pubkey:
            self.log_message(f"✗ 无法发送消息：未找到 {target} 的公钥")
            return

        try:
            # 1. 密钥交换
            sm4_key_snapshot = self.sm4_key
            encrypted_key = sm2_encrypt(target_pubkey, sm4_key_snapshot)

            # 2. 加密消息内容
            encrypted_content = encrypt_data(content.encode("utf-8"), sm4_key_snapshot)

            with self.send_lock:
                # 发送密钥
                key_header = f"KEY_EXCHANGE|{target}|{encrypted_key.hex()}\n"
                self.client.send(key_header.encode())

                # 发送加密消息
                msg_header = f"ENC_MSG|{target}|{encrypted_content.hex()}\n"
                self.client.send(msg_header.encode())

            self.log_message(f"✓ 消息已发送给 {target}")
        except Exception as e:
            self.log_message(f"✗ 发送消息给 {target} 失败：{e}")
    
    def handle_file_receive(self, message, buffer):
        """
        处理文件接收消息

        参数:
            message: FILE_FROM 消息头
            buffer: 包含文件数据的缓冲区
        返回:
            接收文件后剩余的 buffer 数据
        """
        parts = message.split("|")
        sender = parts[1]
        filename = parts[2]
        filesize = int(parts[3])
        file_hash = parts[4]
        signature = parts[5]

        self.log_message(f"📥 收到来自 {sender} 的文件：{filename}")

        # 接收加密文件
        received_size = 0
        encrypted_path = "encrypted_" + filename
        leftover = b""

        with open(encrypted_path, "wb") as f:
            # 先写入 buffer 中已有的数据（但不超过 filesize）
            if len(buffer) > 0:
                actual_write = min(len(buffer), filesize)
                f.write(buffer[:actual_write])
                leftover = buffer[actual_write:]
                received_size = actual_write

            # 继续接收剩余数据
            while received_size < filesize:
                chunk = self.client.recv(1024)
                need = filesize - received_size
                write_data = chunk[:need]
                f.write(write_data)
                received_size += len(write_data)
                if len(chunk) > need:
                    leftover = chunk[need:] + leftover
        
        self.log_message(f"  └─ 加密文件已接收：{filesize} 字节")
        
        # 验证签名
        try:
            # 获取发送方公钥
            sender_pubkey = self.get_user_pubkey_sync(sender)
            if sender_pubkey:
                verify_signature(sender_pubkey, signature, file_hash)
                self.log_message(f"✓ 发送者身份验证成功")
            else:
                self.log_message(f"⚠ 未找到发送者公钥")
        except Exception as e:
            self.log_message(f"✗ 签名验证失败：{e}")
        
        # 解密文件
        recv_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "received", self.username)
        os.makedirs(recv_dir, exist_ok=True)
        decrypted_path = os.path.join(recv_dir, filename)
        decrypt_file(encrypted_path, decrypted_path, self.sm4_key)
        self.log_message(f"  └─ 文件已解密：{decrypted_path}")
        
        # 验证完整性
        new_hash = calculate_sm3(decrypted_path)
        if new_hash == file_hash:
            self.log_message(f"✓ 文件完整性验证成功")
        else:
            self.log_message(f"⚠ 文件完整性验证失败！可能被篡改")
        
        # 清理临时文件
        os.remove(encrypted_path)
        self.log_message(f"✓ 临时文件已清理")
        return leftover
    
    def exit_system(self):
        """退出系统"""
        self.running = False
        if self.client:
            self.client.close()
        self.root.quit()


def main():
    """主函数"""
    root = tk.Tk()
    app = SecureFileTransferGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
