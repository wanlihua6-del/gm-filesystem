# run_server.py
import configparser
import sys
import os

# 将项目根目录添加到 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from server.server import FileServer

def main():
    # 读取配置文件
    config = configparser.ConfigParser()
    # 确保路径正确，相对于此脚本
    config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.ini')
    config.read(config_path, encoding='utf-8')
    
    server_host = config.get('server', 'host', fallback='127.0.0.1')
    server_port = config.getint('server', 'port', fallback=12345)

    # 启动服务器
    file_server = FileServer(host=server_host, port=server_port)
    file_server.start()

if __name__ == "__main__":
    main()
