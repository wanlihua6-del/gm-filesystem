# gui.py
import customtkinter as ctk
import os
import sys
import threading
import json
from tkinter import filedialog, messagebox
import tkinter.ttk as ttk

# Add project root to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from client.client_logic import ClientLogic
from client.transfer_manager import TransferManager

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("国密安全文件传输系统 V2.0")
        self.geometry("1100x700")

        self.client_logic = ClientLogic(
            log_callback=self.log,
            ui_update_callback=self.update_ui_from_thread
        )
        self.transfer_manager = None

        # Container to switch between login and main frames
        self.container = ctk.CTkFrame(self)
        self.container.pack(side="top", fill="both", expand=True)
        self.container.grid_rowconfigure(0, weight=1)
        self.container.grid_columnconfigure(0, weight=1)

        self.frames = {}
        self.show_frame("LoginFrame")

    def show_frame(self, page_name):
        """Shows a frame for the given page name."""
        if page_name in self.frames:
            frame = self.frames[page_name]
            frame.tkraise()
            return

        if page_name == "LoginFrame":
            frame = LoginFrame(parent=self.container, controller=self)
        elif page_name == "MainFrame":
            frame = MainFrame(parent=self.container, controller=self)
        else:
            return

        self.frames[page_name] = frame
        frame.grid(row=0, column=0, sticky="nsew")
        frame.tkraise()

    def log(self, message):
        if "MainFrame" in self.frames:
            self.frames["MainFrame"].log(message)

    def update_ui_from_thread(self, update_type, data=None):
        """Safely update UI from background threads."""
        if update_type == "login_success":
            self.transfer_manager = TransferManager(self.client_logic.client, self.client_logic.logger)
            self.client_logic.transfer_manager = self.transfer_manager # Link it
            self.show_frame("MainFrame")
            self.frames["MainFrame"].post_login_setup()
        elif update_type == "login_fail":
            messagebox.showerror("登录失败", data)
            if "LoginFrame" in self.frames:
                self.frames["LoginFrame"].enable_buttons()
        elif update_type == "register_success":
            messagebox.showinfo("注册成功", data)
            if "LoginFrame" in self.frames:
                self.frames["LoginFrame"].enable_buttons()
        elif update_type == "register_fail":
            messagebox.showerror("注册失败", data)
            if "LoginFrame" in self.frames:
                self.frames["LoginFrame"].enable_buttons()
        elif update_type == "user_list":
             if "MainFrame" in self.frames:
                self.frames["MainFrame"].update_user_list(data)
        elif update_type == "new_message":
             if "MainFrame" in self.frames:
                self.frames["MainFrame"].log(f"[M] {data['sender']}: {data['message']}")
        elif update_type == "task_update":
            if "MainFrame" in self.frames:
                self.frames["MainFrame"].update_task_list()
        elif update_type == "offline_files_list":
            if "MainFrame" in self.frames:
                self.frames["MainFrame"].update_inbox_list(data)
        elif update_type == "admin_user_list":
            if "MainFrame" in self.frames:
                self.frames["MainFrame"].update_admin_user_list(data)
        elif update_type == "admin_audit_logs":
            if "MainFrame" in self.frames:
                self.frames["MainFrame"].update_admin_audit_logs(data)


