import socket
import threading
import os
import sys
import json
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
    if not logger.handlers:
        logger.addHandler(file_handler)
        logger.addHandler(console_handler)
    
    return logger

HOST = '127.0.0.1'
PORT = 5000

# 初始化客户端日志记录器
client_logger = setup_logger('CLIENT', 'client.log', logging.INFO)

# 运行时状态（仅在 main() 中建立连接后使用）
client = None
username = None
private_key, public_key = None, None
key = generate_sm4_key()
client_logger.info("生成新的 SM4 会话密钥")

# 保存其他用户的公钥 {用户名：公钥}
user_public_keys = {}

# 请求队列：用于主线程向后台线程发送请求
request_queue = Queue()


def connect_to_server():
    """连接到服务器。"""
    global client

    try:
        client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        client.connect((HOST, PORT))
        client_logger.info("已连接到服务器")
        return True
    except Exception as e:
        client_logger.error(f"连接服务器失败：{e}")
        print(f"✗ 连接服务器失败：{e}")
        return False


def authenticate_user():
    """处理注册/登录流程。"""
    global username, private_key, public_key

    print("\n" + "=" * 60)
    print("欢迎使用国密安全文件传输系统")
    print("=" * 60)
    print("\n请选择操作：")
    print("1. 注册新用户")
    print("2. 登录已有账户")

    choice = input("\n请输入选项 (1/2): ").strip()

    if choice not in {"1", "2"}:
        print("\n无效的选项")
        return False

    username = input("\n请输入用户名：").strip()
    password = input("请输入密码：").strip()

    if not username or not password:
        print("\n用户名和密码不能为空")
        return False

    private_key, public_key = load_or_create_sm2_keypair(username)
    client_logger.info(f"用户 {username} 尝试{'注册' if choice == '1' else '登录'}")

    password_hash = sm3.sm3_hash(func.bytes_to_list(password.encode()))
    public_key_str = public_key.hex() if isinstance(public_key, bytes) else public_key
    action = "REGISTER" if choice == "1" else "LOGIN"
    auth_msg = f"{action}|{username}|{password_hash}|{public_key_str}"
    client.send(auth_msg.encode())

    # 在发送登录或注册信息后，立即发送公钥
    # 注意：服务器可能需要调整以在正确的时间点处理这个消息
    key_exchange_msg = f"KEY_EXCHANGE|{username}|{public_key_str}"
    client.send(key_exchange_msg.encode())


    response = client.recv(1024).decode()

    if choice == "1":
        role = input("请输入角色 (Admin/Staff): ").strip() or "Staff"
        department = input("请输入部门: ").strip() or "Default"
        action = "REGISTER"
        auth_msg = f"{action}|{username}|{password}|{role}|{department}"
    else:
        action = "LOGIN"
        auth_msg = f"{action}|{username}|{password}"

    client.send(auth_msg.encode())

    response = client.recv(1024).decode()

    if choice == "1":
        if response.startswith("SUCCESS"):
            client_logger.info(f"用户 {username} 注册成功")
            print(f"\n✓ 注册成功！欢迎 {username} (角色: {role}, 部门: {department})")
            return True
        else:
            error_msg = response.split("|")[1] if "|" in response else response
            client_logger.warning(f"注册失败：{error_msg}")
            print(f"\n✗ 注册失败：{error_msg}")
            return False

    if response.startswith("SUCCESS"):
        client_logger.info(f"用户 {username} 登录成功")
        # 登录成功后，服务器会紧接着发送用户列表
        user_list_response = client.recv(4096).decode()
        if user_list_response.startswith("USER_LIST|"):
            users = json.loads(user_list_response.split("|", 1)[1])
            # 更新本地公钥缓存
            for u_info in users:
                user_public_keys[u_info['username']] = u_info['public_key']
            
            online_users = [u['username'] for u in users if u['online']]
            print(f"\n✓ 登录成功！欢迎 {username}")
            print(f"当前在线用户: {', '.join(online_users)}")
        else:
            print(f"\n✓ 登录成功！欢迎 {username} (无法获取用户列表)")

        return True
    else:
        error_msg = response.split("|")[1] if "|" in response else response
        client_logger.error(f"登录失败：{error_msg}")
        print(f"\n✗ 登录失败：{error_msg}")
        return False


