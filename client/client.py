import socket
import threading
import os
import sys
import logging
from datetime import datetime
from queue import Queue

# 添加项目根目录到 Python 路径（支持跨包导入）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 导入国密算法模块
from crypto.sm4_crypto import *
from crypto.sm3_hash import *
from crypto.sm2_crypto import *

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

# 初始化客户端日志记录器
client_logger = setup_logger('CLIENT', 'client.log', logging.INFO)

# ===== 1. 生成 SM4 会话密钥（用于文件加密）=====
key = generate_sm4_key()
client_logger.info("生成新的 SM4 会话密钥")
print("当前 SM4 会话密钥:", key.hex())

# ===== 2. 生成 SM2 密钥对（用于身份认证和密钥交换）=====
private_key, public_key = generate_sm2_keypair()
client_logger.info("生成新的 SM2 密钥对")

print("SM2 公钥:", public_key.hex() if isinstance(public_key, bytes) else public_key)

client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
client.connect((HOST, PORT))

print("\n" + "=" * 60)
print("欢迎使用国密安全文件传输系统")
print("=" * 60)
print("\n请选择操作：")
print("1. 注册新用户")
print("2. 登录已有账户")

choice = input("\n请输入选项 (1/2): ")

if choice == "1":
    # 注册新用户
    username = input("\n请输入用户名：")
    password = input("请输入密码：")
    
    client_logger.info(f"用户 {username} 尝试注册")
    
    # 发送注册请求：REGISTER|用户名 | 密码 | 公钥
    register_msg = f"REGISTER|{username}|{password}|{public_key.hex() if isinstance(public_key, bytes) else public_key}"
    client.send(register_msg.encode())
    
    response = client.recv(1024).decode()
    
    if response == "REGISTER_SUCCESS":
        client_logger.info(f"用户 {username} 注册成功")
        print(f"\n✓ 注册成功！欢迎 {username}")
    elif response == "USER_EXISTS":
        client_logger.warning(f"注册失败：用户 {username} 已存在")
        print(f"\n✗ 注册失败：用户 {username} 已存在")
        sys.exit(0)
    else:
        client_logger.error(f"注册失败：{response}")
        print(f"\n✗ 注册失败：{response}")
        sys.exit(0)

elif choice == "2":
    # 登录
    username = input("\n请输入用户名：")
    password = input("请输入密码：")
    
    client_logger.info(f"用户 {username} 尝试登录")
    
    # 发送登录请求：LOGIN|用户名 | 密码 | 公钥 (可选)
    login_msg = f"LOGIN|{username}|{password}|{public_key.hex() if isinstance(public_key, bytes) else public_key}"
    client.send(login_msg.encode())
    
    response = client.recv(1024).decode()
    
    if response == "LOGIN_SUCCESS":
        client_logger.info(f"用户 {username} 登录成功")
        print(f"\n✓ 登录成功！欢迎 {username}")
        
        # 接收在线用户列表
        users_response = client.recv(4096).decode()
        if users_response.startswith("ONLINE_USERS|"):
            online_users = users_response.split("|")[1].split(",")
            print(f"\n当前在线用户：{', '.join(online_users)}")
    elif response == "USER_NOT_FOUND":
        client_logger.warning(f"登录失败：用户 {username} 不存在")
        print(f"\n✗ 登录失败：用户 {username} 不存在")
        sys.exit(0)
    elif response == "WRONG_PASSWORD":
        client_logger.error(f"登录失败：密码错误")
        print(f"\n✗ 登录失败：密码错误")
        sys.exit(0)
    else:
        client_logger.error(f"登录失败：{response}")
        print(f"\n✗ 登录失败：{response}")
        sys.exit(0)
else:
    print("\n无效的选项")
    sys.exit(0)

client_logger.info(f"用户 {username} 完成身份验证")
print("\n登录成功，公钥已发送给服务器")

# 保存其他用户的公钥 {用户名：公钥}
user_public_keys = {}

# 请求队列：用于主线程向后台线程发送请求
request_queue = Queue()

def get_user_list():
    """获取所有注册用户列表（使用队列机制，避免与后台线程竞争 socket）"""
    result = {'users': []}
    event = threading.Event()
    
    def callback(response):
        print(f"[DEBUG] get_user_list 收到响应：{response[:50] if response else 'None'}...")
        if response.startswith("USER_LIST|"):
            users = response.split("|")[1].split(",")
            result['users'] = [u for u in users if u]
            print(f"[DEBUG] 解析到用户：{result['users']}")
        event.set()
    
    # 将请求放入队列
    print(f"[DEBUG] 发送 GET_USERS 请求到队列")
    request_queue.put(("GET_USERS", callback))
    
    # 等待响应（最多 5 秒）
    print(f"[DEBUG] 等待服务器响应...")
    if event.wait(timeout=5):
        print(f"[DEBUG] 收到响应，返回 {len(result['users'])} 个用户")
        return result['users']
    else:
        print(f"⚠ 获取用户列表超时")
        return []

