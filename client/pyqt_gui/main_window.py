import os
import html
from datetime import datetime
import ctypes
from PyQt6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QAbstractItemView,
    QFrame,
    QListWidget,
    QListWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QTextEdit,
    QLineEdit,
    QPushButton,
    QFileDialog,
    QMessageBox,
    QLabel,
    QSplitter,
    QInputDialog,
    QCheckBox,
)
from PyQt6.QtCore import Qt, pyqtSignal, QEvent
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QBrush, QColor


class DragDropBox(QTextEdit):
    files_dropped = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.viewport().installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched is self.viewport():
            if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
                if event.mimeData().hasUrls():
                    event.acceptProposedAction()
                else:
                    event.ignore()
                return True
            if event.type() == QEvent.Type.Drop:
                if event.mimeData().hasUrls():
                    files = [url.toLocalFile() for url in event.mimeData().urls()]
                    self.files_dropped.emit(files)
                    event.acceptProposedAction()
                else:
                    event.ignore()
                return True
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        if not event.mimeData().hasUrls():
            event.ignore()
            return

        files = [url.toLocalFile() for url in event.mimeData().urls()]
        self.files_dropped.emit(files)
        event.acceptProposedAction()


class MainWindow(QMainWindow):
    send_message_requested = pyqtSignal(str, str)  # receiver, content
    send_file_requested = pyqtSignal(str, str)    # receiver, file_path
    offline_files_requested = pyqtSignal()        # request offline files list
    offline_files_download_requested = pyqtSignal(list)  # selected offline file ids
    send_broadcast_requested = pyqtSignal(str)    # broadcast_content
    search_files_requested = pyqtSignal(str)      # search_keyword
    create_user_requested = pyqtSignal(str, str, str, str)  # username, password, role, department
    create_department_requested = pyqtSignal(str)
    refresh_info_requested = pyqtSignal()
    online_filter_toggled = pyqtSignal(bool)
    audit_logs_requested = pyqtSignal()
    admin_user_list_requested = pyqtSignal()
    scheduled_task_create_requested = pyqtSignal(str, str, str)  # targets, file_hash, execute_time
    scheduled_tasks_requested = pyqtSignal()
    logout_requested = pyqtSignal()

    def __init__(self, username, parent=None):
        super().__init__(parent)
        self.username = username
        self.current_receiver = None
        self._pending_file_receiver = None
        self._pending_file_paths = []
        self._default_chat_hint = "支持拖拽文件到聊天区域，拖入后点击发送文件"
        self.user_role = "Employee"
        self.user_department = "Default"
        self._department_nodes = {}
        self._receiver_items = {}
        self._receiver_base_labels = {}
        self._unread_counts = {}
        self._message_seq = 0
        self.audit_logs_cache = []
        self.admin_users_cache = []
        self.scheduled_tasks_cache = []
        self._contact_department_count = 0
        self._contact_user_count = 0
        self.show_online_only = False
        self.available_departments = []
        self.offline_files_cache = []
        self._offline_file_checkboxes = {}
        self.setWindowTitle(f"安全文件系统 - {username}")
        self.resize(1080, 700)
        
        self.setup_ui()
        self._configure_windows_dragdrop_compatibility()
        self.apply_theme()

    def setup_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        left_panel = self._build_left_panel()
        right_panel = self._build_right_panel()

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([290, 790])
        main_layout.addWidget(splitter)

        # 连接信号
        self._connect_signals()
        self._update_action_state()

        # 启用拖拽
        self.setAcceptDrops(True)
        self._drop_targets = []
        self._setup_drop_targets()

    def _build_left_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        self.brand_label = QLabel("GM Secure File")
        self.brand_label.setObjectName("brandLabel")
        layout.addWidget(self.brand_label)

        self.user_meta_label = QLabel("未登录")
        self.user_meta_label.setObjectName("metaLabel")
        layout.addWidget(self.user_meta_label)

        self.contact_count_label = QLabel("部门: 0 | 联系人: 0")
        self.contact_count_label.setObjectName("metaLabel")
        layout.addWidget(self.contact_count_label)

        filter_layout = QHBoxLayout()
        self.contact_filter_input = QLineEdit()
        self.contact_filter_input.setPlaceholderText("筛选联系人/部门...")
        self.contact_filter_input.setMinimumHeight(36)
        self.clear_filter_btn = QPushButton("清空")
        self.clear_filter_btn.setMaximumWidth(58)
        self.clear_filter_btn.setMinimumHeight(36)
        filter_layout.addWidget(self.contact_filter_input, 1)
        filter_layout.addWidget(self.clear_filter_btn)
        layout.addLayout(filter_layout)

        self.refresh_info_btn = QPushButton("刷新信息")
        self.refresh_info_btn.setMinimumHeight(36)
        self.refresh_info_btn.clicked.connect(self.on_refresh_info)
        layout.addWidget(self.refresh_info_btn)

        self.online_only_checkbox = QCheckBox("仅显示在线")
        self.online_only_checkbox.toggled.connect(self._on_online_filter_changed)
        layout.addWidget(self.online_only_checkbox)

        self.runtime_status_label = QLabel("在线: 0/0 | 最近刷新: --")
        self.runtime_status_label.setObjectName("metaLabel")
        layout.addWidget(self.runtime_status_label)

        self.contact_list = QTreeWidget()
        self.contact_list.setHeaderHidden(True)
        self.contact_list.itemClicked.connect(self.on_contact_selected)
        self.contact_list.setObjectName("contactList")
        layout.addWidget(self.contact_list, 1)

        self.logout_btn = QPushButton("退出登录")
        self.logout_btn.setMinimumHeight(36)
        self.logout_btn.clicked.connect(self.on_logout)
        layout.addWidget(self.logout_btn)

        return panel

    def _build_right_panel(self):
        panel = QWidget()
        right_layout = QVBoxLayout(panel)
        right_layout.setContentsMargins(8, 8, 8, 8)
        right_layout.setSpacing(10)

        title_layout = QHBoxLayout()
        self.chat_title = QLabel("请选择联系人")
        self.chat_title.setObjectName("chatTitle")
        self.chat_hint = QLabel(self._default_chat_hint)
        self.chat_hint.setObjectName("hintLabel")
        title_layout.addWidget(self.chat_title)
        title_layout.addStretch()
        title_layout.addWidget(self.chat_hint)
        right_layout.addLayout(title_layout)

        search_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("搜索文件名或标签...")
        self.search_input.setMinimumHeight(40)
        self.search_input.setClearButtonEnabled(True)
        self.search_btn = QPushButton("搜索")
        self.search_btn.setMinimumHeight(40)
        search_layout.addWidget(self.search_input)
        search_layout.addWidget(self.search_btn)
        right_layout.addLayout(search_layout)

        self.message_display = DragDropBox()
        self.message_display.setReadOnly(True)
        self.message_display.setPlaceholderText("消息会显示在这里（支持拖拽文件）")
        self.message_display.files_dropped.connect(self._handle_dropped_paths)
        right_layout.addWidget(self.message_display, 1)

        input_layout = QHBoxLayout()
        self.message_input = QLineEdit()
        self.message_input.setPlaceholderText("输入消息...")
        self.message_input.setObjectName("messageInput")
        self.message_input.setMinimumHeight(46)
        self.message_input.setClearButtonEnabled(True)
        self.send_btn = QPushButton("发送")
        self.send_btn.setEnabled(False)
        self.send_btn.setMinimumHeight(46)
        self.send_btn.setMinimumWidth(90)
        input_layout.addWidget(self.message_input, 1)
        input_layout.addWidget(self.send_btn)
        right_layout.addLayout(input_layout)

        actions_layout = QHBoxLayout()
        self.offline_file_btn = QPushButton("刷新收件箱")
        self.file_btn = QPushButton("发送文件")
        self.file_btn.setEnabled(False)
        self.create_department_btn = QPushButton("创建部门")
        self.create_user_btn = QPushButton("创建用户")
        self.broadcast_btn = QPushButton("发送系统公告")
        self.audit_toggle_btn = QPushButton("操作审计")
        self.user_overview_toggle_btn = QPushButton("用户总览")
        self.schedule_toggle_btn = QPushButton("定时任务")
        self.create_department_btn.setVisible(False)
        self.create_user_btn.setVisible(False)
        self.broadcast_btn.setVisible(False)
        self.audit_toggle_btn.setVisible(False)
        self.user_overview_toggle_btn.setVisible(False)
        self.schedule_toggle_btn.setVisible(False)

        for action_btn in (
            self.offline_file_btn,
            self.file_btn,
            self.audit_toggle_btn,
            self.user_overview_toggle_btn,
            self.schedule_toggle_btn,
            self.create_department_btn,
            self.create_user_btn,
            self.broadcast_btn,
        ):
            action_btn.setMinimumHeight(38)

        actions_layout.addWidget(self.offline_file_btn)
        actions_layout.addWidget(self.file_btn)
        actions_layout.addStretch()
        actions_layout.addWidget(self.audit_toggle_btn)
        actions_layout.addWidget(self.user_overview_toggle_btn)
        actions_layout.addWidget(self.schedule_toggle_btn)
        actions_layout.addWidget(self.create_department_btn)
        actions_layout.addWidget(self.create_user_btn)
        actions_layout.addWidget(self.broadcast_btn)
        right_layout.addLayout(actions_layout)

        self.offline_files_panel = QWidget()
        offline_files_layout = QVBoxLayout(self.offline_files_panel)
        offline_files_layout.setContentsMargins(0, 0, 0, 0)
        offline_files_layout.setSpacing(6)

        offline_files_header_layout = QHBoxLayout()
        self.offline_files_title = QLabel("文件收件箱")
        self.offline_files_title.setObjectName("sectionTitle")
        self.offline_file_count_label = QLabel("待下载: 0")
        self.offline_file_count_label.setObjectName("metaLabel")
        self.select_all_offline_btn = QPushButton("全选")
        self.select_all_offline_btn.setMinimumHeight(34)
        self.clear_offline_selection_btn = QPushButton("清空")
        self.clear_offline_selection_btn.setMinimumHeight(34)
        self.download_selected_offline_btn = QPushButton("下载所选")
        self.download_selected_offline_btn.setMinimumHeight(34)
        self.download_selected_offline_btn.setEnabled(False)
        offline_files_header_layout.addWidget(self.offline_files_title)
        offline_files_header_layout.addStretch()
        offline_files_header_layout.addWidget(self.offline_file_count_label)
        offline_files_header_layout.addWidget(self.select_all_offline_btn)
        offline_files_header_layout.addWidget(self.clear_offline_selection_btn)
        offline_files_header_layout.addWidget(self.download_selected_offline_btn)
        offline_files_layout.addLayout(offline_files_header_layout)

        self.offline_files_list = QListWidget()
        self.offline_files_list.setObjectName("offlineFilesList")
        self.offline_files_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.offline_files_list.setSpacing(8)
        self.offline_files_list.setAlternatingRowColors(False)
        self.offline_files_list.setMaximumHeight(220)
        offline_files_layout.addWidget(self.offline_files_list)

        right_layout.addWidget(self.offline_files_panel)

        self.audit_panel = QWidget()
        self.audit_panel.setVisible(False)
        audit_layout = QVBoxLayout(self.audit_panel)
        audit_layout.setContentsMargins(0, 0, 0, 0)
        audit_layout.setSpacing(6)

        audit_header_layout = QHBoxLayout()
        self.audit_filter_input = QLineEdit()
        self.audit_filter_input.setPlaceholderText("筛选操作日志(用户/动作/目标/状态)...")
        self.audit_filter_input.setMinimumHeight(36)
        self.audit_filter_input.setClearButtonEnabled(True)
        self.audit_refresh_btn = QPushButton("刷新审计")
        self.audit_refresh_btn.setMaximumWidth(90)
        self.audit_refresh_btn.setMinimumHeight(36)
        audit_header_layout.addWidget(self.audit_filter_input, 1)
        audit_header_layout.addWidget(self.audit_refresh_btn)
        audit_layout.addLayout(audit_header_layout)

        self.audit_display = QTextEdit()
        self.audit_display.setReadOnly(True)
        self.audit_display.setPlaceholderText("管理员可查看系统操作审计日志。")
        self.audit_display.setMaximumHeight(220)
        audit_layout.addWidget(self.audit_display, 1)

        right_layout.addWidget(self.audit_panel)

        self.admin_users_panel = QWidget()
        self.admin_users_panel.setVisible(False)
        admin_users_layout = QVBoxLayout(self.admin_users_panel)
        admin_users_layout.setContentsMargins(0, 0, 0, 0)
        admin_users_layout.setSpacing(6)

        admin_users_header_layout = QHBoxLayout()
        self.admin_users_filter_input = QLineEdit()
        self.admin_users_filter_input.setPlaceholderText("筛选用户(用户名/角色/部门/在线状态)...")
        self.admin_users_filter_input.setMinimumHeight(36)
        self.admin_users_filter_input.setClearButtonEnabled(True)
        self.admin_users_refresh_btn = QPushButton("刷新用户")
        self.admin_users_refresh_btn.setMaximumWidth(90)
        self.admin_users_refresh_btn.setMinimumHeight(36)
        admin_users_header_layout.addWidget(self.admin_users_filter_input, 1)
        admin_users_header_layout.addWidget(self.admin_users_refresh_btn)
        admin_users_layout.addLayout(admin_users_header_layout)

        self.admin_users_display = QTextEdit()
        self.admin_users_display.setReadOnly(True)
        self.admin_users_display.setPlaceholderText("管理员可查看全量用户列表。")
        self.admin_users_display.setMaximumHeight(220)
        admin_users_layout.addWidget(self.admin_users_display, 1)

        right_layout.addWidget(self.admin_users_panel)

        self.schedule_panel = QWidget()
        self.schedule_panel.setVisible(False)
        schedule_layout = QVBoxLayout(self.schedule_panel)
        schedule_layout.setContentsMargins(0, 0, 0, 0)
        schedule_layout.setSpacing(6)

        schedule_form_row1 = QHBoxLayout()
        self.schedule_targets_input = QLineEdit()
        self.schedule_targets_input.setPlaceholderText("目标用户(逗号分隔，如 a,c)")
        self.schedule_targets_input.setMinimumHeight(36)
        self.schedule_file_hash_input = QLineEdit()
        self.schedule_file_hash_input.setPlaceholderText("文件哈希(file_hash)")
        self.schedule_file_hash_input.setMinimumHeight(36)
        schedule_form_row1.addWidget(self.schedule_targets_input, 1)
        schedule_form_row1.addWidget(self.schedule_file_hash_input, 1)
        schedule_layout.addLayout(schedule_form_row1)

        schedule_form_row2 = QHBoxLayout()
        self.schedule_execute_time_input = QLineEdit()
        self.schedule_execute_time_input.setPlaceholderText("执行时间(YYYY-MM-DD HH:MM:SS)")
        self.schedule_execute_time_input.setMinimumHeight(36)
        self.schedule_create_btn = QPushButton("创建任务")
        self.schedule_create_btn.setMinimumHeight(36)
        self.schedule_refresh_btn = QPushButton("刷新任务")
        self.schedule_refresh_btn.setMinimumHeight(36)
        schedule_form_row2.addWidget(self.schedule_execute_time_input, 1)
        schedule_form_row2.addWidget(self.schedule_create_btn)
        schedule_form_row2.addWidget(self.schedule_refresh_btn)
        schedule_layout.addLayout(schedule_form_row2)

        self.scheduled_tasks_display = QTextEdit()
        self.scheduled_tasks_display.setReadOnly(True)
        self.scheduled_tasks_display.setPlaceholderText("管理员可创建并查看定时任务。")
        self.scheduled_tasks_display.setMaximumHeight(220)
        schedule_layout.addWidget(self.scheduled_tasks_display, 1)

        right_layout.addWidget(self.schedule_panel)

        return panel

    def _configure_windows_dragdrop_compatibility(self):
        """Windows 下兼容管理员进程拖拽限制。"""
        if os.name != "nt":
            return

        try:
            hwnd = int(self.winId())
            msgflt_allow = 1
            wm_dropfiles = 0x0233
            wm_copydata = 0x004A
            wm_copyglobaldata = 0x0049

            user32 = ctypes.windll.user32
            shell32 = ctypes.windll.shell32

            # 允许窗口接收拖拽文件。
            shell32.DragAcceptFiles(hwnd, True)

            # 若应用以管理员权限运行，放开被 UIPI 拦截的拖拽消息。
            user32.ChangeWindowMessageFilterEx(hwnd, wm_dropfiles, msgflt_allow, None)
            user32.ChangeWindowMessageFilterEx(hwnd, wm_copydata, msgflt_allow, None)
            user32.ChangeWindowMessageFilterEx(hwnd, wm_copyglobaldata, msgflt_allow, None)

            is_admin = bool(shell32.IsUserAnAdmin())
            if is_admin and hasattr(self, "chat_hint"):
                self.chat_hint.setText("当前为管理员模式，若仍无法拖拽请用普通权限启动客户端")
        except Exception:
            # 兼容性处理失败时不影响主流程。
            pass

    def _connect_signals(self):
        self.send_btn.clicked.connect(self.on_send_message)
        self.message_input.returnPressed.connect(self.on_send_message)
        self.message_input.textChanged.connect(self._update_action_state)
        self.offline_file_btn.clicked.connect(self.on_offline_files)
        self.file_btn.clicked.connect(self.on_send_file)
        self.create_department_btn.clicked.connect(self.on_create_department)
        self.create_user_btn.clicked.connect(self.on_create_user)
        self.broadcast_btn.clicked.connect(self.on_send_broadcast)
        self.search_btn.clicked.connect(self.on_search_files)
        self.search_input.returnPressed.connect(self.on_search_files)
        self.audit_toggle_btn.clicked.connect(self.on_toggle_audit_panel)
        self.user_overview_toggle_btn.clicked.connect(self.on_toggle_admin_users_panel)
        self.admin_users_refresh_btn.clicked.connect(self.on_refresh_admin_users)
        self.admin_users_filter_input.textChanged.connect(self.render_admin_user_list)
        self.audit_refresh_btn.clicked.connect(self.on_refresh_audit_logs)
        self.audit_filter_input.textChanged.connect(self.render_audit_logs)
        self.schedule_toggle_btn.clicked.connect(self.on_toggle_schedule_panel)
        self.schedule_create_btn.clicked.connect(self.on_create_scheduled_task)
        self.schedule_refresh_btn.clicked.connect(self.on_refresh_scheduled_tasks)
        self.contact_filter_input.textChanged.connect(self.apply_contact_filter)
        self.clear_filter_btn.clicked.connect(self._clear_contact_filter)
        self.select_all_offline_btn.clicked.connect(lambda _checked=False: self.on_select_all_offline_files())
        self.clear_offline_selection_btn.clicked.connect(lambda _checked=False: self.on_clear_offline_selection())
        self.download_selected_offline_btn.clicked.connect(lambda _checked=False: self.on_download_selected_offline_files())
        self.offline_files_list.itemDoubleClicked.connect(self._on_offline_file_double_clicked)

    def on_toggle_audit_panel(self):
        if self.user_role != "Admin":
            QMessageBox.warning(self, "权限不足", "仅管理员可查看操作审计")
            return

        next_visible = not self.audit_panel.isVisible()
        self.audit_panel.setVisible(next_visible)
        self.audit_toggle_btn.setText("收起审计" if next_visible else "操作审计")
        if next_visible:
            self.audit_logs_requested.emit()
            self.render_audit_logs()

    def on_refresh_audit_logs(self):
        if self.user_role != "Admin":
            return
        self.audit_logs_requested.emit()

    def on_toggle_schedule_panel(self):
        if self.user_role != "Admin":
            QMessageBox.warning(self, "权限不足", "仅管理员可管理定时任务")
            return

        next_visible = not self.schedule_panel.isVisible()
        self.schedule_panel.setVisible(next_visible)
        self.schedule_toggle_btn.setText("收起定时" if next_visible else "定时任务")
        if next_visible:
            self.scheduled_tasks_requested.emit()
            self.render_scheduled_tasks()

    def on_create_scheduled_task(self):
        if self.user_role != "Admin":
            QMessageBox.warning(self, "权限不足", "仅管理员可创建定时任务")
            return

        targets = (self.schedule_targets_input.text() or "").strip()
        file_hash = (self.schedule_file_hash_input.text() or "").strip()
        execute_time = (self.schedule_execute_time_input.text() or "").strip()

        if not targets:
            QMessageBox.warning(self, "输入错误", "目标用户不能为空")
            return
        if not file_hash:
            QMessageBox.warning(self, "输入错误", "文件哈希不能为空")
            return
        if not execute_time:
            QMessageBox.warning(self, "输入错误", "执行时间不能为空")
            return

        try:
            datetime.strptime(execute_time, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            QMessageBox.warning(self, "时间格式错误", "请使用 YYYY-MM-DD HH:MM:SS 格式")
            return

        self.scheduled_task_create_requested.emit(targets, file_hash, execute_time)

    def on_refresh_scheduled_tasks(self):
        if self.user_role != "Admin":
            return
        self.scheduled_tasks_requested.emit()

    def on_toggle_admin_users_panel(self):
        if self.user_role != "Admin":
            QMessageBox.warning(self, "权限不足", "仅管理员可查看用户总览")
            return

        next_visible = not self.admin_users_panel.isVisible()
        self.admin_users_panel.setVisible(next_visible)
        self.user_overview_toggle_btn.setText("收起用户" if next_visible else "用户总览")
        if next_visible:
            self.admin_user_list_requested.emit()
            self.render_admin_user_list()

    def on_refresh_admin_users(self):
        if self.user_role != "Admin":
            return
        self.admin_user_list_requested.emit()

    def clear_scheduled_task_inputs(self):
        self.schedule_file_hash_input.clear()

    def set_scheduled_tasks(self, tasks):
        if isinstance(tasks, list):
            self.scheduled_tasks_cache = tasks
        else:
            self.scheduled_tasks_cache = []
        self.render_scheduled_tasks()

    def set_admin_user_list(self, users):
        if isinstance(users, list):
            self.admin_users_cache = users
        else:
            self.admin_users_cache = []
        self.render_admin_user_list()

    def set_offline_files(self, files):
        normalized_files = []
        for row in files or []:
            if not isinstance(row, dict):
                continue

            try:
                file_id = int(row.get("id"))
            except (TypeError, ValueError):
                continue

            normalized_files.append(
                {
                    "id": file_id,
                    "from_user": str(row.get("from_user") or "unknown"),
                    "created_at": str(row.get("created_at") or "-"),
                    "filename": str(row.get("filename") or "unknown"),
                }
            )

        normalized_files.sort(
            key=lambda item: item.get("created_at", ""),
            reverse=True,
        )
        self.offline_files_cache = normalized_files
        self.render_offline_files()

    def _create_offline_file_item_widget(self, file_info):
        frame = QFrame()
        frame.setObjectName("offlineFileCard")
        frame.setFrameShape(QFrame.Shape.StyledPanel)
        frame_layout = QHBoxLayout(frame)
        frame_layout.setContentsMargins(12, 10, 12, 10)
        frame_layout.setSpacing(10)

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(4)

        filename = str(file_info.get("filename") or "unknown")
        sender = str(file_info.get("from_user") or "unknown")
        created_at = str(file_info.get("created_at") or "-")

        name_label = QLabel(f"文件名: {filename}")
        name_label.setObjectName("offlineFileName")
        meta_label = QLabel(f"发送方: {sender}    发送时间: {created_at}")
        meta_label.setObjectName("offlineFileMeta")
        meta_label.setWordWrap(True)
        text_layout.addWidget(name_label)
        text_layout.addWidget(meta_label)

        checkbox = QCheckBox()
        checkbox.setObjectName("offlineFileCheckBox")
        checkbox.stateChanged.connect(self._update_offline_download_button_state)

        frame_layout.addLayout(text_layout, 1)
        frame_layout.addWidget(checkbox)

        return frame, checkbox

    def render_offline_files(self):
        if not hasattr(self, "offline_files_list"):
            return

        self.offline_files_list.clear()
        self._offline_file_checkboxes = {}

        for row in self.offline_files_cache:
            file_id = int(row.get("id"))
            list_item = QListWidgetItem()
            list_item.setData(Qt.ItemDataRole.UserRole, file_id)
            card_widget, checkbox = self._create_offline_file_item_widget(row)
            list_item.setSizeHint(card_widget.sizeHint())
            self.offline_files_list.addItem(list_item)
            self.offline_files_list.setItemWidget(list_item, card_widget)
            self._offline_file_checkboxes[file_id] = checkbox

        self.offline_file_count_label.setText(f"待下载: {len(self.offline_files_cache)} | 已选: 0")
        self._update_offline_download_button_state()

    def _iter_offline_file_checkboxes(self):
        if not hasattr(self, "offline_files_list"):
            return

        for idx in range(self.offline_files_list.count()):
            list_item = self.offline_files_list.item(idx)
            if list_item is None:
                continue

            raw_id = list_item.data(Qt.ItemDataRole.UserRole)
            try:
                file_id = int(raw_id)
            except (TypeError, ValueError):
                continue

            item_widget = self.offline_files_list.itemWidget(list_item)
            if item_widget is None:
                continue

            checkbox = item_widget.findChild(QCheckBox, "offlineFileCheckBox")
            if checkbox is None:
                continue

            yield file_id, checkbox

    def _collect_selected_offline_file_ids(self):
        selected_ids = []
        for file_id, checkbox in self._iter_offline_file_checkboxes() or []:
            if checkbox.isChecked():
                selected_ids.append(file_id)
        return selected_ids

    def _update_offline_download_button_state(self):
        if not hasattr(self, "download_selected_offline_btn"):
            return

        selected_count = len(self._collect_selected_offline_file_ids())
        total_count = len(self.offline_files_cache)
        if hasattr(self, "offline_file_count_label"):
            self.offline_file_count_label.setText(f"待下载: {total_count} | 已选: {selected_count}")
        self.download_selected_offline_btn.setEnabled(selected_count > 0)
        if selected_count > 0:
            self.download_selected_offline_btn.setText(f"下载所选({selected_count})")
        else:
            self.download_selected_offline_btn.setText("下载所选")

    def _set_all_offline_file_checked(self, checked):
        for _file_id, checkbox in self._iter_offline_file_checkboxes() or []:
            checkbox.blockSignals(True)
            checkbox.setChecked(bool(checked))
            checkbox.blockSignals(False)
        self._update_offline_download_button_state()

    def on_select_all_offline_files(self):
        self._set_all_offline_file_checked(True)

    def on_clear_offline_selection(self):
        self._set_all_offline_file_checked(False)

    def on_download_selected_offline_files(self):
        selected_ids = self._collect_selected_offline_file_ids()
        if not selected_ids:
            QMessageBox.information(self, "收件箱", "请先选择至少一个文件。")
            return

        self.offline_files_download_requested.emit(selected_ids)

    def _on_offline_file_double_clicked(self, item, _column=None):
        if item is None:
            return
        item_widget = self.offline_files_list.itemWidget(item) if hasattr(self, "offline_files_list") else None
        checkbox = item_widget.findChild(QCheckBox, "offlineFileCheckBox") if item_widget else None
        if checkbox is None:
            return

        checkbox.setChecked(not checkbox.isChecked())

    def render_admin_user_list(self):
        if not hasattr(self, "admin_users_display"):
            return

        keyword = (self.admin_users_filter_input.text() or "").strip().lower() if hasattr(self, "admin_users_filter_input") else ""
        lines = []
        for user in self.admin_users_cache:
            if not isinstance(user, dict):
                continue

            username = str(user.get("username") or "-")
            role = str(user.get("role") or "-")
            department = str(user.get("department") or "-")
            online = "在线" if bool(user.get("online")) else "离线"
            created_at = str(user.get("created_at") or "-")

            haystack = f"{username} {role} {department} {online} {created_at}".lower()
            if keyword and keyword not in haystack:
                continue

            lines.append(
                f"用户:{username} | 角色:{role} | 部门:{department} | 状态:{online} | 创建时间:{created_at}"
            )

        if lines:
            self.admin_users_display.setPlainText("\n".join(lines))
        else:
            empty_text = "暂无用户数据。" if not keyword else "暂无匹配的用户。"
            self.admin_users_display.setPlainText(empty_text)

        cursor = self.admin_users_display.textCursor()
        cursor.movePosition(cursor.MoveOperation.Start)
        self.admin_users_display.setTextCursor(cursor)

    def render_scheduled_tasks(self):
        if not hasattr(self, "scheduled_tasks_display"):
            return

        lines = []
        for task in self.scheduled_tasks_cache:
            if not isinstance(task, dict):
                continue

            task_id = str(task.get("task_id") or "-")
            creator = str(task.get("creator") or "-")
            execute_time = str(task.get("execute_time") or "-")
            status = str(task.get("status") or "-")
            file_hash = str(task.get("file_hash") or "-")
            targets = task.get("targets") or []
            if not isinstance(targets, list):
                targets = [str(targets)]
            targets_text = ",".join(str(t).strip() for t in targets if str(t).strip()) or "-"

            lines.append(
                f"[{task_id}] 创建者:{creator} | 目标:{targets_text} | 文件:{file_hash[:16]}... | 执行时间:{execute_time} | 状态:{status}"
            )

        if lines:
            self.scheduled_tasks_display.setPlainText("\n".join(lines))
        else:
            self.scheduled_tasks_display.setPlainText("暂无定时任务。")

        cursor = self.scheduled_tasks_display.textCursor()
        cursor.movePosition(cursor.MoveOperation.Start)
        self.scheduled_tasks_display.setTextCursor(cursor)

    def set_audit_logs(self, logs):
        if isinstance(logs, list):
            self.audit_logs_cache = logs
        else:
            self.audit_logs_cache = []
        self.render_audit_logs()

    def render_audit_logs(self):
        if not hasattr(self, "audit_display"):
            return

        keyword = (self.audit_filter_input.text() or "").strip().lower() if hasattr(self, "audit_filter_input") else ""
        lines = []
        for row in self.audit_logs_cache:
            if not isinstance(row, dict):
                continue

            timestamp = str(row.get("timestamp") or "-")
            username = str(row.get("username") or "-")
            action = str(row.get("action") or "-")
            target = str(row.get("target") or "-")
            status = str(row.get("status") or "-")
            description = str(row.get("description") or "-")

            haystack = f"{timestamp} {username} {action} {target} {status} {description}".lower()
            if keyword and keyword not in haystack:
                continue

            lines.append(
                f"[{timestamp}] 用户:{username} | 动作:{action} | 目标:{target} | 状态:{status} | 说明:{description}"
            )

        if lines:
            self.audit_display.setPlainText("\n".join(lines))
        else:
            empty_text = "暂无审计记录。" if not keyword else "暂无匹配的审计记录。"
            self.audit_display.setPlainText(empty_text)

        cursor = self.audit_display.textCursor()
        cursor.movePosition(cursor.MoveOperation.Start)
        self.audit_display.setTextCursor(cursor)

    def _clear_contact_filter(self):
        self.contact_filter_input.clear()
        self.contact_filter_input.setFocus()

    def _update_action_state(self):
        has_receiver = bool(self.current_receiver)
        has_content = bool(self.message_input.text().strip())
        self.file_btn.setEnabled(has_receiver)
        self.send_btn.setEnabled(has_receiver and has_content)
        self._refresh_pending_file_state()

    def _refresh_pending_file_state(self):
        pending_count = len(self._pending_file_paths)

        if pending_count > 0:
            self.file_btn.setText(f"发送文件({pending_count})")
            pending_receiver = self._format_receiver_label(self._pending_file_receiver)
            self.chat_hint.setText(f"已拖入 {pending_count} 个文件，目标: {pending_receiver}，点击发送文件开始传输")
        else:
            self.file_btn.setText("发送文件")
            self.chat_hint.setText(self._default_chat_hint)

    def _setup_drop_targets(self):
        """在主窗口及可见子控件启用拖拽，避免出现禁止投递光标。"""
        candidates = [self, self.centralWidget()]
        if self.centralWidget() is not None:
            candidates.extend(self.centralWidget().findChildren(QWidget))

        self._drop_targets = []
        seen = set()
        for widget in candidates:
            if widget is None:
                continue
            if widget is self.message_display or widget.parent() is self.message_display:
                continue
            marker = id(widget)
            if marker in seen:
                continue
            seen.add(marker)
            self._drop_targets.append(widget)

        for widget in self._drop_targets:
            if widget is None:
                continue
            widget.setAcceptDrops(True)
            widget.installEventFilter(self)

    def _extract_valid_files(self, urls):
        """从拖拽 URL 中筛选本地文件。"""
        valid_files = []
        for url in urls:
            local_path = url.toLocalFile()
            if local_path and os.path.isfile(local_path):
                valid_files.append(local_path)
        return valid_files

    def _queue_dropped_file_paths(self, file_paths):
        """将拖拽得到的文件路径加入待发送队列。"""
        if not self.current_receiver:
            QMessageBox.warning(self, "错误", "请先选择一个联系人，再拖拽文件！")
            return

        if not file_paths:
            QMessageBox.warning(self, "错误", "未检测到有效文件，请拖拽文件而不是文件夹。")
            return

        if self._pending_file_receiver and self._pending_file_receiver != self.current_receiver:
            self._pending_file_paths = []

        self._pending_file_receiver = self.current_receiver
        added_count = 0
        for file_path in file_paths:
            if file_path not in self._pending_file_paths:
                self._pending_file_paths.append(file_path)
                added_count += 1

        if added_count == 0:
            QMessageBox.information(self, "拖拽文件", "这些文件已在待发送列表中。")
            return

        self._refresh_pending_file_state()
        QMessageBox.information(
            self,
            "拖拽文件",
            f"已加入 {added_count} 个文件，请点击“发送文件”开始发送。"
        )

    def _handle_dropped_paths(self, paths):
        """处理控件级拖拽得到的路径。"""
        valid_files = []
        for path in paths or []:
            normalized_path = str(path or "").strip()
            if normalized_path and os.path.isfile(normalized_path):
                valid_files.append(normalized_path)
        self._queue_dropped_file_paths(valid_files)

    def _handle_dropped_files(self, urls):
        """统一处理拖拽文件入队，点击按钮后再发送。"""
        file_paths = self._extract_valid_files(urls)
        self._queue_dropped_file_paths(file_paths)

    def eventFilter(self, watched, event):
        """为关键子控件转发拖拽事件。"""
        if watched in self._drop_targets:
            if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
                if event.mimeData().hasUrls():
                    event.acceptProposedAction()
                else:
                    event.ignore()
                return True
            elif event.type() == QEvent.Type.Drop:
                if event.mimeData().hasUrls():
                    self._handle_dropped_files(event.mimeData().urls())
                    event.acceptProposedAction()
                else:
                    event.ignore()
                return True
        return super().eventFilter(watched, event)

    def on_search_files(self):
        """处理文件搜索"""
        keyword = self.search_input.text().strip()
        if keyword:
            self.search_files_requested.emit(keyword)

    def on_logout(self):
        """退出登录。"""
        self.logout_requested.emit()

    def on_refresh_info(self):
        """手动刷新用户/部门等信息。"""
        self.runtime_status_label.setText("在线: -- | 最近刷新: 正在刷新...")
        self.refresh_info_requested.emit()

    def update_runtime_status(self, online_count, total_count):
        now = datetime.now().strftime("%H:%M:%S")
        self.runtime_status_label.setText(f"在线: {online_count}/{total_count} | 最近刷新: {now}")

    def _set_receiver_item(self, receiver, item, base_label):
        if not receiver:
            return
        self._receiver_items[receiver] = item
        self._receiver_base_labels[receiver] = base_label
        self._apply_unread_to_item(receiver)

    def _apply_unread_to_item(self, receiver):
        item = self._receiver_items.get(receiver)
        if item is None:
            return

        base_label = self._receiver_base_labels.get(receiver, item.text(0))
        unread_count = self._unread_counts.get(receiver, 0)
        if unread_count > 0:
            item.setText(0, f"{base_label} ({unread_count} 条新消息)")
        else:
            item.setText(0, base_label)

    def mark_unread(self, receiver, increment=1):
        if not receiver:
            return
        if receiver == self.current_receiver:
            return

        inc = int(increment) if isinstance(increment, int) else 1
        if inc <= 0:
            inc = 1
        self._unread_counts[receiver] = self._unread_counts.get(receiver, 0) + inc
        self._apply_unread_to_item(receiver)

    def clear_unread(self, receiver):
        if not receiver:
            return
        if receiver in self._unread_counts:
            self._unread_counts.pop(receiver, None)
            self._apply_unread_to_item(receiver)

    def apply_contact_filter(self):
        keyword = (self.contact_filter_input.text() or "").strip().lower()
        top_count = self.contact_list.topLevelItemCount()

        for top_index in range(top_count):
            department_item = self.contact_list.topLevelItem(top_index)
            payload = department_item.data(0, Qt.ItemDataRole.UserRole)
            payload = payload if isinstance(payload, dict) else {}

            department_name = str(payload.get("department", "")).lower()
            department_match = (not keyword) or (keyword in department_name) or (keyword in department_item.text(0).lower())

            child_visible_count = 0
            for child_index in range(department_item.childCount()):
                child = department_item.child(child_index)
                child_payload = child.data(0, Qt.ItemDataRole.UserRole)
                child_payload = child_payload if isinstance(child_payload, dict) else {}

                haystack = " ".join([
                    child.text(0),
                    str(child_payload.get("username", "")),
                    str(child_payload.get("department", "")),
                    str(child_payload.get("role", "")),
                ]).lower()

                child_match = (not keyword) or department_match or (keyword in haystack)
                child.setHidden(not child_match)
                if child_match:
                    child_visible_count += 1

            group_visible = (not keyword) or department_match or (child_visible_count > 0)
            department_item.setHidden(not group_visible)
            if keyword and group_visible:
                department_item.setExpanded(True)

    def _on_online_filter_changed(self, checked):
        self.show_online_only = bool(checked)
        self.online_filter_toggled.emit(self.show_online_only)

    def _update_contact_count(self):
        self.contact_count_label.setText(
            f"部门: {self._contact_department_count} | 联系人: {self._contact_user_count}"
        )

    def _role_display_name(self, role):
        role_map = {
            "Admin": "管理员",
            "Manager": "部门经理",
            "Employee": "部门员工",
        }
        return role_map.get(role or "Employee", "部门员工")

    def set_user_role(self, role):
        """根据用户角色设置界面权限"""
        normalized_role = role or "Employee"
        self.user_role = normalized_role
        self.broadcast_btn.setVisible(normalized_role in ("Admin", "Manager"))
        self.audit_toggle_btn.setVisible(normalized_role == "Admin")
        self.user_overview_toggle_btn.setVisible(normalized_role == "Admin")
        self.schedule_toggle_btn.setVisible(normalized_role == "Admin")
        self.create_department_btn.setVisible(normalized_role == "Admin")
        self.create_user_btn.setVisible(normalized_role in ("Admin", "Manager"))
        if normalized_role != "Admin":
            self.audit_panel.setVisible(False)
            self.audit_toggle_btn.setText("操作审计")
            self.admin_users_panel.setVisible(False)
            self.user_overview_toggle_btn.setText("用户总览")
            self.schedule_panel.setVisible(False)
            self.schedule_toggle_btn.setText("定时任务")
        self._refresh_user_meta()

    def set_user_department(self, department):
        self.user_department = department or "Default"
        self._refresh_user_meta()

    def _refresh_user_meta(self):
        role_name = self._role_display_name(self.user_role)
        self.user_meta_label.setText(
            f"当前用户: {self.username}\n角色: {role_name} | 部门: {self.user_department}"
        )

    def clear_contacts(self):
        self.contact_list.clear()
        self._department_nodes = {}
        self._receiver_items = {}
        self._receiver_base_labels = {}
        self._contact_department_count = 0
        self._contact_user_count = 0
        self._update_contact_count()

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):
        if event.mimeData().hasUrls():
            self._handle_dropped_files(event.mimeData().urls())
            event.acceptProposedAction()
        else:
            event.ignore()

    def on_contact_selected(self, item, column=0):
        previous_receiver = self.current_receiver
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(payload, dict) and payload.get("receiver"):
            self.current_receiver = payload.get("receiver")
            if payload.get("type") == "department":
                target_name = f"{payload.get('department', 'Default')} 部门群"
            else:
                target_name = payload.get("username", item.text(0))
        else:
            self.current_receiver = item.text(0)
            target_name = self.current_receiver

        self.chat_title.setText(f"与 {target_name} 的对话")
        self.clear_unread(self.current_receiver)

        if (
            previous_receiver
            and previous_receiver != self.current_receiver
            and self._pending_file_paths
            and self._pending_file_receiver != self.current_receiver
        ):
            self._pending_file_paths = []
            self._pending_file_receiver = None

        self._update_action_state()

    def on_send_message(self):
        if not self.current_receiver:
            QMessageBox.warning(self, "错误", "请先选择一个联系人！")
            return
        content = self.message_input.text().strip()
        if content:
            self.send_message_requested.emit(self.current_receiver, content)
            self.message_input.clear()
            self._update_action_state()

    def on_send_file(self):
        if not self.current_receiver:
            QMessageBox.warning(self, "错误", "请先选择一个联系人！")
            return

        if self._pending_file_paths:
            if self._pending_file_receiver and self.current_receiver != self._pending_file_receiver:
                pending_receiver = self._format_receiver_label(self._pending_file_receiver)
                QMessageBox.warning(
                    self,
                    "目标不一致",
                    f"当前待发送文件目标是 {pending_receiver}，请切换到该联系人后发送，或重新拖拽文件。",
                )
                return

            pending_files = list(self._pending_file_paths)
            for file_path in pending_files:
                self.send_file_requested.emit(self.current_receiver, file_path)

            self._pending_file_paths = []
            self._pending_file_receiver = None
            self._refresh_pending_file_state()
            return

        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择要发送的文件", "", "所有文件 (*)"
        )
        if file_path:
            self.send_file_requested.emit(self.current_receiver, file_path)

    def on_offline_files(self):
        """打开离线文件下载入口。"""
        self.offline_files_requested.emit()

    def on_send_broadcast(self):
        """发送系统公告"""
        content, ok = QInputDialog.getText(
            self, "发送系统公告", "请输入公告内容:",
            QLineEdit.EchoMode.Normal, ""
        )
        if ok and content.strip():
            # 通过信号通知业务逻辑层
            self.send_broadcast_requested.emit(content.strip())

    def on_create_user(self):
        """管理员/经理创建新用户。"""
        username, ok = QInputDialog.getText(
            self,
            "创建用户",
            "用户名:",
            QLineEdit.EchoMode.Normal,
            "",
        )
        if not ok:
            return

        username = username.strip()
        if not username:
            QMessageBox.warning(self, "输入错误", "用户名不能为空")
            return

        password, ok = QInputDialog.getText(
            self,
            "创建用户",
            "密码:",
            QLineEdit.EchoMode.Password,
            "",
        )
        if not ok:
            return

        password = password.strip()
        if not password:
            QMessageBox.warning(self, "输入错误", "密码不能为空")
            return

        if self.user_role == "Admin":
            role_label, ok = QInputDialog.getItem(
                self,
                "创建用户",
                "角色:",
                ["部门员工", "部门经理", "管理员"],
                0,
                False,
            )
            if not ok:
                return

            role_map = {
                "管理员": "Admin",
                "部门经理": "Manager",
                "部门员工": "Employee",
            }
            role = role_map.get(role_label, "Employee")

            if not self.available_departments:
                QMessageBox.warning(self, "缺少部门", "当前没有可选部门，请先创建部门。")
                return

            department, ok = QInputDialog.getItem(
                self,
                "创建用户",
                "部门:",
                self.available_departments,
                0,
                False,
            )
            if not ok:
                return
            department = (department or "").strip()
        elif self.user_role == "Manager":
            QMessageBox.information(
                self,
                "创建范围",
                "部门经理只能创建本部门员工账号。",
            )
            role = "Employee"
            department = self.user_department or "Default"
        else:
            QMessageBox.warning(self, "权限不足", "当前角色无创建用户权限")
            return

        self.create_user_requested.emit(username, password, role, department)

    def on_create_department(self):
        """管理员创建部门。"""
        if self.user_role != "Admin":
            QMessageBox.warning(self, "权限不足", "仅管理员可以创建部门")
            return

        department_name, ok = QInputDialog.getText(
            self,
            "创建部门",
            "部门名称:",
            QLineEdit.EchoMode.Normal,
            "",
        )
        if not ok:
            return

        normalized_department = (department_name or "").strip()
        if not normalized_department:
            QMessageBox.warning(self, "输入错误", "部门名称不能为空")
            return

        self.create_department_requested.emit(normalized_department)

    def set_available_departments(self, departments):
        normalized_departments = []
        for department in departments or []:
            normalized_department = str(department).strip()
            if normalized_department and normalized_department not in normalized_departments:
                normalized_departments.append(normalized_department)
        self.available_departments = normalized_departments

    def add_broadcast_message(self, sender, content):
        """在消息区域顶部添加广播消息（公告）"""
        safe_sender = html.escape(str(sender or "系统"))
        safe_content = html.escape(str(content or "")).replace("\n", "<br>")
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        html_block = f'''
        <div style="background-color: #e6f7ff; border-left: 4px solid #1890ff; 
                    padding: 8px; margin: 10px 0; border-radius: 4px;">
            <b>系统公告</b><br>
            <span style="color:#333;">发送方: {safe_sender} | 接收方: 全体用户 | 时间: {ts}</span><br>
            {safe_content}
        </div>
        '''
        cursor = self.message_display.textCursor()
        cursor.movePosition(cursor.MoveOperation.Start)
        cursor.insertHtml(html_block)
        cursor.insertBlock()

    def _format_receiver_label(self, receiver):
        if receiver is None:
            return "未知接收方"

        text = str(receiver).strip()
        if not text:
            return "未知接收方"

        if text.startswith("[部门群] "):
            department = text[len("[部门群] "):].strip() or "Default"
            return f"部门群:{department}"

        return text

    def add_message(self, sender, content, is_self=False, receiver=None, message_type="文本消息", timestamp=None):
        """在消息区域添加结构化消息卡片。"""
        align = "right" if is_self else "left"
        sender_color = "#1d5fd0" if is_self else "#333"
        bubble_bg = "#eaf2ff" if is_self else "#f3f4f6"
        ts = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sender_text = "我" if is_self else str(sender or "unknown")
        inferred_receiver = receiver
        if inferred_receiver is None:
            inferred_receiver = self.current_receiver if is_self else self.username

        receiver_text = self._format_receiver_label(inferred_receiver)
        self._message_seq += 1
        seq_text = f"#{self._message_seq:04d}"

        safe_sender = html.escape(sender_text)
        safe_receiver = html.escape(receiver_text)
        safe_type = html.escape(str(message_type or "文本消息"))
        safe_content = html.escape(str(content or "")).replace("\n", "<br>")
        content_len = len(str(content or ""))

        bar = self.message_display.verticalScrollBar()
        auto_scroll = (bar.maximum() - bar.value()) < 40

        html_block = f'''
        <div style="text-align:{align}; margin:8px 0;">
            <div style="display:inline-block; max-width:76%; background:{bubble_bg}; border-radius:10px; padding:8px 10px;">
                <div style="color:{sender_color}; font-weight:700;">{safe_type} {seq_text}</div>
                <div style="color:#444; font-size:12px; margin-top:4px;">发送方: {safe_sender} | 接收方: {safe_receiver}</div>
                <div style="color:#222; margin-top:6px; white-space:normal; word-break:break-all;">{safe_content}</div>
                <div style="color:#888; font-size:11px; margin-top:6px;">时间: {ts} | 长度: {content_len} 字符</div>
            </div>
        </div>
        '''
        self.message_display.append(html_block)

        if auto_scroll:
            bar.setValue(bar.maximum())

    def add_department_group(self, department, online_count=0, total_count=0):
        """添加或更新部门群节点。"""
        normalized_department = (department or "Default").strip() or "Default"
        group_item = self._department_nodes.get(normalized_department)

        if group_item is None:
            group_item = QTreeWidgetItem(self.contact_list)
            group_item.setExpanded(True)
            self._department_nodes[normalized_department] = group_item
            self._contact_department_count += 1

        if total_count > 0:
            label = f"{normalized_department} 部门群 ({online_count}/{total_count} 在线)"
        else:
            label = f"{normalized_department} 部门群"

        group_item.setText(0, label)
        receiver = f"[部门群] {normalized_department}"
        group_item.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {
                "type": "department",
                "receiver": receiver,
                "department": normalized_department,
            },
        )
        self._set_receiver_item(receiver, group_item, label)
        if total_count == 0:
            group_item.setForeground(0, QBrush(QColor("#8d8d8d")))
        elif online_count > 0:
            group_item.setForeground(0, QBrush(QColor("#2e7d32")))
        else:
            group_item.setForeground(0, QBrush(QColor("#8d8d8d")))
        self._update_contact_count()
        return group_item

    def add_department_user(self, department, username, role="Employee", online=False):
        """在指定部门节点下添加或更新用户节点。"""
        if not username:
            return

        normalized_department = (department or "Default").strip() or "Default"
        group_item = self._department_nodes.get(normalized_department)
        if group_item is None:
            group_item = self.add_department_group(normalized_department)
        user_item = None
        for idx in range(group_item.childCount()):
            child = group_item.child(idx)
            payload = child.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, dict) and payload.get("username") == username:
                user_item = child
                break

        status_text = "在线" if online else "离线"
        role_name = self._role_display_name(role)
        label = f"{username} [{status_text}] ({role_name})"

        if user_item is None:
            user_item = QTreeWidgetItem(group_item)
            self._contact_user_count += 1

        user_item.setText(0, label)
        user_item.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {
                "type": "user",
                "receiver": username,
                "username": username,
                "department": normalized_department,
                "role": role or "Employee",
                "online": bool(online),
            },
        )
        self._set_receiver_item(username, user_item, label)
        if online:
            user_item.setForeground(0, QBrush(QColor("#1565c0")))
        else:
            user_item.setForeground(0, QBrush(QColor("#9e9e9e")))
        self._update_contact_count()

    def add_contact(self, username):
        """兼容旧调用：添加联系人或部门群。"""
        if not username:
            return

        if isinstance(username, str) and username.startswith("[部门群] "):
            department = username[len("[部门群] "):].strip() or "Default"
            self.add_department_group(department)
            return

        self.add_department_user("Default", username, role="Employee", online=False)

    def apply_theme(self):
        """根据系统主题应用深色/浅色样式"""
        try:
            import darkdetect
            is_dark = darkdetect.isDark()
        except ImportError:
            is_dark = False
        
        if is_dark:
            self.setStyleSheet("""
                QMainWindow {
                    background-color: #2d2d2d;
                }
                QLabel#brandLabel {
                    font-size: 18px;
                    font-weight: 700;
                    color: #9fd3ff;
                    padding-bottom: 4px;
                }
                QLabel#metaLabel {
                    color: #bfbfbf;
                    font-size: 12px;
                }
                QLabel#chatTitle {
                    color: white;
                    font-size: 16px;
                    font-weight: 700;
                }
                QLabel#sectionTitle {
                    color: #e6e6e6;
                    font-size: 14px;
                    font-weight: 700;
                }
                QLabel#hintLabel {
                    color: #a0a0a0;
                    font-size: 12px;
                }
                QListWidget#offlineFilesList {
                    background-color: #2f2f2f;
                    border: 1px solid #555;
                    border-radius: 6px;
                    padding: 6px;
                }
                QFrame#offlineFileCard {
                    background-color: #3a3a3a;
                    border: 1px solid #5b5b5b;
                    border-radius: 6px;
                }
                QLabel#offlineFileName {
                    color: #f2f2f2;
                    font-size: 13px;
                    font-weight: 700;
                }
                QLabel#offlineFileMeta {
                    color: #c9c9c9;
                    font-size: 12px;
                }
                QTreeWidget, QTextEdit, QLineEdit {
                    background-color: #3c3c3c;
                    color: white;
                    border: 1px solid #555;
                    border-radius: 6px;
                    padding: 8px 10px;
                    font-size: 14px;
                }
                QLineEdit#messageInput {
                    padding: 10px 12px;
                    font-size: 15px;
                }
                QPushButton {
                    background-color: #4a86e8;
                    color: white;
                    border: none;
                    padding: 6px 12px;
                    border-radius: 4px;
                }
                QPushButton:hover {
                    background-color: #3a76d8;
                }
                QPushButton:pressed {
                    background-color: #2f63b6;
                }
            """)
        else:
            self.setStyleSheet("""
                QMainWindow {
                    background-color: #f0f0f0;
                }
                QLabel#brandLabel {
                    font-size: 18px;
                    font-weight: 700;
                    color: #1e4f7a;
                    padding-bottom: 4px;
                }
                QLabel#metaLabel {
                    color: #555;
                    font-size: 12px;
                }
                QLabel#chatTitle {
                    color: #1f2d3d;
                    font-size: 16px;
                    font-weight: 700;
                }
                QLabel#sectionTitle {
                    color: #2b3a4b;
                    font-size: 14px;
                    font-weight: 700;
                }
                QLabel#hintLabel {
                    color: #666;
                    font-size: 12px;
                }
                QListWidget#offlineFilesList {
                    background-color: #f5f7fb;
                    border: 1px solid #cfd6e3;
                    border-radius: 6px;
                    padding: 6px;
                }
                QFrame#offlineFileCard {
                    background-color: #ffffff;
                    border: 1px solid #d7dfea;
                    border-radius: 6px;
                }
                QLabel#offlineFileName {
                    color: #1f2d3d;
                    font-size: 13px;
                    font-weight: 700;
                }
                QLabel#offlineFileMeta {
                    color: #526275;
                    font-size: 12px;
                }
                QTreeWidget, QTextEdit, QLineEdit {
                    background-color: white;
                    color: black;
                    border: 1px solid #ccc;
                    border-radius: 6px;
                    padding: 8px 10px;
                    font-size: 14px;
                }
                QLineEdit#messageInput {
                    padding: 10px 12px;
                    font-size: 15px;
                }
                QPushButton {
                    background-color: #4a86e8;
                    color: white;
                    border: none;
                    padding: 6px 12px;
                    border-radius: 4px;
                }
                QPushButton:hover {
                    background-color: #3a76d8;
                }
                QPushButton:pressed {
                    background-color: #2f63b6;
                }
            """)