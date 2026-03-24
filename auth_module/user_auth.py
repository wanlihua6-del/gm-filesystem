"""
用户注册与登录模块

提供用户注册、登录、公钥管理等功能
"""

import socket
import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crypto.sm2_crypto import generate_sm2_keypair


class UserAuth:
    """
    用户认证管理类
    
    属性:
        host: 服务器地址
        port: 服务器端口
        client: socket 连接对象
        username: 当前用户名
        private_key: 用户 SM2 私钥
        public_key: 用户 SM2 公钥
    """
    
    def __init__(self, host='127.0.0.1', port=5000):
        """
        初始化用户认证类
        
        参数:
            host: 服务器地址
            port: 服务器端口
        """
        self.host = host
        self.port = port
        self.client = None
        self.username = None
        self.private_key = None
        self.public_key = None
    
    def connect(self):
        """
        连接到服务器
        
        返回:
            True 表示连接成功，False 表示失败
        """
        try:
            self.client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client.connect((self.host, self.port))
            print("✓ 已连接到服务器")
            return True
        except Exception as e:
            print(f"✗ 连接服务器失败：{e}")
            return False
    
    def generate_keys(self):
        """
        生成用户的 SM2 密钥对
        
        返回:
            True 表示生成成功
        """
        self.private_key, self.public_key = generate_sm2_keypair()
        print("✓ 已生成 SM2 密钥对")
        print(f"  公钥：{self.public_key.hex() if isinstance(self.public_key, bytes) else self.public_key}")
        return True
    
    def register(self, username, password):
        """
        注册用户
        
        参数:
            username: 用户名
            password: 密码
        
        返回:
            True 表示注册成功，False 表示失败
        """
        if not self.client:
            print("✗ 未连接到服务器")
            return False
        
        # 发送注册请求：REGISTER|用户名 | 密码 | 公钥
        register_msg = f"REGISTER|{username}|{password}|{self.public_key.hex() if isinstance(self.public_key, bytes) else self.public_key}"
        self.client.send(register_msg.encode())
        
        response = self.client.recv(1024).decode()
        
        if response == "REGISTER_SUCCESS":
            self.username = username
            print(f"✓ 注册成功！欢迎 {username}")
            return True
        elif response == "USER_EXISTS":
            print(f"✗ 注册失败：用户 {username} 已存在")
            return False
        else:
            print(f"✗ 注册失败：{response}")
            return False
    
    def login(self, username, password):
        """
        用户登录
        
        参数:
            username: 用户名
            password: 密码
        
        返回:
            True 表示登录成功，False 表示失败
        """
        if not self.client:
            print("✗ 未连接到服务器")
            return False
        
        # 发送登录请求：LOGIN|用户名 | 密码 | 公钥
        login_msg = f"LOGIN|{username}|{password}|{self.public_key.hex() if isinstance(self.public_key, bytes) else self.public_key}"
        self.client.send(login_msg.encode())
        
        response = self.client.recv(1024).decode()
        
        if response == "LOGIN_SUCCESS":
            self.username = username
            print(f"✓ 登录成功！欢迎 {username}")
            
            # 接收在线用户列表
            users_response = self.client.recv(4096).decode()
            if users_response.startswith("ONLINE_USERS|"):
                online_users = users_response.split("|")[1].split(",")
                print(f"\n当前在线用户：{', '.join(online_users)}")
            return True
        elif response == "USER_NOT_FOUND":
            print(f"✗ 登录失败：用户 {username} 不存在")
            return False
        elif response == "WRONG_PASSWORD":
            print(f"✗ 登录失败：密码错误")
            return False
        else:
            print(f"✗ 登录失败：{response}")
            return False
    
    def get_user_list(self):
        """
        获取所有注册用户列表
        
        返回:
            用户列表（字符串列表）
        """
        if not self.client:
            return []
        
        self.client.send("GET_USERS".encode())
        response = self.client.recv(4096).decode()
        
        if response.startswith("USER_LIST|"):
            users = response.split("|")[1].split(",")
            return [u for u in users if u]
        return []
    
    def get_user_pubkey(self, target_username):
        """
        获取指定用户的公钥
        
        参数:
            target_username: 目标用户名
        
        返回:
            公钥字符串，如果用户不存在则返回 None
        """
        if not self.client:
            return None
        
        self.client.send(f"GET_PUBKEY|{target_username}".encode())
        response = self.client.recv(4096).decode()
        
        if response.startswith("PUBKEY|"):
            parts = response.split("|")
            if len(parts) == 3:
                return parts[2]
        return None
    
    def close(self):
        """
        关闭连接
        """
        if self.client:
            self.client.close()
            print("✓ 已断开连接")


def show_welcome_menu():
    """
    显示欢迎菜单
    
    返回:
        用户选择的选项 ('1' 或 '2')
    """
    print("\n" + "=" * 60)
    print("欢迎使用国密安全文件传输系统")
    print("=" * 60)
    print("\n请选择操作：")
    print("1. 注册新用户")
    print("2. 登录已有账户")
    
    choice = input("\n请输入选项 (1/2): ")
    return choice


def auth_flow():
    """
    执行完整的认证流程
    
    返回:
        UserAuth 对象（已登录），如果失败则返回 None
    """
    # 创建认证对象
    auth = UserAuth()
    
    # 连接服务器
    if not auth.connect():
        return None
    
    # 生成密钥对
    auth.generate_keys()
    
    # 显示欢迎菜单
    choice = show_welcome_menu()
    
    if choice == "1":
        # 注册流程
        print("\n--- 新用户注册 ---")
        username = input("请输入用户名：")
        password = input("请输入密码：")
        
        if auth.register(username, password):
            return auth
        else:
            return None
    
    elif choice == "2":
        # 登录流程
        print("\n--- 用户登录 ---")
        username = input("请输入用户名：")
        password = input("请输入密码：")
        
        if auth.login(username, password):
            return auth
        else:
            return None
    else:
        print("\n无效的选项")
        return None


# 测试代码
if __name__ == "__main__":
    print("=" * 60)
    print("用户注册登录模块测试")
    print("=" * 60)
    
    # 执行认证流程
    auth = auth_flow()
    
    if auth:
        print("\n" + "=" * 60)
        print("✅ 认证成功！")
        print("=" * 60)
        print(f"当前用户：{auth.username}")
        print(f"SM2 私钥：{auth.private_key}")
        print(f"SM2 公钥：{auth.public_key.hex() if isinstance(auth.public_key, bytes) else auth.public_key}")
        
        # 测试获取用户列表
        print("\n【测试功能】获取用户列表")
        users = auth.get_user_list()
        print(f"注册用户：{users}")
        
        # 测试获取其他用户公钥
        if len(users) > 1:
            other_user = [u for u in users if u != auth.username][0]
            print(f"\n【测试功能】获取用户 {other_user} 的公钥")
            pubkey = auth.get_user_pubkey(other_user)
            if pubkey:
                print(f"公钥：{pubkey[:32]}...")
            else:
                print("未找到该用户的公钥")
        
        print("\n按 Enter 键退出...")
        input()
        auth.close()
    else:
        print("\n❌ 认证失败")
        sys.exit(1)
