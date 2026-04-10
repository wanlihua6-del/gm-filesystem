import sys
import os
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QMessageBox, QApplication, QInputDialog
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QIcon


class LoginDialog(QDialog):
    login_requested = pyqtSignal(str, str)  # username, password
    register_requested = pyqtSignal(str, str, str, str)  # username, password, role, department

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("安全文件系统 - 登录")
        self.setFixedSize(460, 280)
        self.available_departments = []
        
        # 设置窗口图标（可选）
        # if hasattr(sys, '_MEIPASS'):
        #     icon_path = os.path.join(sys._MEIPASS, 'icon.png')
        # else:
        #     icon_path = 'icon.png'
        # if os.path.exists(icon_path):
        #     self.setWindowIcon(QIcon(icon_path))
        
        self.setup_ui()
        self.apply_theme()

    def setup_ui(self):
        layout = QVBoxLayout()
        layout.setSpacing(16)
        layout.setContentsMargins(24, 22, 24, 22)

        # 标题
        title_label = QLabel("用户登录")
        title_label.setStyleSheet("font-size: 21px; font-weight: bold;")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)

        # 用户名
        user_layout = QHBoxLayout()
        user_label = QLabel("用户名:")
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("请输入用户名")
        self.username_input.setMinimumHeight(42)
        self.username_input.setClearButtonEnabled(True)
        user_layout.addWidget(user_label)
        user_layout.addWidget(self.username_input)
        layout.addLayout(user_layout)

        # 密码
        pass_layout = QHBoxLayout()
        pass_label = QLabel("密  码:")
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("请输入密码")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setMinimumHeight(42)
        self.password_input.setClearButtonEnabled(True)
        pass_layout.addWidget(pass_label)
        pass_layout.addWidget(self.password_input)
        layout.addLayout(pass_layout)

        # 按钮
        button_layout = QHBoxLayout()
        self.login_btn = QPushButton("登录")
        self.register_btn = QPushButton("注册")
        self.refresh_dept_btn = QPushButton("刷新部门")
        self.cancel_btn = QPushButton("取消")
        for btn in (self.login_btn, self.register_btn, self.refresh_dept_btn, self.cancel_btn):
            btn.setMinimumHeight(38)
        button_layout.addStretch()
        button_layout.addWidget(self.login_btn)
        button_layout.addWidget(self.register_btn)
        button_layout.addWidget(self.refresh_dept_btn)
        button_layout.addWidget(self.cancel_btn)
        layout.addLayout(button_layout)

        self.setLayout(layout)

        # 连接信号
        self.login_btn.clicked.connect(self.on_login)
        self.register_btn.clicked.connect(self.on_register)
        self.refresh_dept_btn.clicked.connect(self.on_refresh_departments)
        self.cancel_btn.clicked.connect(self.reject)
        self.password_input.returnPressed.connect(self.on_login)

    def _get_basic_credentials(self):
        username = self.username_input.text().strip()
        password = self.password_input.text()
        if not username or not password:
            QMessageBox.warning(self, "输入错误", "用户名和密码不能为空！")
            return None, None
        return username, password

    def on_login(self):
        username, password = self._get_basic_credentials()
        if not username:
            return
        self.login_requested.emit(username, password)

    def on_register(self):
        username, password = self._get_basic_credentials()
        if not username:
            return

        self._refresh_departments_from_server()

        QMessageBox.information(
            self,
            "注册说明",
            "自助注册默认创建为“部门员工”。\n管理员和部门经理请由已登录管理账号创建。",
        )
        role = "Employee"

        if not self.available_departments:
            QMessageBox.warning(
                self,
                "暂无可选部门",
                "当前没有可选部门，请联系管理员先创建部门，并点击“刷新部门”。",
            )
            return

        department, ok = QInputDialog.getItem(
            self,
            "选择部门",
            "部门:",
            self.available_departments,
            0,
            False,
        )
        if not ok:
            return

        department = (department or "").strip()
        self.register_requested.emit(username, password, role, department)

    def _refresh_departments_from_server(self):
        """临时连接服务端刷新可选部门。"""
        try:
            from client.client_logic import ClientLogic

            temp_logic = ClientLogic(log_callback=lambda _msg: None)
            ok, departments = temp_logic.fetch_departments_for_register()
            if ok:
                self.set_available_departments(departments)
                return True
            return False
        except Exception:
            return False

    def on_refresh_departments(self):
        if self._refresh_departments_from_server():
            QMessageBox.information(
                self,
                "刷新成功",
                f"已加载 {len(self.available_departments)} 个部门。",
            )
        else:
            QMessageBox.warning(
                self,
                "刷新失败",
                "无法从服务端获取部门列表，请确认服务端已重启并正在运行。",
            )

    def set_available_departments(self, departments):
        normalized_departments = []
        for department in departments or []:
            normalized_department = str(department).strip()
            if normalized_department and normalized_department not in normalized_departments:
                normalized_departments.append(normalized_department)
        self.available_departments = normalized_departments

    def apply_theme(self):
        """根据系统主题应用深色/浅色样式"""
        try:
            import darkdetect
            is_dark = darkdetect.isDark()
        except ImportError:
            # 如果未安装 darkdetect，默认浅色
            is_dark = False
        
        if is_dark:
            self.setStyleSheet("""
                QDialog {
                    background-color: #2d2d2d;
                    color: white;
                }
                QLabel {
                    color: white;
                }
                QLineEdit {
                    background-color: #3c3c3c;
                    color: white;
                    border: 1px solid #555;
                    padding: 10px 12px;
                    border-radius: 3px;
                    font-size: 14px;
                }
                QPushButton {
                    background-color: #4a86e8;
                    color: white;
                    border: none;
                    padding: 8px 14px;
                    border-radius: 4px;
                    font-size: 14px;
                }
                QPushButton:hover {
                    background-color: #3a76d8;
                }
            """)
        else:
            self.setStyleSheet("""
                QDialog {
                    background-color: #f0f0f0;
                    color: black;
                }
                QLabel {
                    color: black;
                }
                QLineEdit {
                    background-color: white;
                    color: black;
                    border: 1px solid #ccc;
                    padding: 10px 12px;
                    border-radius: 3px;
                    font-size: 14px;
                }
                QPushButton {
                    background-color: #4a86e8;
                    color: white;
                    border: none;
                    padding: 8px 14px;
                    border-radius: 4px;
                    font-size: 14px;
                }
                QPushButton:hover {
                    background-color: #3a76d8;
                }
            """)