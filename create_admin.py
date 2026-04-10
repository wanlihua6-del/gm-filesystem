#!/usr/bin/env python3
"""
创建管理员账户脚本
用于在系统中添加具有最大权限的管理员账户
"""

import sqlite3
import hashlib
import os
import sys

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def create_admin_user(db_path='gmfs.db', username='admin', password='Admin@123', department='System'):
    """
    创建管理员用户
    
    参数:
        db_path: 数据库文件路径
        username: 管理员用户名
        password: 管理员密码
        department: 部门名称
    
    返回:
        True 表示成功，False 表示失败
    """
    try:
        # 连接数据库
        conn = sqlite3.connect(db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 检查用户是否已存在
        cursor.execute("SELECT username FROM users WHERE username = ?", (username,))
        if cursor.fetchone():
            print(f"✗ 失败：用户 '{username}' 已经存在！")
            conn.close()
            return False
        
        # 计算密码哈希值
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        
        # 插入管理员用户
        cursor.execute(
            """
            INSERT INTO users (username, password_hash, role, department) 
            VALUES (?, ?, ?, ?)
            """,
            (username, password_hash, 'Admin', department)
        )
        conn.commit()
        
        print("✓ 管理员账户创建成功！")
        print(f"  用户名: {username}")
        print(f"  密码: {password}")
        print(f"  角色: Admin")
        print(f"  部门: {department}")
        print(f"  权限: 拥有所有系统权限（发送文件、发送消息、查看用户、管理用户、查看审计日志）")
        
        conn.close()
        return True
        
    except sqlite3.OperationalError as e:
        print(f"✗ 数据库错误: {e}")
        print("  请确保服务器已启动并初始化了数据库")
        return False
    except Exception as e:
        print(f"✗ 出错: {e}")
        return False


def list_all_users(db_path='gmfs.db'):
    """
    列出所有用户信息
    
    参数:
        db_path: 数据库文件路径
    """
    try:
        conn = sqlite3.connect(db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT username, role, department, created_at FROM users")
        users = cursor.fetchall()
        
        if not users:
            print("✗ 还没有用户")
        else:
            print("\n========== 用户列表 ==========")
            for user in users:
                print(f"用户名: {user['username']}")
                print(f"  角色: {user['role']}")
                print(f"  部门: {user['department']}")
                print(f"  创建时间: {user['created_at']}")
                print("-" * 30)
        
        conn.close()
        
    except Exception as e:
        print(f"✗ 出错: {e}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        if sys.argv[1] == "list":
            # 列出所有用户
            list_all_users()
        elif sys.argv[1] == "create":
            # 创建管理员
            username = sys.argv[2] if len(sys.argv) > 2 else 'admin'
            password = sys.argv[3] if len(sys.argv) > 3 else 'Admin@123'
            department = sys.argv[4] if len(sys.argv) > 4 else 'System'
            create_admin_user(username=username, password=password, department=department)
        else:
            print("用法: python create_admin.py [create|list] [username] [password] [department]")
    else:
        # 默认创建管理员
        print("正在创建默认管理员账户...")
        create_admin_user()
        print("\n" + "="*50)
        list_all_users()
