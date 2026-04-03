# auth_module/rbac_control.py

"""
基于角色的访问控制（RBAC）模块
"""

# 定义角色及其权限
# 权限说明:
# - send_file: 允许发送文件
# - send_message: 允许发送消息
# - view_all_users: 允许查看所有用户列表
# - manage_users: 允许管理用户（未来功能，如删除、修改）
# - view_audit_logs: 允许查看审计日志
ROLES = {
    "Admin": {
        "permissions": {
            "send_file",
            "send_message",
            "view_all_users",
            "manage_users",
            "view_audit_logs"
        },
        "description": "系统管理员，拥有所有权限。"
    },
    "Staff": {
        "permissions": {
            "send_file",
            "send_message",
            "view_all_users"
        },
        "description": "普通员工，拥有基本的文件和消息收发权限。"
    }
}

def check_permission(role: str, action: str) -> bool:
    """
    检查指定角色是否拥有执行某个操作的权限。

    参数:
        role (str): 用户角色 (例如, 'Admin', 'Staff').
        action (str): 需要检查的权限 (例如, 'send_file').

    返回:
        bool: 如果有权限则返回 True，否则返回 False。
    """
    if role in ROLES and action in ROLES[role]["permissions"]:
        return True
    return False

def get_role_permissions(role: str) -> set:
    """
    获取指定角色的所有权限。

    参数:
        role (str): 用户角色。

    返回:
        set: 该角色的权限集合，如果角色不存在则返回空集合。
    """
    return ROLES.get(role, {}).get("permissions", set())