def get_user_pubkey(target_username):
    """获取指定用户的公钥（使用队列机制）"""
    result = {'pubkey': None}
    event = threading.Event()
    
    def callback(response):
        print(f"[DEBUG] get_user_pubkey 收到响应：{response[:50] if response else 'None'}...")
        if response.startswith("PUBKEY|"):
            parts = response.split("|")
            if len(parts) == 3:
                result['pubkey'] = parts[2]
                print(f"[DEBUG] 解析到公钥：{result['pubkey'][:20]}...")
        event.set()
    
    # 将请求放入队列
    print(f"[DEBUG] 发送 GET_PUBKEY|{target_username} 请求到队列")
    request_queue.put((f"GET_PUBKEY|{target_username}", callback))
    
    # 等待响应（最多 5 秒）
    print(f"[DEBUG] 等待服务器响应...")
    if event.wait(timeout=5):
        print(f"[DEBUG] 收到响应，返回公钥：{'成功' if result['pubkey'] else '失败'}")
        return result['pubkey']
    else:
        print(f"⚠ 获取用户 {target_username} 公钥超时")
        return None

def receive_message():
    buffer = b""  # 用来缓存 TCP 数据（防止粘包）

    while True:
        try:
            # 先检查是否有队列中的请求需要处理（优先级高）
            if not request_queue.empty():
                req, callback = request_queue.get()
                print(f"[DEBUG] 后台线程：处理队列请求 {req}")
                # 添加换行符并发送
                req_with_newline = req + "\n"
                client.send(req_with_newline.encode())
                print(f"[DEBUG] 后台线程：已发送请求 {req_with_newline!r}")
                
                # 等待服务器响应（带超时）
                client.settimeout(5.0)
                try:
                    response = client.recv(4096).decode()
                    print(f"[DEBUG] 后台线程：收到响应 {response[:50]}...")
                    callback(response)
                except socket.timeout:
                    print(f"⚠ 请求 {req} 超时")
                    callback("")
                finally:
                    client.settimeout(None)  # 恢复阻塞模式
                
                continue
            
            # 正常接收服务器推送的消息（设置短超时以便及时响应队列请求）
            client.settimeout(1.0)  # 1 秒超时，快速返回检查队列
            try:
                chunk = client.recv(1024)
                
                if not chunk:
                    break

                buffer += chunk

                # 如果收到一个完整的头部（以 \n 结尾）
                if b"\n" in buffer:

                    header, buffer = buffer.split(b"\n", 1)

                    message = header.decode()

                    # ========= 接收加密的 SM4 密钥 =========
                    if message.startswith("KEY_EXCHANGE|"):
                        parts = message.split("|")
                        sender = parts[1]
                        encrypted_key_hex = parts[2]
                        
                        # 使用自己的 SM2 私钥解密获得 SM4 密钥
                        encrypted_key = bytes.fromhex(encrypted_key_hex)
                        global key
                        key = sm2_decrypt(private_key, encrypted_key)
                        
                        client_logger.info(f"从 {sender} 接收并解密 SM4 会话密钥成功")
                        print(f"✓ 已从 {sender} 接收并解密 SM4 会话密钥")
                        buffer = b""

                    # ========= 接收文件 =========
                    elif message.startswith("FILE_FROM|"):

                        parts = message.split("|")
                        _, sender, filename, filesize, file_hash, signature = parts
                        filesize = int(filesize)

                        print(f"\n收到来自 {sender} 的文件 {filename}")

                        client_logger.info(f"收到来自 {sender} 的文件：{filename}，大小：{filesize} 字节")

                        received_size = len(buffer)

                        encrypted_path = "encrypted_" + filename

                        with open(encrypted_path, "wb") as f:

                            # 先写入已经收到的部分
                            f.write(buffer)

                            # 如果文件还没收完
                            while received_size < filesize:
                                chunk = client.recv(1024)
                                f.write(chunk)
                                received_size += len(chunk)

                        client_logger.info(f"加密文件接收完成：{encrypted_path}")
                        print("加密文件接收完成")

                        # ===== 验证数字签名 =====
                        try:
                            sender_pubkey = user_public_keys.get(sender)
                            if sender_pubkey:
                                verify_signature(sender_pubkey, signature, file_hash)
                                client_logger.info(f"签名验证成功：发送者 {sender} 身份已确认")
                                print("✓ 发送者身份验证成功")
                            else:
                                client_logger.warning(f"未找到发送者 {sender} 的公钥，跳过签名验证")
                                print("⚠ 未找到发送者公钥，跳过签名验证")
                        except Exception as e:
                            client_logger.error(f"签名验证失败：{e}")
                            print(f"✗ 签名验证失败：{e}")

                        # ===== 解密文件 =====
                        decrypted_path = "decrypted_" + filename

                        decrypt_file(encrypted_path, decrypted_path, key)

                        client_logger.info(f"文件已解密：{decrypted_path}")
                        print(f"文件已解密：{decrypted_path}")

                        # ===== 验证文件完整性 =====
                        new_hash = calculate_sm3(decrypted_path)

                        print("发送端 Hash:", file_hash)
                        print("接收端 Hash:", new_hash)

                        if new_hash == file_hash:
                            client_logger.info(f"文件完整性验证成功：{filename}")
                            print("文件完整性验证成功✓")
                        else:
                            client_logger.error(f"文件完整性验证失败！原始：{file_hash}, 计算：{new_hash}")
                            print("警告：文件可能被篡改！")

                        # 清理临时加密文件
                        os.remove(encrypted_path)
                        client_logger.info(f"临时文件已清理：{encrypted_path}")

                        buffer = b""

                    # ========= 普通消息 =========
                    else:
                        print("\n收到消息:", message)
            
            except socket.timeout:
                # 超时是正常的，继续循环检查队列
                continue
                
        except Exception as e:
            print("接收错误:", e)
            break

