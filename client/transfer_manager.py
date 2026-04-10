# client/transfer_manager.py
import os
import threading
import time
import uuid

CHUNK_SIZE = 4096  # 4KB per chunk

class TransferTask:
    """Represents a single file transfer task."""
    def __init__(self, task_id, filepath, targets, client_socket, logger):
        self.task_id = task_id
        self.filepath = filepath
        self.filename = os.path.basename(filepath)
        self.file_size = os.path.getsize(filepath)
        self.targets = targets
        self.client_socket = client_socket
        self.logger = logger
        
        self.status = "pending"  # pending, running, paused, completed, cancelled, error
        self.progress = 0
        self.thread = None
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()

    def _safe_send_control(self, message: str):
        """发送控制消息，避免连接异常导致线程二次崩溃。"""
        try:
            self.client_socket.sendall(message.encode())
        except Exception as send_error:
            self.logger.warning(f"Task {self.task_id}: 控制消息发送失败: {send_error}")

    def _run(self):
        """The core logic for sending a file in chunks."""
        self.status = "running"
        self.logger.info(f"Task {self.task_id}: Starting transfer of {self.filename} to {self.targets}")
        
        try:
            with open(self.filepath, "rb") as f:
                chunk_index = 0
                while self.progress < self.file_size:
                    if self.stop_event.is_set():
                        self.status = "cancelled"
                        # Inform the server about cancellation
                        cancel_msg = f"TX_CANCEL|{self.task_id}\n"
                        self._safe_send_control(cancel_msg)
                        self.logger.info(f"Task {self.task_id}: Cancelled.")
                        return

                    if self.pause_event.is_set():
                        self.status = "paused"
                        time.sleep(0.5)
                        continue

                    self.status = "running"
                    chunk = f.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    
                    # Protocol: FILE_CHUNK|task_id|chunk_index|chunk_hex\n
                    chunk_hex = chunk.hex()
                    message = f"FILE_CHUNK|{self.task_id}|{chunk_index}|{chunk_hex}\n"
                    self.client_socket.sendall(message.encode())
                    
                    self.progress += len(chunk)
                    chunk_index += 1
                    time.sleep(0.01) # Avoid overwhelming the network

            if self.progress == self.file_size:
                self.status = "completed"
                self.logger.info(f"Task {self.task_id}: Transfer completed successfully.")
                # Inform the server about completion
                complete_msg = f"TX_COMPLETE|{self.task_id}\n"
                self._safe_send_control(complete_msg)
        except Exception as e:
            self.status = "error"
            self.logger.error(f"Task {self.task_id}: Error during transfer: {e}")
            # Inform the server about the error
            error_msg = f"TX_ERROR|{self.task_id}|{e}\n"
            self._safe_send_control(error_msg)

    def start(self):
        """Starts the file transfer in a new thread."""
        if self.status == "pending":
            self.thread = threading.Thread(target=self._run)
            self.thread.daemon = True
            self.thread.start()
            return True
        return False

    def pause(self):
        """Pauses the transfer."""
        if self.status == "running":
            self.pause_event.set()
            self.logger.info(f"Task {self.task_id}: Pausing transfer.")

    def resume(self):
        """Resumes a paused transfer."""
        if self.status == "paused":
            self.pause_event.clear()
            self.logger.info(f"Task {self.task_id}: Resuming transfer.")

    def cancel(self):
        """Cancels the transfer."""
        if self.status in ["running", "paused", "pending"]:
            self.stop_event.set()
            self.logger.info(f"Task {self.task_id}: Cancelling transfer.")

class TransferManager:
    """Manages all file transfer tasks for a client."""
    def __init__(self, client_socket, logger):
        self.client_socket = client_socket
        self.logger = logger
        self.tasks = {}  # {task_id: TransferTask}

    def start_new_transfer(self, filepath, targets, file_hash):
        """Initiates a new file transfer task."""
        task_id = str(uuid.uuid4())
        task = TransferTask(task_id, filepath, targets, self.client_socket, self.logger)
        
        # Protocol: FILE_INIT|task_id|filename|file_size|file_hash|targets\n
        targets_str = ",".join(targets)
        init_msg = f"FILE_INIT|{task.task_id}|{task.filename}|{task.file_size}|{file_hash}|{targets_str}\n"
        
        self.client_socket.sendall(init_msg.encode())
        self.logger.info(f"Sent FILE_INIT for task {task_id}")
        
        # The server should respond with TX_START|task_id if it's ready
        # This part will be handled in the main client message loop
        self.tasks[task_id] = task
        return task_id

    def get_task(self, task_id):
        return self.tasks.get(task_id)

    def handle_server_command(self, command):
        """Handles transfer-related commands from the server."""
        parts = command.split("|")
        cmd_type = parts[0]
        task_id = parts[1]

        task = self.get_task(task_id)
        if not task:
            self.logger.warning(f"Received command '{cmd_type}' for unknown task {task_id}")
            return

        if cmd_type == "TX_START":
            self.logger.info(f"Server confirmed start for task {task_id}. Starting transfer.")
            task.start()
        elif cmd_type == "TX_REJECT":
            reason = parts[2] if len(parts) > 2 else "No reason given"
            task.status = "error"
            task.logger.error(f"Task {task_id} rejected by server: {reason}")
        else:
            self.logger.warning(f"Unhandled server command: {command}")

    def list_tasks(self):
        """List all current transfer tasks and their status."""
        if not self.tasks:
            print("No active file transfers.")
            return

        print("\n--- File Transfer Tasks ---")
        for task_id, task in self.tasks.items():
            progress_percent = (task.progress / task.file_size * 100) if task.file_size > 0 else 0
            print(
                f"  ID: {task_id[:8]}... | "
                f"File: {task.filename} | "
                f"Status: {task.status.upper()} | "
                f"Progress: {progress_percent:.2f}%"
            )
        print("---------------------------\n")
