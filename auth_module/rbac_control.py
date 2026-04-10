# auth_module/rbac_control.py

"""
基于角色的访问控制（RBAC）模块
"""

# 定义角色及其权限（三级）
# - Admin: 系统管理员
# - Manager: 部门经理
# - Employee: 部门员工
#
# 权限说明:
# - send_file: 允许发送文件
# - send_message: 允许发送消息
# - send_department_message: 允许发送部门群消息
# - send_department_file: 允许发送部门群文件
# - cross_department_communication: 允许跨部门通信
# - view_all_users: 允许查看用户列表
# - manage_users: 允许管理用户（创建、删除、修改）
# - manage_department_users: 允许管理本部门员工账号
# - view_audit_logs: 允许查看审计日志
# - send_broadcast: 允许发送系统公告

# 兼容历史角色与中文角色名
ROLE_ALIASES = {
    "Staff": "Employee",
    "部门员工": "Employee",
    "部门经理": "Manager",
    "管理员": "Admin",
}

ROLES = {
    "Admin": {
        "permissions": {
            "send_file",
            "send_message",
            "send_department_message",
            "send_department_file",
            "cross_department_communication",
            "view_all_users",
            "manage_users",
            "manage_department_users",
            "view_audit_logs",
            "send_broadcast",
        },
        "description": "系统管理员，拥有全部权限。",
    },
    "Manager": {
        "permissions": {
            "send_file",
            "send_message",
            "send_department_message",
            "send_department_file",
            "view_all_users",
            "manage_department_users",
            "send_broadcast",
        },
        "description": "部门经理，拥有本部门协作与公告权限。",
    },
    "Employee": {
        "permissions": {
            "send_file",
            "send_message",
            "send_department_message",
            "send_department_file",
            "view_all_users",
        },
        "description": "部门员工，拥有基础收发与部门协作权限。",
    },
}


def normalize_role(role: str) -> str:
    """将输入角色标准化为 Admin/Manager/Employee。"""
    raw_role = (role or "").strip()
    mapped_role = ROLE_ALIASES.get(raw_role, raw_role)
    if mapped_role in ROLES:
        return mapped_role
    return "Employee"

def check_permission(role: str, action: str) -> bool:
    """
    检查指定角色是否拥有执行某个操作的权限。

    参数:
        role (str): 用户角色 (例如, 'Admin', 'Manager', 'Employee').
        action (str): 需要检查的权限 (例如, 'send_file').

    返回:
        bool: 如果有权限则返回 True，否则返回 False。
    """
    normalized_role = normalize_role(role)
    if normalized_role in ROLES and action in ROLES[normalized_role]["permissions"]:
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
    normalized_role = normalize_role(role)
    return ROLES.get(normalized_role, {}).get("permissions", set())
