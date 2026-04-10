#!/usr/bin/env python3
"""
模拟服务器的初始化和登录过程
"""

import socket
import threading
import sqlite3
import hashlib
import json
from datetime import datetime
import logging

# 配置日志
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

class TestFileServer:
    def __init__(self):
        self.db_path = 'gmfs.db'
        self.conn_db = None
        self.cursor = None
        self.db_lock = threading.RLock()
        self.users = {}
    
    def init_db(self):
        """初始化数据库"""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        cur = conn.cursor()

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL,
                public_key TEXT DEFAULT '',
                role TEXT DEFAULT 'Staff',
                department TEXT DEFAULT 'Default',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
        conn.close()
        logging.info("数据库初始化完成")
    
    def get_db_conn(self):
        """获取数据库连接"""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn
    
    def start(self):
        """启动服务器"""
        self.init_db()
        self.conn_db = self.get_db_conn()
        self.cursor = self.conn_db.cursor()
        logging.info("服务器已初始化")
    
    def test_login(self, username, password):
        """测试登录"""
        # 创建独立连接
        conn_db = self.get_db_conn()
        cursor = conn_db.cursor()
        
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        
        # 使用锁执行查询
        with self.db_lock:
            cursor.execute("SELECT * FROM users WHERE username = ? AND password_hash = ?", (username, password_hash))
            user_data = cursor.fetchone()
        
        conn_db.close()
        
        if user_data:
            logging.info(f"✓ 登录成功: {username}")
            return True
        else:
            logging.warning(f"✗ 登录失败: {username}")
            return False

# 测试
if __name__ == "__main__":
    server = TestFileServer()
    server.start()
    
    # 测试管理员登录
    result = server.test_login('admin', 'Admin@123')
    if result:
        print("\n✓ 测试通过")
    else:
        print("\n✗ 测试失败")
