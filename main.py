import os
import sys
import socket
import logging
import ctypes

# Singleton Lock Check (Để tránh chạy nhiều bản cùng lúc)
_lock_socket = None
def check_single_instance():
    global _lock_socket
    try:
        _lock_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        _lock_socket.bind(('127.0.0.1', 65432))
        return True
    except socket.error:
        return False

# --- FORCE WORKING DIRECTORY ---
if getattr(sys, 'frozen', False):
    basedir = os.path.dirname(sys.executable)
else:
    basedir = os.path.dirname(os.path.abspath(__file__))
os.chdir(basedir)

# --- Logging Configuration ---
logging.basicConfig(
    filename="ssv_automation.log",
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    encoding="utf-8"
)

if __name__ == "__main__":
    logging.info("--- Application Starting ---")
    
    if not check_single_instance():
        try:
            ctypes.windll.user32.MessageBoxW(0, 
                "SSV Automation Tool hiện đang chạy.\n\nVui lòng kiểm tra khay hệ thống hoặc Task Manager.", 
                "SSV Automation System", 0x40 | 0x0)
        except:
            print("Application already running.")
        sys.exit(0)

    try:
        # Khởi động trực tiếp App chính
        from ui import SSVAutomationApp
        app = SSVAutomationApp()
        app.mainloop()

    except Exception as e:
        logging.error(f"CRITICAL STARTUP ERROR: {e}", exc_info=True)
        import tkinter as tk
        from tkinter import messagebox
        root_err = tk.Tk()
        root_err.withdraw()
        messagebox.showerror("Khởi động thất bại", f"Lỗi hệ thống:\n{str(e)}\n\nVui lòng báo lại hiền đệ tư vấn xử lý.")
        root_err.destroy()
        sys.exit(1)
    finally:
        if _lock_socket:
            _lock_socket.close()