import socket
import threading
import os
import logging
from datetime import datetime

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
# 保存用户公钥 {用户名：公钥 hex}
user_public_keys = {}
# 保存用户密码 {用户名：密码}
user_passwords = {}
offline_files = {}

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

        # ===== 检查是否有离线文件 =====
        if username in offline_files:
            server_logger.info(f"用户 {username} 有离线文件，开始发送")

            for sender, filename, filepath in offline_files[username]:
                filesize = os.path.getsize(filepath)
                header = f"FILE_FROM|{sender}|{filename}|{filesize}\n"
                conn.send(header.encode())

                with open(filepath, "rb") as f:
                    while True:
                        data = f.read(1024)
                        if not data:
                            break
                        conn.send(data)

            # 发送完删除记录
            offline_files.pop(username)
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
                        server_logger.warning(f"密钥交换失败：目标用户 {target} 不在线")
                        conn.send("目标用户不在线".encode())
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

                        offline_files[target].append(
                            (username, filename, filepath, file_hash, signature)
                        )

                        server_logger.info(f"离线文件已保存：{filename}")
                        conn.send("对方不在线，文件已保存".encode())
                elif message.startswith("MSG|"):
                    _, content = message.split("|", 1)
                    server_logger.info(f"普通消息：{username} - {content}")
                # 处理获取用户列表请求
                if message == "GET_USERS":
                    # 返回在线用户列表
                    users_list = ",".join(clients.keys())
                    conn.send(f"USER_LIST|{users_list}".encode())
                    server_logger.info(f"{username} 请求用户列表")
                    continue
                
                # 处理获取用户公钥请求
                if message.startswith("GET_PUBKEY|"):
                    parts = message.split("|")
                    if len(parts) != 2:
                        server_logger.error(f"获取公钥格式错误：{message}")
                        continue
                        
                    target_user = parts[1]
                    
                    if target_user in user_public_keys:
                        pubkey = user_public_keys[target_user]
                        conn.send(f"PUBKEY|{target_user}|{pubkey}".encode())
                        server_logger.info(f"{username} 获取 {target_user} 的公钥")
                    else:
                        conn.send(f"USER_NOT_FOUND|{target_user}".encode())
                        server_logger.warning(f"{username} 请求不存在的用户：{target_user}")
                    continue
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