class LoginFrame(ctk.CTkFrame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        title = ctk.CTkLabel(self, text="国密安全文件传输系统", font=ctk.CTkFont(size=24, weight="bold"))
        title.grid(row=0, column=0, padx=30, pady=(30, 15))

        self.username_entry = ctk.CTkEntry(self, placeholder_text="用户名")
        self.username_entry.grid(row=1, column=0, padx=30, pady=15)

        self.password_entry = ctk.CTkEntry(self, placeholder_text="密码", show="*")
        self.password_entry.grid(row=2, column=0, padx=30, pady=15)
        
        self.role_entry = ctk.CTkEntry(self, placeholder_text="角色 (Admin/Staff, 注册时填写)")
        self.role_entry.grid(row=3, column=0, padx=30, pady=15)
        
        self.dept_entry = ctk.CTkEntry(self, placeholder_text="部门 (注册时填写)")
        self.dept_entry.grid(row=4, column=0, padx=30, pady=15)

        self.login_button = ctk.CTkButton(self, text="登录", command=self.login)
        self.login_button.grid(row=5, column=0, padx=30, pady=15)

        self.register_button = ctk.CTkButton(self, text="注册", command=self.register)
        self.register_button.grid(row=6, column=0, padx=30, pady=15)

    def login(self):
        self.disable_buttons()
        user = self.username_entry.get()
        pwd = self.password_entry.get()
        threading.Thread(target=self.controller.client_logic.login, args=(user, pwd), daemon=True).start()

    def register(self):
        self.disable_buttons()
        user = self.username_entry.get()
        pwd = self.password_entry.get()
        role = self.role_entry.get() or "Staff"
        dept = self.dept_entry.get() or "Default"
        threading.Thread(target=self.controller.client_logic.register, args=(user, pwd, role, dept), daemon=True).start()

    def disable_buttons(self):
        self.login_button.configure(state="disabled")
        self.register_button.configure(state="disabled")

    def enable_buttons(self):
        self.login_button.configure(state="normal")
        self.register_button.configure(state="normal")


class MainFrame(ctk.CTkFrame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        self.selected_users = []

        # Grid layout
        self.grid_columnconfigure(0, weight=1) # Contacts
        self.grid_columnconfigure(1, weight=3) # Main content (logs/chat)
        self.grid_columnconfigure(2, weight=1) # Task manager
        self.grid_rowconfigure(1, weight=1)

        # --- Panels ---
        self._setup_left_panel()
        self._setup_center_panel()
        self._setup_right_panel()


    def _setup_left_panel(self):
        # 1. Left Panel: User Info & Contacts
        left_panel = ctk.CTkFrame(self)
        left_panel.grid(row=0, column=0, rowspan=2, padx=10, pady=10, sticky="nsew")
        left_panel.grid_rowconfigure(2, weight=1)

        self.user_info_label = ctk.CTkLabel(left_panel, text="未登录", font=ctk.CTkFont(size=16, weight="bold"))
        self.user_info_label.grid(row=0, column=0, padx=10, pady=10)
        
        self.user_role_label = ctk.CTkLabel(left_panel, text="", font=ctk.CTkFont(size=12))
        self.user_role_label.grid(row=1, column=0, padx=10, pady=5)

        self.user_list_frame = ctk.CTkScrollableFrame(left_panel, label_text="在线用户")
        self.user_list_frame.grid(row=2, column=0, padx=10, pady=10, sticky="nsew")
        
        self.refresh_users_btn = ctk.CTkButton(left_panel, text="刷新用户", command=self.refresh_user_list)
        self.refresh_users_btn.grid(row=3, column=0, padx=10, pady=10)

    def _setup_center_panel(self):
        # 2. Center Panel: Will hold the tab view
        self.center_panel = ctk.CTkFrame(self)
        self.center_panel.grid(row=0, column=1, rowspan=2, padx=10, pady=10, sticky="nsew")
        self.center_panel.grid_rowconfigure(0, weight=1)
        self.center_panel.grid_columnconfigure(0, weight=1)

        # This will be populated after login
        self.tab_view = None

    def _setup_right_panel(self):
        # 3. Right Panel: File Transfer & Task Manager
        right_panel = ctk.CTkFrame(self)
        right_panel.grid(row=0, column=2, padx=10, pady=10, sticky="nsew")
        right_panel.grid_rowconfigure(1, weight=1)

        self.send_file_btn = ctk.CTkButton(right_panel, text="选择并发送文件", command=self.send_file)
        self.send_file_btn.grid(row=0, column=0, padx=10, pady=10, sticky="ew")

        self.task_list_frame = ctk.CTkScrollableFrame(right_panel, label_text="文件传输任务")
        self.task_list_frame.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")

        # 4. Bottom-Right Panel: Inbox for received files
        inbox_panel = ctk.CTkFrame(self)
        inbox_panel.grid(row=1, column=2, padx=10, pady=10, sticky="nsew")
        inbox_panel.grid_rowconfigure(0, weight=1)
        
        self.inbox_list_frame = ctk.CTkScrollableFrame(inbox_panel, label_text="文件收件箱")
        self.inbox_list_frame.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")

    def _create_main_tabs(self):
        """Creates the main content tabs."""
        self.tab_view = ctk.CTkTabview(self.center_panel)
        self.tab_view.grid(row=0, column=0, sticky="nsew")
        self.tab_view.add("消息日志")
        
        # --- Tab 1: Messaging and Logs ---
        chat_tab = self.tab_view.tab("消息日志")
        chat_tab.grid_rowconfigure(0, weight=1)
        chat_tab.grid_columnconfigure(0, weight=1)

        self.log_textbox = ctk.CTkTextbox(chat_tab, state="disabled", text_color="#00FF00", fg_color="#1D1D1D")
        self.log_textbox.grid(row=0, column=0, columnspan=2, padx=10, pady=10, sticky="nsew")

        self.msg_entry = ctk.CTkEntry(chat_tab, placeholder_text="选择用户后输入消息...")
        self.msg_entry.grid(row=1, column=0, padx=10, pady=10, sticky="ew")
        self.msg_entry.bind("<Return>", self.send_message)

        self.send_msg_btn = ctk.CTkButton(chat_tab, text="发送", width=80, command=self.send_message)
        self.send_msg_btn.grid(row=1, column=1, padx=10, pady=10)

    def _create_admin_tab(self):
        """Creates the Admin Panel tab if the user is an admin."""
        if not self.tab_view: return
        
        self.tab_view.add("管理员面板")
        admin_tab = self.tab_view.tab("管理员面板")
        admin_tab.grid_columnconfigure(0, weight=1)
        admin_tab.grid_rowconfigure(1, weight=1)

        # --- Admin: User Management ---
        user_mgmt_frame = ctk.CTkFrame(admin_tab)
        user_mgmt_frame.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        user_mgmt_frame.grid_columnconfigure(0, weight=1)

        user_mgmt_header = ctk.CTkFrame(user_mgmt_frame)
        user_mgmt_header.pack(fill="x", padx=5, pady=5)
        ctk.CTkLabel(user_mgmt_header, text="用户管理", font=ctk.CTkFont(weight="bold")).pack(side="left")
        ctk.CTkButton(user_mgmt_header, text="刷新用户", command=self._refresh_admin_users).pack(side="right")

        self.admin_user_tree = self._create_user_treeview(user_mgmt_frame)
        self.admin_user_tree.pack(expand=True, fill="both", padx=5, pady=5)

        # --- Admin: Audit Logs ---
        log_mgmt_frame = ctk.CTkFrame(admin_tab)
        log_mgmt_frame.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")
        log_mgmt_frame.grid_columnconfigure(0, weight=1)
        log_mgmt_frame.grid_rowconfigure(1, weight=1)

        log_mgmt_header = ctk.CTkFrame(log_mgmt_frame)
        log_mgmt_header.pack(fill="x", padx=5, pady=5)
        ctk.CTkLabel(log_mgmt_header, text="审计日志", font=ctk.CTkFont(weight="bold")).pack(side="left")
        ctk.CTkButton(log_mgmt_header, text="刷新日志", command=self._refresh_audit_logs).pack(side="right")

        self.audit_log_textbox = ctk.CTkTextbox(log_mgmt_frame, state="disabled")
        self.audit_log_textbox.pack(expand=True, fill="both", padx=5, pady=5)

    def _create_user_treeview(self, parent):
        style = ttk.Style()
        style.theme_use("default")
        style.configure("Treeview", 
            background="#2a2d2e",
            foreground="white",
            rowheight=25,
            fieldbackground="#343638",
            bordercolor="#343638",
            borderwidth=0)
        style.map('Treeview', background=[('selected', '#22559b')])
        style.configure("Treeview.Heading",
            background="#565b5e",
            foreground="white",
            relief="flat")
        style.map("Treeview.Heading",
            background=[('active', '#3484F0')])

        tree = ttk.Treeview(parent, columns=("ID", "Username", "Role", "Dept", "Status"), show='headings')
        tree.heading("ID", text="ID")
        tree.heading("Username", text="用户名")
        tree.heading("Role", text="角色")
        tree.heading("Dept", text="部门")
        tree.heading("Status", text="状态")

        tree.column("ID", width=50, anchor="center")
        tree.column("Username", width=150)
        tree.column("Role", width=100, anchor="center")
        tree.column("Dept", width=120)
        tree.column("Status", width=80, anchor="center")
        return tree

    def post_login_setup(self):
        """Called after login to set up the main view."""
        user_info = self.controller.client_logic.user_info
        self.user_info_label.configure(text=f"用户: {user_info['username']}")
        self.user_role_label.configure(text=f"角色: {user_info['role']} | 部门: {user_info['department']}")
        
        # Create UI elements
        self._create_main_tabs()
        if user_info['role'] == 'Admin':
            self._create_admin_tab()
            self._refresh_admin_users()
            self._refresh_audit_logs()

        self.refresh_user_list()
        self.update_task_list() # Start periodic updates

    def log(self, message):
        if not self.log_textbox: return
        self.log_textbox.configure(state="normal")
        self.log_textbox.insert("end", message + "\n")
        self.log_textbox.configure(state="disabled")
        self.log_textbox.see("end")

    def update_user_list(self, users):
        for widget in self.user_list_frame.winfo_children():
            widget.destroy()

        self.selected_users = []
        for user in users:
            if user['username'] == self.controller.client_logic.user_info['username']:
                continue
            
            var = ctk.StringVar(value="off")
            checkbox = ctk.CTkCheckBox(self.user_list_frame, text=f"{user['username']} ({'在线' if user['online'] else '离线'})",
                                       variable=var, onvalue=user['username'], offvalue="off",
                                       command=self.toggle_user_selection)
            checkbox.pack(anchor="w", padx=10, pady=2)

    def toggle_user_selection(self):
        self.selected_users = []
        for child in self.user_list_frame.winfo_children():
            if isinstance(child, ctk.CTkCheckBox):
                if child.get() != "off":
                    self.selected_users.append(child.get())
        self.log(f"已选择用户: {', '.join(self.selected_users)}")

    def refresh_user_list(self):
        self.controller.client_logic.get_user_list()

    def send_message(self, event=None):
        msg = self.msg_entry.get()
        if not msg: return
        if not self.selected_users:
            messagebox.showwarning("提示", "请先选择一个或多个用户")
            return
        
        self.controller.client_logic.send_message(self.selected_users, msg)
        self.log(f"[Me -> {','.join(self.selected_users)}]: {msg}")
        self.msg_entry.delete(0, "end")

    def send_file(self):
        if not self.selected_users:
            messagebox.showwarning("提示", "请先选择一个或多个目标用户")
            return
        
        filepath = filedialog.askopenfilename()
        if not filepath:
            return
            
        self.controller.client_logic.start_file_transfer(self.selected_users, filepath)
        self.log(f"开始文件传输任务: {os.path.basename(filepath)} -> {','.join(self.selected_users)}")

    def update_task_list(self):
        if not self.controller.transfer_manager:
            return
            
        for widget in self.task_list_frame.winfo_children():
            widget.destroy()

        tasks = self.controller.transfer_manager.tasks
        if not tasks:
            ctk.CTkLabel(self.task_list_frame, text="无传输任务").pack()
        
        for task_id, task in tasks.items():
            task_frame = ctk.CTkFrame(self.task_list_frame)
            task_frame.pack(fill="x", pady=5)
            
            progress = task.progress / task.file_size if task.file_size > 0 else 0
            
            label = ctk.CTkLabel(task_frame, text=f"{task.filename[:15]}... ({task.status})")
            label.pack(side="left", padx=5)
            
            prog_bar = ctk.CTkProgressBar(task_frame, width=100)
            prog_bar.set(progress)
            prog_bar.pack(side="left", padx=5)

            if task.status == "running":
                ctk.CTkButton(task_frame, text="暂停", width=40, command=lambda t=task: t.pause()).pack(side="right")
            elif task.status == "paused":
                ctk.CTkButton(task_frame, text="继续", width=40, command=lambda t=task: t.resume()).pack(side="right")
            
            ctk.CTkButton(task_frame, text="取消", width=40, fg_color="red", command=lambda t=task: t.cancel()).pack(side="right")

        # Schedule next update
        self.after(1000, self.update_task_list)

    def update_inbox_list(self, files):
        """Populates the inbox list with files to be downloaded."""
        for widget in self.inbox_list_frame.winfo_children():
            widget.destroy()

        if not files:
            ctk.CTkLabel(self.inbox_list_frame, text="收件箱为空").pack()
            return

        for file_info in files:
            inbox_item_frame = ctk.CTkFrame(self.inbox_list_frame)
            inbox_item_frame.pack(fill="x", pady=5, padx=5)
            
            label_text = f"{file_info['filename']}\nFrom: {file_info['from_user']}"
            label = ctk.CTkLabel(inbox_item_frame, text=label_text, justify="left")
            label.pack(side="left", padx=5, expand=True, fill="x")

            download_btn = ctk.CTkButton(
                inbox_item_frame,
                text="下载",
                width=60,
                command=lambda f_id=file_info['id']: self.controller.client_logic.download_file(f_id)
            )
            download_btn.pack(side="right", padx=5)

    def _refresh_admin_users(self):
        self.controller.client_logic.get_all_users_for_admin()

    def _refresh_audit_logs(self):
        self.controller.client_logic.get_audit_logs()

    def update_admin_user_list(self, users):
        """Populates the admin user treeview with all users."""
        for i in self.admin_user_tree.get_children():
            self.admin_user_tree.delete(i)
        
        for user in users:
            status = "在线" if user['online'] else "离线"
            self.admin_user_tree.insert("", "end", values=(
                user['id'],
                user['username'],
                user['role'],
                user['department'],
                status
            ))

    def update_admin_audit_logs(self, logs):
        """Populates the audit log textbox."""
        self.audit_log_textbox.configure(state="normal")
        self.audit_log_textbox.delete("1.0", "end")
        
        log_text = ""
        for log in logs:
            log_text += f"[{log['timestamp']}] User: {log['username']} (ID: {log['user_id']}) | Action: {log['action']} | Details: {log['details']}\n"
            
        self.audit_log_textbox.insert("1.0", log_text)
        self.audit_log_textbox.configure(state="disabled")

if __name__ == "__main__":
    app = App()
    app.mainloop()