def start_message_listener(client_socket):
    """启动消息接收线程并通知服务器开始发送离线内容。"""
    threading.Thread(target=receive_message, daemon=True).start()
    client_socket.send(b"READY\n")


def run_cli_menu():
    """运行命令行菜单。"""
    global client, username, key

    while True:
        print("\n" + "=" * 60)
        print("请选择操作：")
        print("1. 查看注册用户列表")
        print("2. 发送文件")
        print("3. 发送消息")
        print("4. 退出")

        command = input("\n请输入选项 (1/2/3/4): ").strip()

        if command == "1":
            users = get_user_list()
            print(f"\n注册用户列表 ({len(users)} 人):")
            for i, user in enumerate(users, 1):
                print(f"  {i}. {user}")

        elif command == "2":
            targets_input = input("\n输入目标用户名（多个用逗号分隔）：")
            targets = [t.strip() for t in targets_input.split(",") if t.strip()]

            filepath = input("输入文件路径：").strip()
            if not os.path.exists(filepath):
                print("文件不存在")
                continue

            filename = os.path.basename(filepath)
            file_hash = calculate_sm3(filepath)
            client_logger.info(f"计算文件 {filename} 的 SM3 哈希：{file_hash}")
            print("文件 SM3:", file_hash)
            signature = sign_message(private_key, file_hash)
            client_logger.info(f"生成文件 {filename} 的数字签名")

            for target in targets:
                target_pubkey = get_user_pubkey(target)
                if not target_pubkey:
                    print(f"错误：未找到用户 {target}")
                    continue

                encrypted_key = sm2_encrypt(target_pubkey, key)
                key_header = f"KEY_EXCHANGE|{target}|{encrypted_key.hex()}\n"
                client.send(key_header.encode())

                encrypted_path = f"encrypted_{target}_{filename}"
                encrypt_file(filepath, encrypted_path, key)
                filesize = os.path.getsize(encrypted_path)

                header = f"FILE|{target}|{filename}|{filesize}|{file_hash}|{signature}\n"
                client.send(header.encode())

                with open(encrypted_path, "rb") as f:
                    while True:
                        chunk = f.read(1024)
                        if not chunk:
                            break
                        client.send(chunk)

                os.remove(encrypted_path)
                client_logger.info(f"文件 {filename} 已发送给 {target}")
                print(f"✓ 已发送给 {target}")

        elif command == "3":
            targets_input = input("\n输入目标用户名（多个用逗号分隔）：")
            targets = [t.strip() for t in targets_input.split(",") if t.strip()]
            content = input("输入消息内容：")

            for target in targets:
                target_pubkey = get_user_pubkey(target)
                if not target_pubkey:
                    print(f"错误：未找到用户 {target}")
                    continue

                try:
                    encrypted_key = sm2_encrypt(target_pubkey, key)
                    key_header = f"KEY_EXCHANGE|{target}|{encrypted_key.hex()}\n"
                    client.send(key_header.encode())

                    encrypted_content = encrypt_data(content.encode("utf-8"), key)
                    msg_header = f"ENC_MSG|{target}|{encrypted_content.hex()}\n"
                    client.send(msg_header.encode())

                    client_logger.info(f"已向 {target} 发送加密消息")
                    print(f"✓ 消息已发送给 {target}")
                except Exception as e:
                    print(f"✗ 向 {target} 发送消息失败：{e}")

        elif command == "4":
            print("\n再见！")
            client_logger.info(f"用户 {username} 退出系统")
            client.close()
            sys.exit(0)

        else:
            print("无效的选项，请重新输入")

def load_or_create_sm2_keypair(username):
    """按用户名加载或生成 SM2 密钥对，并持久化到本地文件"""
    keys_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"keys_{username}.json")
    if os.path.exists(keys_file):
        with open(keys_file, "r") as f:
            data = json.load(f)
        client_logger.info(f"从文件加载 SM2 密钥对：{keys_file}")
        return data["private_key"], data["public_key"]
    priv, pub = generate_sm2_keypair()
    with open(keys_file, "w") as f:
        json.dump({"private_key": priv, "public_key": pub}, f)
    client_logger.info(f"生成并保存新的 SM2 密钥对：{keys_file}")
    return priv, pub

