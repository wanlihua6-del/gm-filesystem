# run_client.py
import sys
import os

# 将项目根目录添加到 Python 路径中，以便能够找到 client 包
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from client.gui_main import App

if __name__ == "__main__":
    app = App()
    app.mainloop()