threading.Thread(target=receive_message, daemon=True).start()


while True:
    print("\n" + "=" * 60)
    print("请选择操作：")
    print("1. 查看注册用户列表")
    print("2. 发送文件")
    print("3. 发送消息")
    print("4. 退出")
    
    command = input("\n请输入选项 (1/2/3/4): ")
    
    if command == "1":
        # 查看用户列表
        users = get_user_list()
        print(f"\n注册用户列表 ({len(users)} 人):")
        for i, user in enumerate(users, 1):
            print(f"  {i}. {user}")
    
    elif command == "2":
        # 发送文件
        target = input("\n输入目标用户名：")
        
        # 获取目标用户的公钥
        target_pubkey = get_user_pubkey(target)
        if not target_pubkey:
            print(f"错误：未找到用户 {target} 或该用户未在线")
            continue
        
        filepath = input("输入文件路径：")

        if not os.path.exists(filepath):
            print("文件不存在")
            continue

        filename = os.path.basename(filepath)
        
        # ===== 计算文件 hash =====
        file_hash = calculate_sm3(filepath)

        client_logger.info(f"计算文件 {filename} 的 SM3 哈希：{file_hash}")
        print("文件 SM3:", file_hash)

        # ===== 生成数字签名 =====
        signature = sign_message(private_key, file_hash)
        client_logger.info(f"生成文件 {filename} 的数字签名")

        # ===== 使用接收方的 SM2 公钥加密 SM4 密钥 =====
        encrypted_key = sm2_encrypt(target_pubkey, key)
        client_logger.info(f"使用 {target} 的公钥加密 SM4 密钥")
        
        # 发送密钥交换请求
        key_header = f"KEY_EXCHANGE|{target}|{encrypted_key.hex()}\n"
        client.send(key_header.encode())
        client_logger.info(f"已发送加密的 SM4 密钥给 {target}")
        print("已发送加密的 SM4 密钥")

        # ===== 加密文件 =====
        encrypted_path = "encrypted_" + filename

        encrypt_file(filepath, encrypted_path, key)
        client_logger.info(f"使用 SM4 加密文件：{encrypted_path}")

        filesize = os.path.getsize(encrypted_path)

        # 发送文件头：FILE|目标 | 文件名 | 大小|hash| 签名
        header = f"FILE|{target}|{filename}|{filesize}|{file_hash}|{signature}\n"
        client.send(header.encode())
        client_logger.info(f"发送文件 {filename} 给 {target}，大小：{filesize} 字节")

        # 发送加密后的文件
        with open(encrypted_path, "rb") as f:
            while True:
                chunk = f.read(1024)
                if not chunk:
                    break
                client.send(chunk)

        client_logger.info(f"加密文件发送完成：{filename}")
        print("加密文件发送完成")

        # 清理临时加密文件
        os.remove(encrypted_path)
        client_logger.info(f"临时文件已清理：{encrypted_path}")

    elif command == "3":
        msg = input("格式 目标用户 | 内容：")
        client.send(("MSG|" + msg).encode())
        client_logger.info(f"发送消息：{msg}")

    elif command == "4":
        print("\n再见！")
        client_logger.info(f"用户 {username} 退出系统")
        client.close()
        sys.exit(0)
    
    else:
        print("无效的选项，请重新输入")