def get_user_list():
    """获取所有注册用户列表（使用队列机制，避免与后台线程竞争 socket）"""
    result = {'users': []}
    event = threading.Event()
    
    def callback(response):
        if response.startswith("USER_LIST|"):
            users = response.split("|")[1].split(",")
            result['users'] = [u for u in users if u]
        event.set()

    request_queue.put(("GET_USERS", callback))

    if event.wait(timeout=5):
        return result['users']
    else:
        print(f"⚠ 获取用户列表超时")
        return []

def get_user_pubkey(target_username):
    """获取指定用户的公钥（使用队列机制）"""
    result = {'pubkey': None}
    event = threading.Event()
    
    def callback(response):
        if response.startswith("PUBKEY|"):
            parts = response.split("|")
            if len(parts) == 3:
                result['pubkey'] = parts[2]
        event.set()

    request_queue.put((f"GET_PUBKEY|{target_username}", callback))

    if event.wait(timeout=5):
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
                req_with_newline = req + "\n"
                client.send(req_with_newline.encode())
                
                # 等待服务器响应（带超时）
                client.settimeout(5.0)
                try:
                    response = client.recv(4096).decode()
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

                    # ========= 接收加密消息 =========
                    elif message.startswith("ENC_MSG|"):
                        parts = message.split("|")
                        sender = parts[1]
                        encrypted_content_hex = parts[2]

                        try:
                            encrypted_bytes = bytes.fromhex(encrypted_content_hex)
                            decrypted_bytes = decrypt_data(encrypted_bytes, key)
                            text = decrypted_bytes.decode("utf-8")
                            print(f"\n💬 [密] {sender}: {text}")
                            client_logger.info(f"收到来自 {sender} 的加密消息")
                        except Exception as e:
                            print(f"\n💬 [密] 收到来自 {sender} 的加密消息，但解密失败：{e}")
                            client_logger.error(f"解密来自 {sender} 的消息失败：{e}")

                    # ========= 接收普通消息 =========
                    elif message.startswith("MSG|"):
                        parts = message.split("|")
                        sender = parts[1]
                        content = "|".join(parts[2:])
                        print(f"\n💬 {sender}: {content}")

                    # ========= 接收文件 =========
                    elif message.startswith("FILE_FROM|"):

                        parts = message.split("|")
                        _, sender, filename, filesize, file_hash, signature = parts
                        filesize = int(filesize)

                        print(f"\n收到来自 {sender} 的文件 {filename}")

                        client_logger.info(f"收到来自 {sender} 的文件：{filename}，大小：{filesize} 字节")

                        encrypted_path = "encrypted_" + filename
                        received_size = 0

                        with open(encrypted_path, "wb") as f:

                            # 先写入 buffer 中已有的部分（不超过 filesize）
                            if len(buffer) > 0:
                                actual_write = min(len(buffer), filesize)
                                f.write(buffer[:actual_write])
                                buffer = buffer[actual_write:]
                                received_size = actual_write

                            # 继续接收剩余部分（取消超时，防止大文件中断）
                            client.settimeout(None)
                            while received_size < filesize:
                                chunk = client.recv(1024)
                                need = filesize - received_size
                                write_data = chunk[:need]
                                f.write(write_data)
                                received_size += len(write_data)
                                # 多余字节归还 buffer
                                if len(chunk) > need:
                                    buffer = chunk[need:] + buffer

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
                        recv_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "received", username)
                        os.makedirs(recv_dir, exist_ok=True)
                        decrypted_path = os.path.join(recv_dir, filename)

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

                    # ========= 普通消息 =========
                    else:
                        print("\n收到消息:", message)
            
            except socket.timeout:
                # 超时是正常的，继续循环检查队列
                continue
                
        except OSError:
            break

        except Exception as e:
            print("接收错误:", e)
            break


def main():
    """CLI 主入口。"""
    if not connect_to_server():
        sys.exit(1)

    if not authenticate_user():
        if client:
            client.close()
        sys.exit(1)

    client_logger.info(f"用户 {username} 完成身份验证")
    print("\n登录成功，公钥已发送给服务器")

    start_message_listener(client)
    run_cli_menu()


if __name__ == "__main__":
    main()
