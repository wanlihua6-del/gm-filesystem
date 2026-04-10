#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PyQt6 客户端入口
"""
import sys
import os
import ctypes
from PyQt6.QtWidgets import QApplication, QMessageBox, QFileDialog
from PyQt6.QtCore import QTimer, QObject, pyqtSignal, Qt

# 添加项目根目录到 Python 路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from client.pyqt_gui.login_dialog import LoginDialog
from client.pyqt_gui.main_window import MainWindow
from client.client_logic import ClientLogic


class UIUpdateBridge(QObject):
    """将非 UI 线程事件安全投递到 Qt 主线程。"""
    ui_event = pyqtSignal(str, object)


class QtClientApp:
    def __init__(self):
        self.app = QApplication(sys.argv)
        self._show_dragdrop_privilege_hint_if_needed()
        self.ui_bridge = UIUpdateBridge()
        self.ui_bridge.ui_event.connect(
            self.handle_ui_update,
            Qt.ConnectionType.QueuedConnection,
        )
        self.client_logic = None
        self.main_window = None
        self.login_dialog = None
        self.pending_register_credentials = None
        self.auto_login_after_register = True
        self.offline_files_cache = []
        self.department_group_prefix = "[部门群] "
        self.user_list_cache = []
        self.show_online_only = False
        self.department_options_cache = []
        self.info_refresh_timer = QTimer()
        self.info_refresh_timer.setInterval(8000)
        self.info_refresh_timer.timeout.connect(self.refresh_runtime_info)

    def _show_dragdrop_privilege_hint_if_needed(self):
        """提示 Windows 管理员权限会拦截从桌面拖拽文件。"""
        if os.name != "nt":
            return
        try:
            if bool(ctypes.windll.shell32.IsUserAnAdmin()):
                QMessageBox.information(
                    None,
                    "拖拽提示",
                    "当前客户端为管理员权限运行，Windows 会阻止从桌面拖拽文件。\n"
                    "请使用 start_client.bat 或 start_all.bat 重新启动客户端。",
                )
        except Exception:
            pass

    def start(self):
        self.show_login()
        sys.exit(self.app.exec())

    def show_login(self):
        self.login_dialog = LoginDialog()
        self.login_dialog.login_requested.connect(self.handle_login)
        self.login_dialog.register_requested.connect(self.handle_register)
        self._refresh_register_departments()
        self.login_dialog.show()

    def _refresh_register_departments(self):
        """刷新登录/注册窗口可选部门。"""
        try:
            temp_logic = ClientLogic(log_callback=self.log_message)
            ok, departments = temp_logic.fetch_departments_for_register()
            if ok:
                self.department_options_cache = departments
                if self.login_dialog:
                    self.login_dialog.set_available_departments(departments)
            else:
                self.department_options_cache = []
                if self.login_dialog:
                    self.login_dialog.set_available_departments([])
        except Exception as e:
            self.log_message(f"刷新可选部门失败: {e}")
            self.department_options_cache = []
            if self.login_dialog:
                self.login_dialog.set_available_departments([])

    def refresh_runtime_info(self):
        """刷新主界面运行信息（用户列表/部门列表）。"""
        if not self.client_logic or not self.client_logic.client:
            return
        try:
            self.client_logic.get_user_list()
            self.client_logic.get_departments()
            current_role = self._normalize_role(self.client_logic.user_info.get("role", "Employee"))
            if current_role == "Admin":
                self.client_logic.get_all_users_for_admin()
                self.client_logic.get_audit_logs()
                self.client_logic.get_scheduled_tasks()
        except Exception as e:
            self.log_message(f"刷新信息失败: {e}")

    def request_audit_logs(self):
        """管理员主动拉取审计日志。"""
        if not self.client_logic:
            return
        self.client_logic.get_audit_logs()

    def request_admin_user_list(self):
        """管理员主动拉取全量用户列表。"""
        if not self.client_logic:
            return
        self.client_logic.get_all_users_for_admin()

    def request_scheduled_tasks(self):
        """管理员主动拉取定时任务列表。"""
        if not self.client_logic:
            return
        self.client_logic.get_scheduled_tasks()

    def create_scheduled_task(self, targets_text, file_hash, execute_time):
        """管理员创建定时任务。"""
        if not self.client_logic:
            QMessageBox.warning(self.main_window, "创建失败", "当前未连接服务器")
            return

        targets = [item.strip() for item in str(targets_text or "").split(",") if item.strip()]
        if not targets:
            QMessageBox.warning(self.main_window, "输入错误", "请至少填写一个目标用户")
            return

        try:
            sent = self.client_logic.schedule_task(targets, file_hash, execute_time)
        except Exception as e:
            QMessageBox.warning(self.main_window, "创建失败", f"定时任务创建失败: {e}")
            return

        if not sent:
            QMessageBox.warning(self.main_window, "创建失败", "定时任务请求未发送")

    def handle_login(self, username, password):
        # 创建 ClientLogic 实例（复用现有业务逻辑）
        try:
            # 修改：正确初始化 ClientLogic 并调用 login 方法
            self.client_logic = ClientLogic(
                log_callback=self.log_message,
                ui_update_callback=self._dispatch_ui_update,
            )
            self.client_logic.login(username, password)
            
            # 登录成功后显示主窗口（在 login_success 回调中处理）
        except Exception as e:
            QMessageBox.critical(self.login_dialog, "登录失败", f"登录错误: {str(e)}")

    def handle_register(self, username, password, role, department):
        """处理注册请求"""
        try:
            if not department:
                QMessageBox.warning(self.login_dialog, "注册失败", "请选择部门")
                return
            if self.auto_login_after_register:
                self.pending_register_credentials = (username, password)
            self.client_logic = ClientLogic(
                log_callback=self.log_message,
                ui_update_callback=self._dispatch_ui_update,
            )
            self.client_logic.register(username, password, role, department)
        except Exception as e:
            self.pending_register_credentials = None
            QMessageBox.critical(self.login_dialog, "注册失败", f"注册错误: {str(e)}")

    def _dispatch_ui_update(self, event_type, data=None):
        """确保 UI 更新总在主线程执行。"""
        self.ui_bridge.ui_event.emit(str(event_type), data)

    def log_message(self, msg):
        """处理日志消息"""
        print(msg)

    def send_broadcast(self, content):
        """发送系统公告"""
        if self.client_logic:
            try:
                self.client_logic.send_broadcast(content)
            except Exception as e:
                QMessageBox.warning(self.main_window, "发送失败", f"公告发送失败: {str(e)}")

    def search_files(self, keyword):
        """搜索文件"""
        if self.client_logic:
            self.client_logic.search_files(keyword)

    def _department_group_label(self, department):
        return f"{self.department_group_prefix}{department}"

    def _normalize_role(self, role):
        role_map = {
            "Admin": "Admin",
            "Manager": "Manager",
            "Employee": "Employee",
            "Staff": "Employee",
            "管理员": "Admin",
            "部门经理": "Manager",
            "部门员工": "Employee",
        }
        return role_map.get((role or "").strip(), "Employee")

    def _normalize_department(self, department):
        normalized_department = (department or "").strip()
        return normalized_department or "Default"

    def _parse_department_group(self, receiver):
        if not isinstance(receiver, str):
            return None
        if not receiver.startswith(self.department_group_prefix):
            return None
        department = receiver[len(self.department_group_prefix):].strip()
        return department or None

    def _render_contacts(self, users):
        """渲染联系人列表（部门群 + 用户）。"""
        if not self.main_window:
            return

        self.main_window.clear_contacts()
        current_user = self.client_logic.user_info.get('username')
        current_department = self._normalize_department(
            self.client_logic.user_info.get('department', 'Default')
        )
        current_role = self._normalize_role(self.client_logic.user_info.get('role', 'Employee'))

        department_map = {}
        for user in users:
            username = user.get("username")
            if not username:
                continue

            department = self._normalize_department(user.get("department"))
            department_map.setdefault(department, []).append(
                {
                    "username": username,
                    "role": self._normalize_role(user.get("role")),
                    "online": bool(user.get("online")),
                }
            )

        if current_role == "Admin":
            visible_departments = sorted(department_map.keys())
        else:
            visible_departments = [current_department]
            department_map.setdefault(current_department, [])

        for department in visible_departments:
            members = [
                u for u in department_map.get(department, [])
                if u.get("username") and u.get("username") != current_user
            ]
            members.sort(key=lambda item: (not item["online"], item["username"].lower()))

            visible_members = members
            if self.show_online_only:
                visible_members = [u for u in members if u["online"]]

            if self.show_online_only and not visible_members:
                continue

            online_count = sum(1 for u in visible_members if u["online"])
            total_count = len(visible_members)
            self.main_window.add_department_group(department, online_count, total_count)

            for member in visible_members:
                self.main_window.add_department_user(
                    department,
                    member["username"],
                    member["role"],
                    member["online"],
                )

        self.main_window.apply_contact_filter()

    def handle_online_filter_toggle(self, checked):
        self.show_online_only = bool(checked)
        if self.user_list_cache:
            self._render_contacts(self.user_list_cache)

    def open_offline_files(self):
        """手动刷新离线文件列表。"""
        if self.client_logic:
            self.client_logic.get_offline_files_list()

    def download_selected_offline_files(self, file_ids):
        """下载右侧收件箱中选中的离线文件。"""
        if not self.main_window or not self.client_logic:
            return

        normalized_ids = []
        for file_id in file_ids or []:
            try:
                normalized_ids.append(int(file_id))
            except (TypeError, ValueError):
                continue

        if not normalized_ids:
            QMessageBox.information(self.main_window, "收件箱", "请选择至少一个可下载文件。")
            return

        default_dir = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "client",
            "received",
            self.main_window.username,
        )
        os.makedirs(default_dir, exist_ok=True)
        save_dir = QFileDialog.getExistingDirectory(
            self.main_window,
            "选择下载目录",
            default_dir,
        )
        if not save_dir:
            return

        file_meta_by_id = {}
        for info in self.offline_files_cache:
            try:
                file_meta_by_id[int(info.get("id"))] = info
            except (TypeError, ValueError):
                continue

        planned_downloads = []
        used_names = set()
        for file_id in normalized_ids:
            info = file_meta_by_id.get(file_id, {})
            raw_name = os.path.basename(str(info.get("filename") or f"download_{file_id}"))
            if not raw_name:
                raw_name = f"download_{file_id}"

            name, ext = os.path.splitext(raw_name)
            candidate_name = raw_name
            suffix = 1
            while candidate_name in used_names or os.path.exists(os.path.join(save_dir, candidate_name)):
                candidate_name = f"{name}_{suffix}{ext}"
                suffix += 1

            used_names.add(candidate_name)
            planned_downloads.append((file_id, os.path.join(save_dir, candidate_name)))

        if not planned_downloads:
            QMessageBox.information(self.main_window, "收件箱", "没有可下载的有效文件。")
            return

        for file_id, save_path in planned_downloads:
            self.client_logic.download_file(file_id, save_path)

        QMessageBox.information(
            self.main_window,
            "下载已提交",
            f"已提交 {len(planned_downloads)} 个文件下载请求。\n保存目录: {save_dir}"
        )

    def handle_ui_update(self, event_type, data=None):
        """处理UI更新事件"""
        if event_type == "login_success":
            # 从 client_logic 获取用户名
            username = self.client_logic.user_info.get('username', 'Unknown')
            self.show_main_window(username)
        elif event_type == "login_fail":
            QMessageBox.warning(self.login_dialog, "登录失败", str(data or "用户名或密码错误"))
        elif event_type == "register_success":
            register_ok_text = str(data or "注册成功")
            if self.auto_login_after_register and self.pending_register_credentials:
                username, password = self.pending_register_credentials
                self.pending_register_credentials = None
                QMessageBox.information(self.login_dialog, "注册成功", f"{register_ok_text}\n正在自动登录...")
                self.handle_login(username, password)
            else:
                QMessageBox.information(self.login_dialog, "注册成功", f"{register_ok_text}\n请直接登录")
        elif event_type == "register_fail":
            self.pending_register_credentials = None
            QMessageBox.warning(self.login_dialog, "注册失败", str(data or "注册失败"))
        elif event_type == "create_user_success":
            QMessageBox.information(self.main_window, "创建成功", str(data or "用户创建成功"))
            if self.client_logic:
                self.client_logic.get_user_list()
        elif event_type == "create_user_fail":
            QMessageBox.warning(self.main_window, "创建失败", str(data or "创建用户失败"))
        elif event_type == "create_department_success":
            QMessageBox.information(self.main_window, "创建成功", str(data or "部门创建成功"))
            if self.client_logic:
                self.client_logic.get_departments()
        elif event_type == "create_department_fail":
            QMessageBox.warning(self.main_window, "创建失败", str(data or "创建部门失败"))
        elif event_type == "departments_list" and isinstance(data, list):
            self.department_options_cache = [str(item).strip() for item in data if str(item).strip()]
            if self.login_dialog:
                self.login_dialog.set_available_departments(self.department_options_cache)
            if self.main_window:
                self.main_window.set_available_departments(self.department_options_cache)
        elif event_type == "admin_user_list" and isinstance(data, list):
            if self.main_window:
                self.main_window.set_admin_user_list(data)
        elif event_type == "admin_audit_logs" and isinstance(data, list):
            if self.main_window:
                self.main_window.set_audit_logs(data)
        elif event_type == "schedule_success":
            task_id = str(data or "")
            if self.main_window:
                self.main_window.clear_scheduled_task_inputs()
                QMessageBox.information(
                    self.main_window,
                    "创建成功",
                    f"定时任务已创建，任务ID: {task_id or 'unknown'}",
                )
            self.request_scheduled_tasks()
        elif event_type == "scheduled_tasks_list" and isinstance(data, list):
            if self.main_window:
                self.main_window.set_scheduled_tasks(data)
        elif event_type == "user_list" and isinstance(data, list):
            self.user_list_cache = data
            self._render_contacts(data)
            if self.main_window:
                valid_users = [u for u in data if isinstance(u, dict) and u.get("username")]
                online_count = sum(1 for u in valid_users if bool(u.get("online")))
                self.main_window.update_runtime_status(online_count, len(valid_users))
        elif event_type == "new_message" and isinstance(data, dict):
            sender = data.get("sender")
            content = data.get("message")
            if self.main_window:
                sender_text = str(sender or "unknown")
                content_text = str(content or "")
                self.main_window.add_message(
                    sender_text,
                    content_text,
                    is_self=False,
                    receiver=self.main_window.username,
                    message_type="文本消息",
                )
                if sender_text != self.main_window.current_receiver:
                    self.main_window.mark_unread(sender_text)
        elif event_type == "broadcast_message" and isinstance(data, dict):
            sender = data.get("sender")
            content = data.get("content")
            if self.main_window:
                try:
                    self.main_window.add_broadcast_message(sender, content)
                except Exception as e:
                    self.log_message(f"公告渲染失败: {e}")
        elif event_type == "scheduled_file" and isinstance(data, dict):
            sender = data.get("sender")
            filename = data.get("filename")
            if self.main_window:
                sender_text = str(sender or "unknown")
                self.main_window.add_message(
                    sender_text,
                    f"[定时文件] {filename}",
                    is_self=False,
                    receiver=self.main_window.username,
                    message_type="定时文件",
                )
                if sender_text != self.main_window.current_receiver:
                    self.main_window.mark_unread(sender_text)
                QMessageBox.information(
                    self.main_window,
                    "定时文件接收",
                    f"已接收来自 {sender_text} 的定时文件: {filename}"
                )
        elif event_type == "offline_files_list" and isinstance(data, list):
            self.offline_files_cache = [f for f in data if f.get("id") is not None]
            if self.main_window:
                self.main_window.set_offline_files(self.offline_files_cache)
        elif event_type == "search_results" and isinstance(data, list):
            # 显示搜索结果
            if self.main_window:
                results_text = "🔍 搜索结果:\n"
                if data:
                    for result in data:
                        tags_str = ", ".join(result.get("tags", []))
                        results_text += f"- {result['filename']} (标签: {tags_str})\n"
                else:
                    results_text += "未找到匹配的文件。"
                
                # 在消息区域显示搜索结果
                html = f'<div style="background-color: #f9f9f9; padding: 8px; margin: 5px 0; border-radius: 4px;">{results_text.replace(chr(10), "<br>")}</div>'
                cursor = self.main_window.message_display.textCursor()
                cursor.movePosition(cursor.MoveOperation.Start)
                cursor.insertHtml(html)
                cursor.insertBlock()
        elif event_type == "file_received" and isinstance(data, dict):
            sender = data.get("sender", "unknown")
            filename = data.get("filename", "unknown")
            saved_path = data.get("saved_path")
            if self.main_window:
                sender_text = str(sender or "unknown")
                self.main_window.add_message(
                    sender_text,
                    f"收到文件: {filename}",
                    is_self=False,
                    receiver=self.main_window.username,
                    message_type="文件接收",
                )
                if sender_text != self.main_window.current_receiver:
                    self.main_window.mark_unread(sender_text)

                info_text = f"已接收来自 {sender_text} 的文件: {filename}"
                if saved_path:
                    info_text += f"\n保存路径: {saved_path}"
                self.log_message(info_text)
                if self.client_logic:
                    self.client_logic.get_offline_files_list()

    def show_main_window(self, username):
        self.main_window = MainWindow(username)
        self.main_window.send_message_requested.connect(self.send_message)
        self.main_window.send_file_requested.connect(self.send_file)
        self.main_window.offline_files_requested.connect(self.open_offline_files)
        self.main_window.offline_files_download_requested.connect(self.download_selected_offline_files)
        self.main_window.create_department_requested.connect(self.create_department)
        self.main_window.refresh_info_requested.connect(self.refresh_runtime_info)
        self.main_window.create_user_requested.connect(self.create_user)
        self.main_window.online_filter_toggled.connect(self.handle_online_filter_toggle)
        self.main_window.audit_logs_requested.connect(self.request_audit_logs)
        self.main_window.admin_user_list_requested.connect(self.request_admin_user_list)
        self.main_window.scheduled_tasks_requested.connect(self.request_scheduled_tasks)
        self.main_window.scheduled_task_create_requested.connect(self.create_scheduled_task)
        self.main_window.send_broadcast_requested.connect(self.send_broadcast)
        self.main_window.search_files_requested.connect(self.search_files)
        self.main_window.logout_requested.connect(self.logout)
        
        # 设置用户角色（从 client_logic 获取）
        role = self._normalize_role(self.client_logic.user_info.get('role', 'Employee'))
        department = self._normalize_department(self.client_logic.user_info.get('department', 'Default'))
        self.main_window.set_user_role(role)
        self.main_window.set_user_department(department)
        self.main_window.set_available_departments(self.department_options_cache)
        self.main_window.update_runtime_status(0, 0)
        if role == "Admin":
            self.request_admin_user_list()
            self.request_audit_logs()
            self.request_scheduled_tasks()
        
        self.main_window.show()
        if self.login_dialog:
            self.login_dialog.close()
        self.refresh_runtime_info()
        self.open_offline_files()
        self.info_refresh_timer.start()

    def send_message(self, receiver, content):
        if self.client_logic:
            department = self._parse_department_group(receiver)
            if department:
                self.client_logic.send_department_message(department, content)
                self.main_window.add_message(
                    self.main_window.username,
                    content,
                    is_self=True,
                    receiver=f"[部门群] {department}",
                    message_type="部门消息",
                )
            else:
                self.client_logic.send_message(receiver, content)
                self.main_window.add_message(
                    self.main_window.username,
                    content,
                    is_self=True,
                    receiver=receiver,
                    message_type="文本消息",
                )

    def send_file(self, receiver, file_path):
        if self.client_logic:
            filename = os.path.basename(file_path)
            department = self._parse_department_group(receiver)
            if department:
                self.client_logic.send_file_to_department(department, file_path)
                self.main_window.add_message(
                    self.main_window.username,
                    f"发送文件: {filename}",
                    is_self=True,
                    receiver=f"[部门群] {department}",
                    message_type="部门文件",
                )
            else:
                self.client_logic.send_file(receiver, file_path)
                self.main_window.add_message(
                    self.main_window.username,
                    f"发送文件: {filename}",
                    is_self=True,
                    receiver=receiver,
                    message_type="文件发送",
                )

    def create_user(self, username, password, role, department):
        """管理员/经理创建新用户，走已登录会话，由服务端强制校验权限。"""
        try:
            if not self.client_logic:
                QMessageBox.warning(self.main_window, "创建失败", "当前未连接服务器")
                return
            sent = self.client_logic.create_user(username, password, role, department)
            if not sent:
                QMessageBox.warning(self.main_window, "创建失败", "创建请求未发送")
        except Exception as e:
            QMessageBox.warning(self.main_window, "创建失败", f"创建用户失败: {str(e)}")

    def create_department(self, department_name):
        """管理员创建部门。"""
        try:
            if not self.client_logic:
                QMessageBox.warning(self.main_window, "创建失败", "当前未连接服务器")
                return
            sent = self.client_logic.create_department(department_name)
            if not sent:
                QMessageBox.warning(self.main_window, "创建失败", "创建部门请求未发送")
        except Exception as e:
            QMessageBox.warning(self.main_window, "创建失败", f"创建部门失败: {str(e)}")

    def on_message_received(self, sender, content):
        if self.main_window and sender == self.main_window.current_receiver:
            self.main_window.add_message(
                sender,
                content,
                is_self=False,
                receiver=self.main_window.username,
                message_type="文本消息",
            )

    def on_file_received(self, sender, file_info):
        if self.main_window and sender == self.main_window.current_receiver:
            self.main_window.add_message(
                sender, 
                f"收到文件: {file_info.get('filename', 'unknown')}", 
                is_self=False,
                receiver=self.main_window.username,
                message_type="文件接收",
            )
            # 显示保存提示
            QMessageBox.information(
                self.main_window, 
                "文件接收", 
                f"已接收来自 {sender} 的文件: {file_info.get('filename', 'unknown')}"
            )

    def on_error(self, error_msg):
        QMessageBox.warning(self.main_window or self.login_dialog, "错误", error_msg)

    def logout(self):
        self.info_refresh_timer.stop()
        if self.client_logic:
            self.client_logic.disconnect()
        if self.main_window:
            self.main_window.close()
        self.show_login()


if __name__ == "__main__":
    app = QtClientApp()
    app.start()