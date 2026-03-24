"""
GUI 快速测试脚本

用于验证 GUI 界面的基本功能
"""

import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("国密安全文件传输系统 - GUI 测试")
print("=" * 60)

print("\n【测试步骤】")
print("1. 确保服务器已启动：python server/server.py")
print("2. 运行 GUI: python gui.py")
print("3. 在 GUI 界面中:")
print("   - 输入用户名和密码")
print("   - 点击'注册'按钮（新用户）")
print("   - 或点击'登录'按钮（已有用户）")
print("   - 登录后应该看到主界面，不会卡死")
print("\n【修复内容】")
print("✓ 注册/登录操作移至后台线程")
print("✓ 刷新用户列表使用后台线程")
print("✓ 获取公钥使用同步等待方式")
print("✓ 文件发送在后台线程执行")
print("✓ 所有 UI 更新通过 root.after() 安全调用")
print("\n【预期结果】")
print("- 点击注册/登录按钮后界面保持响应")
print("- 不会出现'未响应'或卡死现象")
print("- 登录成功后显示主界面和用户列表")
print("- 可以正常选择并发送文件")

print("\n" + "=" * 60)
print("现在请运行：python gui.py")
print("=" * 60)
