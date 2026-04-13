"""
SSV Automation Tool - Main UI  [NEW LAYOUT V14 - Dark/Light Theme]
Author: Luong Tuan Long / 700031 / IT Process Tech GT
Member: Nguyen Ly Huynh / 700301 / Photo Team
Build: 2026-04-13  (rgba-free, customtkinter compatible)
"""
import customtkinter as ctk
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from recorder import ActionRecorder
from player import ActionPlayer
from smart_player import SmartPlayer
from profile_manager import ProfileManager
from overlay import RecordingOverlay, ControlBar, PointPicker
from screen_checkpoint import capture_region, image_to_base64
from PIL import Image, ImageTk, ImageDraw, ImageGrab
import threading
import time
import os
import sys
import shutil
import json
import logging
from datetime import datetime, timedelta
from pynput import keyboard
import pyautogui
import pystray
from pystray import MenuItem as item
from PIL import Image

# ── TASKBAR ICON FIX (Windows) ──
import ctypes
try:
    myappid = 'ssv.automation.tool.v1' 
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
except:
    pass

def safe_askdirectory(initial_dir, title):
    result = [""]
    def worker():
        import tkinter as tk
        from tkinter import filedialog
        r = tk.Tk()
        r.withdraw()
        r.attributes("-topmost", True)
        r.update()
        res = filedialog.askdirectory(parent=r, initialdir=initial_dir, title=title)
        r.destroy()
        if res: result[0] = res
    t = threading.Thread(target=worker)
    t.start()
    t.join()
    return result[0]

def safe_askopenfilename(initial_dir, title, filetypes):
    result = [""]
    def worker():
        import tkinter as tk
        from tkinter import filedialog
        r = tk.Tk()
        r.withdraw()
        r.attributes("-topmost", True)
        r.update()
        res = filedialog.askopenfilename(parent=r, initialdir=initial_dir, title=title, filetypes=filetypes)
        r.destroy()
        if res: result[0] = res
    t = threading.Thread(target=worker)
    t.start()
    t.join()
    return result[0]


class SetupAppDialog(ctk.CTkToplevel):
    pass

class DateTimePicker(ctk.CTkToplevel):
    def __init__(self, parent, initial_dt_str=None):
        super().__init__(parent)
        self.title("Select Date & Time")
        self.geometry("380x300")
        self.grab_set()
        self.resizable(False, False)
        
        self.result = None
        try:
            now = datetime.strptime(initial_dt_str, "%Y-%m-%d %H:%M:%S") if initial_dt_str else datetime.now()
        except:
            now = datetime.now()
        
        # Layout
        self.grid_columnconfigure((0, 1, 2), weight=1)
        
        ctk.CTkLabel(self, text="Year").grid(row=0, column=0, pady=(15, 0))
        self.year = ctk.CTkComboBox(self, values=[str(y) for y in range(2024, 2031)], width=90)
        self.year.set(str(now.year))
        self.year.grid(row=1, column=0, padx=5)
        
        ctk.CTkLabel(self, text="Month").grid(row=0, column=1, pady=(15, 0))
        self.month = ctk.CTkComboBox(self, values=[f"{m:02d}" for m in range(1, 13)], width=70)
        self.month.set(f"{now.month:02d}")
        self.month.grid(row=1, column=1, padx=5)
        
        ctk.CTkLabel(self, text="Day").grid(row=0, column=2, pady=(15, 0))
        self.day = ctk.CTkComboBox(self, values=[f"{d:02d}" for d in range(1, 32)], width=70)
        self.day.set(f"{now.day:02d}")
        self.day.grid(row=1, column=2, padx=5)
        
        ctk.CTkLabel(self, text="Hour").grid(row=2, column=0, pady=(20, 0))
        self.hour = ctk.CTkComboBox(self, values=[f"{h:02d}" for h in range(24)], width=70)
        self.hour.set(f"{now.hour:02d}")
        self.hour.grid(row=3, column=0, padx=5)
        
        ctk.CTkLabel(self, text="Minute").grid(row=2, column=1, pady=(20, 0))
        self.minute = ctk.CTkComboBox(self, values=[f"{m:02d}" for m in range(60)], width=70)
        self.minute.set(f"{now.minute:02d}")
        self.minute.grid(row=3, column=1, padx=5)
        
        ctk.CTkLabel(self, text="Second").grid(row=2, column=2, pady=(20, 0))
        self.second = ctk.CTkComboBox(self, values=[f"{s:02d}" for s in range(60)], width=70)
        self.second.set(f"{now.second:02d}")
        self.second.grid(row=3, column=2, padx=5)
        
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.grid(row=4, column=0, columnspan=3, pady=25)
        
        ctk.CTkButton(btn_frame, text="OK", width=100, command=self._on_ok,
                       fg_color="#2ecc71", hover_color="#27ae60").pack(side="left", padx=10)
        ctk.CTkButton(btn_frame, text="Cancel", width=100, command=self.destroy,
                       fg_color="#e74c3c", hover_color="#c0392b").pack(side="left", padx=10)
        
    def _on_ok(self):
        self.result = f"{self.year.get()}-{self.month.get()}-{self.day.get()} {self.hour.get()}:{self.minute.get()}:{self.second.get()}"
        self.destroy()

    def get_result(self):
        self.master.wait_window(self)
        return self.result

class WeekdayPicker(ctk.CTkToplevel):
    def __init__(self, parent, initial_days=None):
        super().__init__(parent)
        self.title("Select Active Days")
        self.geometry("250x380")
        self.grab_set()
        self.resizable(False, False)
        
        self.result = list(initial_days) if initial_days is not None else [0, 1, 2, 3, 4, 5, 6]
        self.vars = []
        
        days_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        
        ctk.CTkLabel(self, text="Select days to run:", font=("Helvetica", 11, "bold")).pack(pady=10)
        
        for i, name in enumerate(days_names):
            v = tk.BooleanVar(value=(i in self.result))
            self.vars.append(v)
            cb = ctk.CTkCheckBox(self, text=name, variable=v)
            cb.pack(pady=5, padx=20, anchor="w")
            
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=20)
        
        ctk.CTkButton(btn_frame, text="OK", width=80, command=self._on_ok).pack(side="left", padx=10)
        ctk.CTkButton(btn_frame, text="Cancel", width=80, command=self.destroy).pack(side="left", padx=10)

    def _on_ok(self):
        self.result = [i for i, v in enumerate(self.vars) if v.get()]
        if not self.result:
            messagebox.showwarning("Warning", "Please select at least one day.")
            return
        self.destroy()

class FrequencyPicker(ctk.CTkToplevel):
    def __init__(self, parent, initial_value="Daily"):
        super().__init__(parent)
        self.title("Select Frequency")
        self.geometry("300x180")
        self.grab_set()
        self.resizable(False, False)
        
        self.result = None
        self.freqs = ["Once", "Hourly", "Every X Hours", "Daily", "Weekly", "Monthly"]
        
        ctk.CTkLabel(self, text="Select Frequency:", font=("Helvetica", 11, "bold")).pack(pady=(20, 10))
        
        self.option_menu = ctk.CTkOptionMenu(self, values=self.freqs, width=200)
        self.option_menu.set(initial_value if initial_value in self.freqs else "Daily")
        self.option_menu.pack(pady=10)
        
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=20)
        
        ctk.CTkButton(btn_frame, text="OK", width=80, command=self._on_ok,
                       fg_color="#2ecc71", hover_color="#27ae60").pack(side="left", padx=10)
        ctk.CTkButton(btn_frame, text="Cancel", width=80, command=self.destroy,
                       fg_color="#e74c3c", hover_color="#c0392b").pack(side="left", padx=10)
        
    def _on_ok(self):
        self.result = self.option_menu.get()
        self.destroy()

    def get_result(self):
        self.master.wait_window(self)
        return self.result

class ModernInputDialog(ctk.CTkToplevel):
    def __init__(self, parent, title="Input", prompt="Enter value:", initial_value="", value_type=str):
        super().__init__(parent)
        self.title(title)
        self.geometry("400x240")
        self._center_on_parent()
        self.resizable(False, False)
        self.value_type = value_type
        self.result = None

        # Main container
        self.main_frame = ctk.CTkFrame(self, corner_radius=15, border_width=2, border_color="#1f6aa5")
        self.main_frame.pack(fill="both", expand=True, padx=10, pady=10)

        # Label - explicitly use simple font tuple for stability
        self.label = ctk.CTkLabel(self.main_frame, text=prompt, font=("Helvetica", 14, "bold"))
        self.label.pack(pady=(25, 10))

        # Entry with explicit font and safety properties
        self.entry = ctk.CTkEntry(self.main_frame, width=320, height=35, corner_radius=10, 
                                   border_color="#3b8ed0", font=("Helvetica", 13))
        self.entry.insert(0, str(initial_value))
        self.entry.pack(pady=10)

        # Button Frame
        self.btn_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.btn_frame.pack(pady=(15, 20))

        # OK Button
        self.ok_btn = ctk.CTkButton(self.btn_frame, text="Confirm", width=110, height=34, corner_radius=8,
                                     fg_color="#1d8348", text_color="#ffffff", hover_color="#145a32",
                                     font=("Helvetica", 12, "bold"), command=self._on_ok)
        self.ok_btn.pack(side="left", padx=10)

        # Cancel Button
        self.cancel_btn = ctk.CTkButton(self.btn_frame, text="Cancel", width=110, height=34, corner_radius=8,
                                         fg_color="#333333", text_color="#ffffff", hover_color="#444444",
                                         font=("Helvetica", 12), command=self.destroy)
        self.cancel_btn.pack(side="left", padx=10)

        # Bindings
        self.bind("<Return>", lambda e: self._on_ok())
        self.bind("<Escape>", lambda e: self.destroy())

        # Final show tasks
        self.update_idletasks()
        self.after(50, lambda: self._final_setup())

    def _final_setup(self):
        """Finalize layout and focus safely after window is mapped."""
        try:
            self.entry.focus_force()
            self.entry.select_range(0, 'end')
            self.grab_set()
            self.lift()
        except: pass

    def _center_on_parent(self):
        self.update_idletasks()
        try:
            parent = self.master
            x = parent.winfo_x() + (parent.winfo_width() // 2) - (self.winfo_width() // 2)
            y = parent.winfo_y() + (parent.winfo_height() // 2) - (self.winfo_height() // 2)
            self.geometry(f"+{x}+{y}")
        except:
            pass

    def _on_ok(self):
        val = self.entry.get()
        try:
            if self.value_type == int:
                self.result = int(val)
            elif self.value_type == float:
                self.result = float(val)
            else:
                self.result = str(val)
            self.destroy()
        except ValueError:
            messagebox.showwarning("Input Error", f"Please enter a valid value ({self.value_type.__name__}).")

    def get_result(self):
        self.master.wait_window(self)
        return self.result

class TimePicker(ctk.CTkToplevel):
    def __init__(self, parent, initial_time_str="12:00:00", title="Select Time", hourly_mode=False):
        super().__init__(parent)
        self.title(title)
        self.geometry("350x220")
        self.grab_set()
        self.resizable(False, False)
        
        self.result = None
        self.hourly_mode = hourly_mode
        
        try:
            if initial_time_str.startswith(":"):
                h, m, s = 0, int(initial_time_str[1:]), 0
            else:
                parts = initial_time_str.split(':')
                h = int(parts[0]) if len(parts) > 0 else 12
                m = int(parts[1]) if len(parts) > 1 else 0
                s = int(parts[2]) if len(parts) > 2 else 0
        except:
            h, m, s = 12, 0, 0
        
        self.grid_columnconfigure((0, 1, 2), weight=1)
        
        if not hourly_mode:
            ctk.CTkLabel(self, text="Hour", font=("Helvetica", 12, "bold")).grid(row=0, column=0, pady=(15, 5))
            self.hour_menu = ctk.CTkComboBox(self, values=[f"{i:02d}" for i in range(24)], width=80)
            self.hour_menu.set(f"{h:02d}")
            self.hour_menu.grid(row=1, column=0, padx=10)
            
            ctk.CTkLabel(self, text="Minute", font=("Helvetica", 12, "bold")).grid(row=0, column=1, pady=(15, 5))
            self.min_menu = ctk.CTkComboBox(self, values=[f"{i:02d}" for i in range(60)], width=80)
            self.min_menu.set(f"{m:02d}")
            self.min_menu.grid(row=1, column=1, padx=10)
            
            ctk.CTkLabel(self, text="Second", font=("Helvetica", 12, "bold")).grid(row=0, column=2, pady=(15, 5))
            self.sec_menu = ctk.CTkComboBox(self, values=[f"{i:02d}" for i in range(60)], width=80)
            self.sec_menu.set(f"{s:02d}")
            self.sec_menu.grid(row=1, column=2, padx=10)
        else:
            self.geometry("200x200")
            self.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(self, text="Minute", font=("Helvetica", 12, "bold")).grid(row=0, column=0, pady=(15, 5))
            self.min_menu = ctk.CTkComboBox(self, values=[f"{i:02d}" for i in range(60)], width=100)
            self.min_menu.set(f"{m:02d}")
            self.min_menu.grid(row=1, column=0, padx=10)

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.grid(row=2, column=0, columnspan=3 if not hourly_mode else 1, pady=30)
        
        ctk.CTkButton(btn_frame, text="Confirm", width=100, command=self._on_ok,
                       fg_color="#2ecc71", hover_color="#27ae60", font=("Helvetica", 11, "bold")).pack(side="left", padx=10)
        ctk.CTkButton(btn_frame, text="Cancel", width=100, command=self.destroy,
                       fg_color="#e74c3c", hover_color="#c0392b").pack(side="left", padx=10)
        
    def _on_ok(self):
        if self.hourly_mode:
            self.result = f":{self.min_menu.get()}"
        else:
            self.result = f"{self.hour_menu.get()}:{self.min_menu.get()}:{self.sec_menu.get()}"
        self.destroy()

    def get_result(self):
        self.master.wait_window(self)
        return self.result

# Checkpoint classes
class ExcelEditDialog(ctk.CTkToplevel):
    def __init__(self, parent, initial_data, templates):
        super().__init__(parent)
        self.title("Edit Excel Export Step")
        self.geometry("450x500")
        self.after(10, self._center_on_parent)
        self.grab_set()
        self.resizable(False, False)
        self.result = None
        
        main_f = ctk.CTkFrame(self, corner_radius=15, border_width=2, border_color="#1e8449")
        main_f.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Row: Filename
        ctk.CTkLabel(main_f, text="Save Filename:", font=("Helvetica", 12, "bold")).pack(pady=(15, 2))
        self.fn_entry = ctk.CTkEntry(main_f, width=350, placeholder_text="e.g. Result_{DATETIME}.xlsx", font=("Helvetica", 11))
        self.fn_entry.insert(0, initial_data.get('filename', ''))
        self.fn_entry.pack(pady=(0, 10))
        
        # Row: Mode
        ctk.CTkLabel(main_f, text="Selection Mode:", font=("Helvetica", 12, "bold")).pack(pady=(5, 2))
        self.mode_var = tk.StringVar(value=initial_data.get('select_mode', 'Shift+End'))
        self.mode_combo = ctk.CTkOptionMenu(
            main_f, variable=self.mode_var,
            values=["Shift+End", "Shift+PageDown Loop", "Direct Click"],
            width=350, font=("Helvetica", 11),
            command=self._on_mode_change
        )
        self.mode_combo.pack(pady=(0, 5))

        # Row: PageDown count (chỉ hiện khi mode = Shift+PageDown Loop)
        self.pgdn_frame = ctk.CTkFrame(main_f, fg_color="transparent")
        self.pgdn_frame.pack(pady=(0, 5))
        ctk.CTkLabel(self.pgdn_frame, text="Số lần PageDown mỗi batch:", font=("Helvetica", 11)).pack(side="left", padx=(0, 8))
        self.pgdn_entry = ctk.CTkEntry(self.pgdn_frame, width=60, font=("Helvetica", 11))
        self.pgdn_entry.insert(0, str(initial_data.get('pagedown_count', 20)))
        self.pgdn_entry.pack(side="left")
        ctk.CTkLabel(self.pgdn_frame, text="lần", font=("Helvetica", 11)).pack(side="left", padx=(4, 0))
        # Ẩn/hiện tuỳ mode
        self._on_mode_change(self.mode_var.get())
        
        # Row: Template
        ctk.CTkLabel(main_f, text="Excel Template:", font=("Helvetica", 12, "bold")).pack(pady=(5, 2))
        self.template_var = tk.StringVar(value=initial_data.get('template_file', 'None'))
        self.template_combo = ctk.CTkOptionMenu(main_f, variable=self.template_var, values=templates, width=350, font=("Helvetica", 11))
        self.template_combo.pack(pady=(0, 10))
        
        # Row: Folder
        ctk.CTkLabel(main_f, text="Export Directory:", font=("Helvetica", 12, "bold")).pack(pady=(5, 2))
        f_frame = ctk.CTkFrame(main_f, fg_color="transparent")
        f_frame.pack(pady=(0, 15))
        self.folder_var = tk.StringVar(value=initial_data.get('export_dir', ''))
        self.folder_entry = ctk.CTkEntry(f_frame, textvariable=self.folder_var, width=260, font=("Helvetica", 11))
        self.folder_entry.pack(side="left", padx=(0, 5))
        ctk.CTkButton(f_frame, text="Browse...", width=80, command=self.browse_folder, font=("Helvetica", 11)).pack(side="left")
        
        # Buttons
        btn_f = ctk.CTkFrame(main_f, fg_color="transparent")
        btn_f.pack(pady=10)
        ctk.CTkButton(btn_f, text="Save Changes", width=120, fg_color="#2ecc71", hover_color="#27ae60", command=self._on_save, font=("Helvetica", 11, "bold")).pack(side="left", padx=10)
        ctk.CTkButton(btn_f, text="Cancel", width=120, fg_color="#e74c3c", hover_color="#c0392b", command=self.destroy, font=("Helvetica", 11)).pack(side="left", padx=10)

    def _on_mode_change(self, value):
        """Hiện/ẩn field PageDown count tuỳ theo mode được chọn."""
        if value == "Shift+PageDown Loop":
            self.pgdn_frame.pack(pady=(0, 5))
        else:
            self.pgdn_frame.pack_forget()

    def _center_on_parent(self):
        self.update_idletasks()
        try:
            parent = self.master
            x = parent.winfo_x() + (parent.winfo_width() // 2) - (self.winfo_width() // 2)
            y = parent.winfo_y() + (parent.winfo_height() // 2) - (self.winfo_height() // 2)
            self.geometry(f"+{x}+{y}")
        except: pass

    def browse_folder(self):
        d = safe_askdirectory(self.folder_var.get(), "Select Directory")
        if d: self.folder_var.set(d)
        self.lift()
        self.focus_force()

    def _on_save(self):
        mode = self.mode_var.get()
        try:
            pgdn_count = int(self.pgdn_entry.get())
            if pgdn_count < 1: pgdn_count = 1
        except ValueError:
            pgdn_count = 20
        self.result = {
            "filename": self.fn_entry.get(),
            "select_mode": mode,
            "template_file": self.template_var.get(),
            "export_dir": self.folder_var.get(),
            "auto_select": (mode in ("Shift+End", "Shift+PageDown Loop")),
            "pagedown_count": pgdn_count,
        }
        self.destroy()

    def get_result(self):
        self.master.wait_window(self)
        return self.result

# Checkpoint Edit Dialog
class CheckpointEditDialog(ctk.CTkToplevel):
    def __init__(self, parent, title, action_data):
        super().__init__(parent)
        self.title(title)
        self.geometry("400x280")
        self.grab_set()
        self.resizable(False, False)
        self.result = None
        
        main_f = ctk.CTkFrame(self, corner_radius=15, border_width=2, border_color="#3498db")
        main_f.pack(fill="both", expand=True, padx=10, pady=10)
        
        ctk.CTkLabel(main_f, text=title, font=("Helvetica", 14, "bold")).pack(pady=10)
        
        # Timeout
        ctk.CTkLabel(main_f, text="Max Timeout (seconds):", font=("Helvetica", 11)).pack(pady=(10, 2))
        self.timeout_entry = ctk.CTkEntry(main_f, width=150)
        self.timeout_entry.insert(0, str(action_data.get('timeout', 30)))
        self.timeout_entry.pack()
        
        # Threshold
        ctk.CTkLabel(main_f, text="Similarity Threshold (0.1 - 0.95):", font=("Helvetica", 11)).pack(pady=(10, 2))
        self.threshold_entry = ctk.CTkEntry(main_f, width=150)
        self.threshold_entry.insert(0, str(action_data.get('threshold', 0.85)))
        self.threshold_entry.pack()
        
        btn_f = ctk.CTkFrame(main_f, fg_color="transparent")
        btn_f.pack(pady=20)
        ctk.CTkButton(btn_f, text="Save Changes", width=120, fg_color="#2ecc71", 
                      command=self._on_save, font=("Helvetica", 11, "bold")).pack(side="left", padx=10)
        ctk.CTkButton(btn_f, text="Cancel", width=100, fg_color="#e74c3c", 
                      command=self.destroy, font=("Helvetica", 11)).pack(side="left", padx=10)

        # Center on parent
        self.after(10, self._center)

    def _center(self):
        self.update_idletasks()
        try:
            p = self.master
            x = p.winfo_x() + (p.winfo_width()//2) - (self.winfo_width()//2)
            y = p.winfo_y() + (p.winfo_height()//2) - (self.winfo_height()//2)
            self.geometry(f"+{x}+{y}")
        except: pass

    def _on_save(self):
        try:
            t_val = float(self.timeout_entry.get())
            s_val = float(self.threshold_entry.get())
            self.result = {'timeout': t_val, 'threshold': s_val}
            self.destroy()
        except ValueError:
            from tkinter import messagebox
            messagebox.showerror("Error", "Please enter valid numbers")

    def get_result(self):
        self.master.wait_window(self)
        return self.result

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class SSVAutomationApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("SSV Power Automate — AI Edition")
        self.geometry("1200x820")
        self.minsize(1000, 700)
        self.state('zoomed')

        # ── Settings ──
        self.settings_path = "settings.json"
        self.settings: dict = self._load_settings()

        # ── Logging ──
        logging.info("--- UI Started ---")

        # ── Icons ──
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_icon.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except:
                pass

        # ── System Tray ──
        self.tray_icon = None
        # Khởi tạo tray sau cùng để tránh lỗi crash lúc startup
        self.after(500, self._setup_tray)

        # ── Paths ──
        if getattr(sys, 'frozen', False):
            self.app_dir = os.path.dirname(sys.executable)
        else:
            self.app_dir = os.path.dirname(os.path.abspath(__file__))

        profiles_dir = os.path.join(self.app_dir, "profiles")
        
        # ── State ──
        self.profile_mgr = ProfileManager(profiles_dir=profiles_dir)
        self.recorder = ActionRecorder(callback=lambda a: self._on_recorded_action(a))
        self.player = ActionPlayer(
            status_callback=self._on_player_status,
            step_callback=self._on_playback_step
        )
        self.smart_player = SmartPlayer(
            status_callback=self._on_player_status,
            step_callback=self._on_playback_step
        )
        self.append_mode = False
        self.current_profile = ""
        self.current_actions = []
        self.preview_image_ref = None  # Reference to prevent garbage collection
        self.preview_timer = None       # Timer for debouncing preview updates
        self.chain_items = []
        self.overlay = None
        self.control_bar = None
        self.scheduled_tasks: dict = {}
        self.playback_listener: keyboard.Listener = None
        self.setup_apps = []  # List of dicts for app configurations
        self.is_scheduler_active = False # Flag to prevent multiple scheduler threads
        
        # ── Marquee Footer State ──
        author_info = "Author: Luong Tuan Long / 700031 / IT Process Tech GT"
        member_info = "Member: Nguyen Ly Huynh / 700301 / Photo Team"
        self.marquee_full_text = f"{author_info} | {member_info}        "
        self.marquee_index = 0
        
        # ── Mouse Polling ──
        self._mouse_pos = (0, 0)
        self._mouse_thread_alive = True
        threading.Thread(target=self._mouse_tracking_thread, daemon=True).start()

        # ── Protocol ──
        self.protocol("WM_DELETE_WINDOW", self._exit_app)

        # ── Treeview Style ──
        self.style = ttk.Style()
        try:
            self.style.theme_use("clam")
        except:
            self.style.theme_use("default")

        self._build_ui()
        self._apply_theme()
        self._load_profile_list()
        self._auto_load_chain()
        self._poll_mouse()

        # Tạm thời gỡ bỏ tự động chạy lúc boot để đại ca chủ động hơn.
        # self.after(3000, self._auto_start_scheduler)
        pass

    def _auto_start_scheduler(self):
        """Automatically trigger the 'Run Schedule' button if a chain was loaded."""
        if self.chain_items and not self.is_scheduler_active:
            self._log("⚡ Schedule loaded. Press 'Run Schedule' to start!")
        self.update() # Ensure UI is drawn

    def _on_recorded_action(self, action):
        """Callback from recorder thread - update UI."""
        self.current_actions = list(self.recorder.actions)
        self.after(0, self._refresh_table)
        if self.overlay and action:
            self.after(0, lambda: self.overlay.show_action(action))

    # ══════════════════════════════════════════════════════════
    #  BUILD UI
    # ══════════════════════════════════════════════════════════
    def _build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ── SIDEBAR ─────────────────────────────────────────
        self.sidebar = ctk.CTkFrame(self, width=215, corner_radius=0,
                                    fg_color=("#e8edf5", "#070a0f"),
                                    border_width=0)
        self.sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_rowconfigure(1, weight=1)
        self.sidebar.grid_rowconfigure(3, weight=0)

        # ── Logo (row=0) ──
        self.sidebar.grid_rowconfigure(0, weight=0)
        logo_f = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        logo_f.grid(row=0, column=0, sticky="ew", padx=14, pady=(18, 8))
        ctk.CTkLabel(logo_f, text="SSV AUTOMATE",
                     font=("Helvetica", 22, "bold"), text_color="#3b82f6"
                     ).pack(anchor="w", pady=(0,3))
        ctk.CTkLabel(logo_f, text="Automation Professional",
                     font=("Helvetica", 11), text_color=("#475569","#64748b")).pack(anchor="w")

        # Separator dưới logo
        ctk.CTkFrame(self.sidebar, height=1,
                     fg_color=("#d1d9e6","#1e2535")).grid(row=0, column=0, sticky="sew", padx=0)

        # ── Dynamic Content ──
        self.sidebar_dynamic = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.sidebar_dynamic.grid(row=1, column=0, sticky="nsew", padx=12, pady=(8,0))
        self.sidebar_dynamic.grid_rowconfigure(0, weight=1)
        self.sidebar_dynamic.grid_columnconfigure(0, weight=1)

        # --- Editor sidebar ---
        self.side_editor = ctk.CTkFrame(self.sidebar_dynamic, fg_color="transparent")
        self.side_editor.grid(row=0, column=0, sticky="nsew")
        self.side_editor.grid_rowconfigure(1, weight=1)
        self.side_editor.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self.side_editor, text="PROFILE LIST",
                     font=("Helvetica", 11, "bold"),
                     text_color=("#3b82f6","#3b82f6")).grid(row=0, column=0, sticky="w", pady=(8,5))

        edit_lb_frame = ctk.CTkFrame(self.side_editor, fg_color="transparent")
        edit_lb_frame.grid(row=1, column=0, sticky="nsew")
        edit_lb_frame.grid_rowconfigure(0, weight=1)
        edit_lb_frame.grid_columnconfigure(0, weight=1)

        self.profile_listbox = tk.Listbox(
            edit_lb_frame, bg="#111827", fg="#e2e8f0",
            borderwidth=0, highlightthickness=0,
            font=("Helvetica", 11), selectbackground="#1e3a5f",
            selectforeground="#60a5fa",
            activestyle="none", exportselection=0
        )
        self.profile_listbox.grid(row=0, column=0, sticky="nsew")
        self.profile_listbox.bind("<<ListboxSelect>>", self._on_profile_select)
        edit_lb_scroll = ctk.CTkScrollbar(edit_lb_frame, command=self.profile_listbox.yview, width=8)
        edit_lb_scroll.grid(row=0, column=1, sticky="ns")
        self.profile_listbox.configure(yscrollcommand=edit_lb_scroll.set)

        # --- Robot Intelligence ---
        ai_sep = ctk.CTkFrame(self.side_editor, height=1, fg_color=("#d1d9e6","#1e2535"))
        ai_sep.grid(row=2, column=0, sticky="ew", pady=(10, 8))

        self.ai_settings_frame = ctk.CTkFrame(self.side_editor, fg_color="transparent")
        self.ai_settings_frame.grid(row=3, column=0, sticky="ew")

        ctk.CTkLabel(self.ai_settings_frame, text="ROBOT INTELLIGENCE",
                     font=("Helvetica", 9, "bold"), text_color="#3b82f6").pack(anchor="w", pady=(0,6))

        self.use_highlight_var = tk.BooleanVar(value=True)
        self.cb_highlight = ctk.CTkCheckBox(self.ai_settings_frame, text="Visual Highlight",
                                            variable=self.use_highlight_var,
                                            font=("Helvetica", 11),
                                            checkbox_width=16, checkbox_height=16)
        self.cb_highlight.pack(anchor="w", pady=2)

        self.use_silent_click_var = tk.BooleanVar(value=False)
        self.cb_silent = ctk.CTkCheckBox(self.ai_settings_frame, text="Stealth Mode (Silent)",
                                         variable=self.use_silent_click_var,
                                         font=("Helvetica", 11),
                                         checkbox_width=16, checkbox_height=16)
        self.cb_silent.pack(anchor="w", pady=2)

        self.smart_wait_var = tk.BooleanVar(value=True)
        self.cb_smart_wait = ctk.CTkCheckBox(self.ai_settings_frame, text="Smart AI Wait",
                                             variable=self.smart_wait_var,
                                             font=("Helvetica", 11),
                                             checkbox_width=16, checkbox_height=16)
        self.cb_smart_wait.pack(anchor="w", pady=2)

        # --- Profile Buttons ---
        btn_sep = ctk.CTkFrame(self.side_editor, height=1, fg_color=("#d1d9e6","#1e2535"))
        btn_sep.grid(row=4, column=0, sticky="ew", pady=(10, 8))

        self.btn_panel = ctk.CTkFrame(self.side_editor, fg_color="transparent")
        self.btn_panel.grid(row=5, column=0, sticky="ew")
        self.btn_panel.grid_columnconfigure((0,1), weight=1)

        _BF = ("Helvetica", 11, "bold")
        _BS = 94

        self.btn_new_profile = ctk.CTkButton(self.btn_panel, text="+ New", width=_BS, height=32,
            command=self._create_profile,
            fg_color=(("#dbeafe","#dbeafe")),
            hover_color=(("#bfdbfe","#bfdbfe")),
            text_color="#3b82f6", border_width=1,
            border_color=(("#93c5fd","#1e3a5f")),
            font=_BF, corner_radius=6)
        self.btn_new_profile.grid(row=0, column=0, padx=(0,3), pady=3)

        self.btn_edit_profile = ctk.CTkButton(self.btn_panel, text="✎ Edit", width=_BS, height=32,
            command=self._edit_profile, state="disabled",
            fg_color=(("#fefce8","#fefce8")),
            hover_color=(("#fef08a","#fef08a")),
            text_color="#ca8a04", border_width=1,
            border_color=(("#fde047","#fde047")),
            font=_BF, corner_radius=6)
        self.btn_edit_profile.grid(row=0, column=1, padx=(3,0), pady=3)

        self.btn_save_current = ctk.CTkButton(self.btn_panel, text="💾 Save", width=_BS, height=32,
            command=self._save_current_profile, state="disabled",
            fg_color=(("#dbeafe","#dbeafe")),
            hover_color=(("#bfdbfe","#bfdbfe")),
            text_color="#2563eb", border_width=1,
            border_color=(("#93c5fd","#93c5fd")),
            font=_BF, corner_radius=6)
        self.btn_save_current.grid(row=1, column=0, padx=(0,3), pady=3)

        self.btn_delete_profile = ctk.CTkButton(self.btn_panel, text="🗑 Delete", width=_BS, height=32,
            command=self._delete_profile, state="disabled",
            fg_color=(("#fef2f2","#fef2f2")),
            hover_color=(("#fecaca","#fecaca")),
            text_color="#ef4444", border_width=1,
            border_color=(("#fca5a5","#fecaca")),
            font=_BF, corner_radius=6)
        self.btn_delete_profile.grid(row=1, column=1, padx=(3,0), pady=3)

        self.btn_save_as = ctk.CTkButton(self.btn_panel, text="💾 Save As...", width=_BS*2+6, height=30,
            command=self._do_save_profile_as, state="disabled",
            fg_color=(("#f1f5f9","#f1f5f9")),
            hover_color=(("#e2e8f0","#e2e8f0")),
            text_color=("gray","#94a3b8"), border_width=1,
            border_color=(("#cbd5e1","#e2e8f0")),
            font=_BF, corner_radius=6)
        self.btn_save_as.grid(row=2, column=0, columnspan=2, pady=3, sticky="ew")

        # ── Sidebar Footer ──
        self.sidebar_footer = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.sidebar_footer.grid(row=3, column=0, sticky="ew", padx=12, pady=(4, 16))
        self.sidebar_footer.columnconfigure(0, weight=1)

        footer_sep = ctk.CTkFrame(self.sidebar_footer, height=1, fg_color=("#d1d9e6","#1e2535"))
        footer_sep.pack(fill="x", pady=(0, 10))

        self.theme_switch = ctk.CTkSwitch(self.sidebar_footer, text="Light Mode",
                                           command=self._toggle_theme,
                                           font=("Helvetica", 11),
                                           button_color="#3b82f6",
                                           button_hover_color="#2563eb",
                                           progress_color="#1e3a5f")
        self.theme_switch.pack(pady=(0, 8), anchor="w")

        self.btn_hide = ctk.CTkButton(self.sidebar_footer, text="❐ Hide to Tray", height=32,
                                       command=self._hide_to_tray,
                                       fg_color=(("#f1f5f9","#f1f5f9")),
                                       hover_color=(("#e2e8f0","#e2e8f0")),
                                       text_color=("gray","#94a3b8"), border_width=1,
                                       border_color=(("#cbd5e1","#e2e8f0")),
                                       font=("Helvetica", 11, "bold"), corner_radius=6)
        self.btn_hide.pack(pady=3, fill="x")

        self.btn_quit = ctk.CTkButton(self.sidebar_footer, text="✖ EXIT APPLICATION", height=36,
                                       command=self._exit_app,
                                       fg_color=(("#fee2e2","#fee2e2")),
                                       hover_color=(("#fecaca","#fecaca")),
                                       text_color="#ef4444", border_width=1,
                                       border_color=(("#fca5a5","#fca5a5")),
                                       font=("Helvetica", 12, "bold"), corner_radius=6)
        self.btn_quit.pack(pady=3, fill="x")

        # --- Schedule Sidebar ---
        self.side_schedule = ctk.CTkFrame(self.sidebar_dynamic, fg_color="transparent")
        self.side_schedule.grid(row=0, column=0, sticky="nsew")
        self.side_schedule.grid_rowconfigure(1, weight=1)
        self.side_schedule.grid_columnconfigure(0, weight=1)
        self.side_schedule.grid_remove()

        ctk.CTkLabel(self.side_schedule, text="PROFILES",
                     font=("Helvetica", 9, "bold"),
                     text_color=("gray","#64748b")).grid(row=0, column=0, sticky="w", pady=(6,4))

        sched_lb_frame = ctk.CTkFrame(self.side_schedule, fg_color="transparent")
        sched_lb_frame.grid(row=1, column=0, sticky="nsew")
        sched_lb_frame.grid_rowconfigure(0, weight=1)
        sched_lb_frame.grid_columnconfigure(0, weight=1)

        self.sched_profile_listbox = tk.Listbox(
            sched_lb_frame, bg="#111827", fg="#e2e8f0",
            borderwidth=0, highlightthickness=0,
            font=("Helvetica", 11), selectbackground="#1e3a5f",
            selectforeground="#60a5fa",
            activestyle="none", exportselection=0
        )
        self.sched_profile_listbox.grid(row=0, column=0, sticky="nsew")
        self.sched_profile_listbox.bind("<<ListboxSelect>>", self._on_profile_select)
        sched_lb_scroll = ctk.CTkScrollbar(sched_lb_frame, command=self.sched_profile_listbox.yview, width=8)
        sched_lb_scroll.grid(row=0, column=1, sticky="ns")
        self.sched_profile_listbox.configure(yscrollcommand=sched_lb_scroll.set)

        ctk.CTkButton(self.side_schedule, text="+ Add to Chain", height=34,
                       command=self._add_to_chain,
                       fg_color=(("#dbeafe","#dbeafe")),
                       hover_color=(("#bfdbfe","#bfdbfe")),
                       text_color="#3b82f6", border_width=1,
                       border_color=(("#93c5fd","#1e3a5f")),
                       font=("Helvetica", 11, "bold"), corner_radius=6
                       ).grid(row=2, column=0, pady=10, sticky="ew")

        # ── MAIN AREA ───────────────────────────────────────
        self.main_frame = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.main_frame.grid(row=0, column=1, padx=0, pady=0, sticky="nsew")
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(1, weight=1)

        # ── HEADER ──────────────────────────────────────────
        self.header_frame = ctk.CTkFrame(self.main_frame, height=44, corner_radius=0,
                                          fg_color=("#e8edf5","#070a0f"),
                                          border_width=0)
        self.header_frame.grid(row=0, column=0, sticky="ew")
        self.header_frame.grid_columnconfigure(0, weight=1)
        self.header_frame.grid_propagate(False)

        # Separator under header
        ctk.CTkFrame(self.main_frame, height=1,
                     fg_color=("#d1d9e6","#1e2535")).grid(row=0, column=0, sticky="sew")

        # Header: placeholder (không hiển thị gì)
        self.header = ctk.CTkLabel(self.header_frame, text="",
                                    font=("Helvetica", 12))
        self.header.grid(row=0, column=0, padx=4, sticky="w")

        # Tabs (right)
        self.tab_container = ctk.CTkFrame(self.header_frame, fg_color="transparent")
        self.tab_container.grid(row=0, column=0, padx=12, pady=5, sticky="e")

        self.tab_buttons = {}
        tab_config = [
            ("📋  EDITOR",   "#2563eb"),
            ("📅  SCHEDULE", "#7c3aed"),
            ("⚙  SETUP",    "#475569"),
            ("📖  GUIDE",    "#d97706"),
        ]
        for name, color in tab_config:
            btn = ctk.CTkButton(
                self.tab_container, text=name, width=100, height=30,
                font=("Helvetica", 12, "bold"),
                fg_color="transparent",
                text_color=("#475569","#64748b"),
                hover_color=("#dbeafe","#0d1424"),
                corner_radius=6,
                command=lambda n=name: self._switch_tab(n)
            )
            btn.pack(side="left", padx=2)
            self.tab_buttons[name] = {"btn": btn, "color": color}

        self.current_tab = "📋  EDITOR"
        self._update_tab_ui()

        # ── TAB CONTENT ─────────────────────────────────────
        self.tab_content = ctk.CTkFrame(self.main_frame, corner_radius=0, fg_color="transparent")
        self.tab_content.grid(row=1, column=0, sticky="nsew")
        self.tab_content.grid_columnconfigure(0, weight=1)
        self.tab_content.grid_rowconfigure(0, weight=1)

        self.tab_frames = {}
        for name in ["📋  EDITOR", "📅  SCHEDULE", "⚙  SETUP", "📖  GUIDE"]:
            f = ctk.CTkFrame(self.tab_content, corner_radius=0, fg_color="transparent")
            f.grid(row=0, column=0, sticky="nsew")
            f.grid_remove()
            self.tab_frames[name] = f

        self._build_editor_tab()
        self._build_schedule_tab()
        self._build_setup_tab()
        self._build_guide_tab()

        self.tab_frames["📋  EDITOR"].grid()
        self.bind_all("<Alt-r>", lambda e: self._toggle_recording())

        # ── FOOTER ──────────────────────────────────────────
        self.footer = ctk.CTkFrame(self, height=24, corner_radius=0, fg_color=("#e8edf5","#070a0f"), border_width=0)
        self.footer.grid(row=1, column=1, sticky="ew")
        self.footer.grid_columnconfigure(0, weight=1) # Left
        self.footer.grid_columnconfigure(1, weight=1) # Center (Mouse)
        self.footer.grid_columnconfigure(2, weight=1) # Right (Author)

        self.status_label = ctk.CTkLabel(self.footer, text="Ready", text_color=("#94a3b8","#475569"), font=("Helvetica", 10))
        self.status_label.grid(row=0, column=0, padx=15, sticky="w")
        
        self.mouse_label = ctk.CTkLabel(self.footer, text="Mouse: 0, 0", text_color=("#475569","#64748b"), font=("Helvetica", 10))
        self.mouse_label.grid(row=0, column=1, sticky="") # Stay in center

        self.marquee_label = ctk.CTkLabel(self.footer, text="", text_color="#3498db", font=("Helvetica", 11), width=450, anchor="e")
        self.marquee_label.grid(row=0, column=2, padx=15, sticky="e")
        
        self._update_marquee()

    def _switch_tab(self, value):
        self.current_tab = value
        for f in self.tab_frames.values():
            f.grid_remove()
        if value in self.tab_frames:
            self.tab_frames[value].grid()
            
        # Switch sidebar content
        self.side_editor.grid_remove()
        self.side_schedule.grid_remove()
        
        if "EDITOR" in value:
            self.side_editor.grid()
        elif "SCHEDULE" in value:
            self.side_schedule.grid()
        
        self._update_tab_ui()

    def _update_tab_ui(self):
        for name, data in self.tab_buttons.items():
            btn = data["btn"]
            color = data["color"]
            if name == self.current_tab:
                btn.configure(
                    fg_color=(f"#e2e8f0",
                               f"#e2e8f0"),
                    text_color=color,
                    hover_color=(f"#e2e8f0",
                                  f"#e2e8f0"),
                    border_width=1,
                    border_color=(f"#e2e8f0",
                                   f"#e2e8f0")
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    text_color=("#64748b", "#64748b"),
                    hover_color=("#dbeafe", "#0d1424"),
                    border_width=0
                )

    def _hex_to_rgb(self, hex_color):
        """Convert #rrggbb to 'r,g,b' string for rgba()."""
        h = hex_color.lstrip("#")
        r, g, b = int(h[0:2],16), int(h[2:4],16), int(h[4:6],16)
        return f"{r},{g},{b}"

    # ══════════════════════════════════════════════════════════
    #  TAB 1 - EDITOR
    # ══════════════════════════════════════════════════════════
    def _build_editor_tab(self):
        tab = self.tab_frames["📋  EDITOR"]
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        # ── RIGHT AREA: Editor Content ───────────────────────
        right = ctk.CTkFrame(tab, fg_color="transparent")
        right.grid(row=0, column=0, sticky="nsew", padx=15, pady=(5, 15))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(3, weight=1)  # row 0=profile bar, 1=ctrl, 2=tools, 3=excel, 4=table

        # --- Row 1: Main Controls ---
        ctrl = ctk.CTkFrame(right, fg_color=("#ffffff","#111827"),
                             corner_radius=10, border_width=1,
                             border_color=("#d1d9e6","#1e2535"))
        ctrl.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.ctrl_frame = ctrl

        _BM = ("Helvetica", 12, "bold")
        bw_main = 148

        self.btn_record = ctk.CTkButton(ctrl, text="⏺ RECORD", width=bw_main, height=40,
                                         command=self._toggle_recording, state="disabled",
                                         fg_color="#dc2626", hover_color="#b91c1c",
                                         font=_BM, text_color="white", corner_radius=7)
        self.btn_record.grid(row=0, column=0, padx=10, pady=10)

        self.btn_play = ctk.CTkButton(ctrl, text="▶ PLAY ALL", width=bw_main, height=40,
                                       command=self._start_playback, state="disabled",
                                       fg_color="#16a34a", hover_color="#15803d",
                                       font=_BM, text_color="white", corner_radius=7)
        self.btn_play.grid(row=0, column=1, padx=4, pady=10)

        self.btn_play_step = ctk.CTkButton(ctrl, text="⏯ START FROM...", width=bw_main, height=40,
                                            command=self._start_playback_from_selected, state="disabled",
                                            fg_color=("#14532d","#14532d"),
                                            hover_color=("#166534","#166534"),
                                            text_color="#86efac",
                                            border_width=1, border_color="#166534",
                                            font=_BM, corner_radius=7)
        self.btn_play_step.grid(row=0, column=2, padx=4, pady=10)

        self.btn_stop = ctk.CTkButton(ctrl, text="⏹ STOP", width=bw_main, height=40,
                                       command=self._stop_playback, state="disabled",
                                       fg_color=("#92400e","#92400e"),
                                       hover_color=("#78350f","#78350f"),
                                       text_color="#fbbf24",
                                       border_width=1, border_color="#b45309",
                                       font=_BM, corner_radius=7)
        self.btn_stop.grid(row=0, column=3, padx=4, pady=10)

        # Loop
        loop_f = ctk.CTkFrame(ctrl, fg_color="transparent")
        loop_f.grid(row=0, column=4, padx=14, sticky="e")
        ctk.CTkLabel(loop_f, text="Loops", font=("Helvetica", 11),
                     text_color=("gray","#64748b")).pack(side="left")
        self.loop_entry = ctk.CTkEntry(loop_f, width=46, height=30, corner_radius=5)
        self.loop_entry.insert(0, "1")
        self.loop_entry.pack(side="left", padx=6)

        # --- Row 2: Checkpoint Controls ---
        self.checkpoint_frame = ctk.CTkFrame(right,
                                              fg_color=("#f0f4f9","#111827"),
                                              corner_radius=8, border_width=1,
                                              border_color=("#d1d9e6","#1e2535"))
        self.checkpoint_frame.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        
        _TKW = dict(fg_color=(("#f1f5f9","#f1f5f9")),
                    hover_color=(("#e2e8f0","#e2e8f0")),
                    text_color=("#374151","#94a3b8"),
                    border_width=1, border_color=("#d1d9e6","#1e2535"),
                    height=30, corner_radius=6, font=("Helvetica", 11, "bold"))

        self.btn_checkpoint = ctk.CTkButton(self.checkpoint_frame, text="📸 Check Image",
                                             command=self._insert_checkpoint, state="disabled",
                                             width=138, **_TKW)
        self.btn_checkpoint.grid(row=0, column=0, padx=5, pady=6)

        self.btn_loading_check = ctk.CTkButton(self.checkpoint_frame, text="⏳ Wait Loading",
                                               command=self._insert_loading_check, state="disabled",
                                               width=138, **_TKW)
        self.btn_loading_check.grid(row=0, column=1, padx=4, pady=6)

        self.btn_open_app = ctk.CTkButton(self.checkpoint_frame, text="🚀 Run App",
                                           command=self._insert_open_app, state="disabled",
                                           width=118, **_TKW)
        self.btn_open_app.grid(row=0, column=2, padx=4, pady=6)

        self.btn_open_excel = ctk.CTkButton(self.checkpoint_frame, text="📊 Open Excel",
                                             command=self._insert_open_excel, state="disabled",
                                             width=128, **_TKW)
        self.btn_open_excel.grid(row=0, column=3, padx=4, pady=6)

        self.btn_select_items = ctk.CTkButton(self.checkpoint_frame, text="☑ Select Items",
                                               command=self._insert_select_items, state="disabled",
                                               width=128, **_TKW)
        self.btn_select_items.grid(row=0, column=4, padx=4, pady=6)

        ctk.CTkLabel(self.checkpoint_frame, text="", width=6).grid(row=0, column=5)

        for i, (text, cmd, fc, hc, tc, bc) in enumerate([
            ("▲", self._move_up, "#e2e8f0", "#bfdbfe", "#3b82f6", "#93c5fd"),
            ("▼", self._move_down, "#e2e8f0", "#bfdbfe", "#3b82f6", "#93c5fd"),
            ("✖", self._remove_step, "#fef2f2", "#fecaca", "#ef4444", "#fca5a5"),
        ]):
            ctk.CTkButton(self.checkpoint_frame, text=text, command=cmd, width=42, height=30,
                          fg_color=(fc,fc), hover_color=(hc,hc), text_color=tc,
                          border_width=1, border_color=(bc,bc),
                          corner_radius=6, font=("Helvetica", 11, "bold")
                          ).grid(row=0, column=6+i, padx=2, pady=6)
        ctk.CTkButton(self.checkpoint_frame, text="🗑 Clear", command=self._clear_all_steps,
                      fg_color=(("#fef2f2","#fef2f2")),
                      hover_color=(("#fecaca","#fecaca")),
                      text_color="#ef4444", border_width=1,
                      border_color=(("#fca5a5","#fca5a5")),
                      height=30, corner_radius=6, width=72,
                      font=("Helvetica", 11, "bold")
                      ).grid(row=0, column=9, padx=2, pady=6)

        # --- Row 3: Excel Export Controls ---
        self.excel_row_f = ctk.CTkFrame(right,
                                         fg_color=("#f0fdf4","#0a1a0a"),
                                         corner_radius=8, border_width=1,
                                         border_color=("#bbf7d0","#14291a"))
        self.excel_row_f.grid(row=2, column=0, sticky="ew", pady=(0, 8))

        self.btn_excel_export = ctk.CTkButton(
            self.excel_row_f, text="📊 Export Excel",
            command=self._insert_excel_export, state="disabled",
            fg_color="#16a34a", hover_color="#15803d",
            text_color="white", width=160, height=32,
            corner_radius=6, font=("Helvetica", 11, "bold")
        )
        self.btn_excel_export.grid(row=0, column=0, padx=10, pady=7)

        ctk.CTkLabel(self.excel_row_f, text="File:", font=("Helvetica", 11)).grid(row=0, column=1, padx=(5, 2))
        self.excel_filename_entry = ctk.CTkEntry(self.excel_row_f, width=180,
                                                  placeholder_text="Export_{DATETIME}.xlsx")
        self.excel_filename_entry.grid(row=0, column=2, padx=5)

        # Mode Selection
        ctk.CTkLabel(self.excel_row_f, text="Mode:", font=("Helvetica", 11)).grid(row=0, column=3, padx=(10, 2))
        self.excel_mode_var = tk.StringVar(value="Shift+End")
        self.excel_mode_menu = ctk.CTkOptionMenu(
            self.excel_row_f, values=["Shift+End", "Shift+PageDown Loop", "Direct Click"],
            variable=self.excel_mode_var, width=160, font=("Helvetica", 11)
        )
        self.excel_mode_menu.grid(row=0, column=4, padx=5)

        # PageDown count (chỉ dùng khi mode = Shift+PageDown Loop)
        ctk.CTkLabel(self.excel_row_f, text="PgDn×:", font=("Helvetica", 11)).grid(row=0, column=5, padx=(5, 0))
        self.excel_pgdn_entry = ctk.CTkEntry(self.excel_row_f, width=50, font=("Helvetica", 11))
        self.excel_pgdn_entry.insert(0, "100")
        self.excel_pgdn_entry.grid(row=0, column=6, padx=(2, 5))

        # Form Selection
        ctk.CTkLabel(self.excel_row_f, text="Template:", font=("Helvetica", 11)).grid(row=0, column=7, padx=(10, 2))
        self.excel_template_var = tk.StringVar(value="None")
        self.excel_template_menu = ctk.CTkOptionMenu(
            self.excel_row_f, values=["None"],
            variable=self.excel_template_var, width=130, font=("Helvetica", 11)
        )
        self.excel_template_menu.grid(row=0, column=8, padx=5)
        self._refresh_excel_templates()

        # Export Directory Selection
        self.excel_export_dir = tk.StringVar(value=os.path.join(os.getcwd(), "exports"))
        self.excel_export_dir.trace_add("write", self._sync_sidebar_export_path)
        self.btn_select_dir = ctk.CTkButton(
            self.excel_row_f, text="📁 Export Folder",
            command=self._select_export_folder, width=160,
            fg_color="#d4ac0d", hover_color="#b7950b"
        )
        self.btn_select_dir.grid(row=0, column=9, padx=(15, 5), pady=5)
        
        # Path display (Line 2 of Excel Frame)
        self.excel_path_display = ctk.CTkEntry(self.excel_row_f, textvariable=self.excel_export_dir, 
                                                font=("Helvetica", 10), height=24, state="readonly")
        self.excel_path_display.grid(row=1, column=0, columnspan=10, padx=10, pady=(0, 5), sticky="ew")

        # Keep hidden variables for internal logic
        self.excel_autoselect_var = tk.BooleanVar(value=True)
        self.excel_delay_var = tk.StringVar(value="1.5")

        # Action table and Preview
        table_container = ctk.CTkFrame(right, fg_color="transparent")
        table_container.grid(row=3, column=0, sticky="nsew")
        table_container.grid_columnconfigure(0, weight=1) # Table takes remaining space
        table_container.grid_columnconfigure(1, weight=0, minsize=320) # Fixed width for preview area
        table_container.grid_rowconfigure(0, weight=0)    # Preview height (fixed)
        table_container.grid_rowconfigure(1, weight=1)    # Log height (flexible)

        self.table_frame = ctk.CTkFrame(table_container, corner_radius=8,
                                          fg_color=("#ffffff","#111827"),
                                          border_width=1,
                                          border_color=("#d1d9e6","#1e2535"))
        self.table_frame.grid(row=0, column=0, rowspan=2, sticky="nsew")

        self.tree = ttk.Treeview(self.table_frame,
                                  columns=("Index","Type","Target","Object","Delay","Timeout"),
                                  show="headings", height=14, selectmode="extended")
        self.tree.heading("Index",   text="#",                       anchor="center")
        self.tree.heading("Type",    text="TYPE",                    anchor="center")
        self.tree.heading("Target",  text="Action Details",          anchor="w")
        self.tree.heading("Object",  text="Object / Description",    anchor="w")
        self.tree.heading("Delay",   text="Wait",                    anchor="center")
        self.tree.heading("Timeout", text="Timeout",                 anchor="center")
        self.tree.column("Index",   width=36,  anchor="center", minwidth=30)
        self.tree.column("Type",    width=76,  anchor="center", minwidth=60)
        self.tree.column("Target",  width=235, anchor="w",      minwidth=150)
        self.tree.column("Object",  width=175, anchor="w",      minwidth=100)
        self.tree.column("Delay",   width=50,  anchor="center", minwidth=40)
        self.tree.column("Timeout", width=64,  anchor="center", minwidth=50)
        self.tree.pack(side="left", fill="both", expand=True)
        
        tree_scroll = ctk.CTkScrollbar(self.table_frame, command=self.tree.yview)
        tree_scroll.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=tree_scroll.set)

        # ── Step Preview Panel ─────────────────────────────
        self.preview_frame = ctk.CTkFrame(table_container, width=320, height=420, corner_radius=8,
                                           fg_color=("#dfe4ea", "#252b3b"))
        self.preview_frame.grid(row=0, column=1, sticky="nsew", padx=(10, 0), pady=(0, 5))
        self.preview_frame.grid_propagate(False)
        self.preview_frame.pack_propagate(False) # Strict protection
        
        # Ensure column 1 and row 0 are rock solid
        table_container.grid_columnconfigure(1, weight=0, minsize=320)
        table_container.grid_rowconfigure(0, weight=0, minsize=420)

        self.preview_title = ctk.CTkLabel(self.preview_frame, text="🔍 STEP PREVIEW", 
                                          font=("Helvetica", 12, "bold"), width=300)
        self.preview_title.place(x=10, y=10)
        
        self.preview_img_label = tk.Label(self.preview_frame, text="Select a step\nto view image",
                                           fg="#a4b0be", bg="#1e2433",
                                           font=("Helvetica", 10))
        self.preview_img_label.place(x=10, y=45, width=300, height=250)
        
        self.preview_info_label = ctk.CTkLabel(self.preview_frame, text="", font=("Helvetica", 11),
                                                wraplength=280, justify="left", width=300, height=75)
        self.preview_info_label.place(x=10, y=300)

        self.btn_update_preview = ctk.CTkButton(self.preview_frame, text="📸 Capture Image",
                                                 command=self._capture_step_image,
                                                 fg_color="#34495e", hover_color="#2c3e50",
                                                 width=300, height=28, state="disabled")
        self.btn_update_preview.place(x=10, y=380)

        # ── System Log Panel ─────────────────────────────
        self.log_container = ctk.CTkFrame(table_container, width=320, corner_radius=8,
                                            fg_color=("#dfe4ea", "#252b3b"))
        self.log_container.grid(row=1, column=1, sticky="nsew", padx=(10, 0), pady=(5, 0))
        # Remove grid_propagate(False) to let it fill weight=1 row naturally

        log_header = ctk.CTkFrame(self.log_container, fg_color="transparent")
        log_header.pack(fill="x", padx=10, pady=(8, 0))
        
        ctk.CTkLabel(log_header, text="📜 SYSTEM LOG", 
                      font=("Helvetica", 12, "bold")).pack(side="left")
                      
        ctk.CTkButton(log_header, text="Clear", width=40, height=20, font=("Helvetica", 10),
                       fg_color="transparent", text_color="gray", hover_color=("#dfe4ea", "#252b3b"),
                       command=self._clear_log).pack(side="right")
        
        self.log_textbox = ctk.CTkTextbox(self.log_container, font=("Consolas", 10),
                                           fg_color=("#ffffff", "#1e2433"),
                                           text_color=("#2c3e50", "#cbd5e1"),
                                           corner_radius=5, border_width=1, border_color="#34495e")
        self.log_textbox.pack(padx=10, pady=(5, 10), fill="both", expand=True)
        self.log_textbox.configure(state="disabled")

        self.tree.bind("<Double-1>", self._on_table_double_click)
        self.tree.bind("<<TreeviewSelect>>", self._on_table_select)

        # Table buttons removed from here (now in checkpoint row)

    # ══════════════════════════════════════════════════════════
    #  TAB 2 - SCHEDULE
    # ══════════════════════════════════════════════════════════

    def _build_schedule_tab(self):
        tab = self.tab_frames["📅  SCHEDULE"]
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(2, weight=1)

        # --- Row 0: Dashboard Header Cards ---
        self.sched_stats_frame = ctk.CTkFrame(tab, fg_color="transparent")
        self.sched_stats_frame.grid(row=0, column=0, sticky="ew", padx=15, pady=(15, 10))
        self.sched_stats_frame.grid_columnconfigure((0, 1, 2), weight=1)

        def create_stat_card(parent, title, value, color, col):
            f = ctk.CTkFrame(parent, fg_color=("#edeff2", "#2c3e50"), corner_radius=10)
            f.grid(row=0, column=col, padx=5, sticky="nsew")
            ctk.CTkLabel(f, text=title, font=("Helvetica", 11), text_color="gray").pack(pady=(10, 0))
            lbl = ctk.CTkLabel(f, text=value, font=("Helvetica", 18, "bold"), text_color=color)
            lbl.pack(pady=(0, 10))
            return lbl

        self.last_run_lbl = create_stat_card(self.sched_stats_frame, "LAST RUN", "Never", "#3498db", 0)
        self.next_run_lbl = create_stat_card(self.sched_stats_frame, "NEXT RUN", "Not scheduled", "#e67e22", 1)
        self.status_sched_lbl = create_stat_card(self.sched_stats_frame, "STATUS", "Stopped", "#95a5a6", 2)

        # --- Row 1: Section Header ---
        header_f = ctk.CTkFrame(tab, fg_color="transparent")
        header_f.grid(row=1, column=0, sticky="ew", padx=15, pady=(5, 5))
        ctk.CTkLabel(header_f, text="📋 SCHEDULED TASKS", font=("Helvetica", 14, "bold")).pack(side="left")

        # --- Row 2: Main Content (Table + Controls) ---
        content = ctk.CTkFrame(tab, fg_color="transparent")
        content.grid(row=2, column=0, sticky="nsew", padx=15, pady=(0, 15))
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(0, weight=1)

        # Table area
        chain_table_frame = ctk.CTkFrame(content, fg_color=("#ffffff", "#242424"), corner_radius=10)
        chain_table_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        
        self.chain_tree = ttk.Treeview(chain_table_frame,
                                        columns=("Idx", "Profile", "TimingType", "Date", "Time", "Note"),
                                        show="headings", height=12)
        self.chain_tree.heading("Idx", text="#", anchor="center")
        self.chain_tree.heading("Profile", text="Profile Name", anchor="w")
        self.chain_tree.heading("TimingType", text="Frequency", anchor="center")
        self.chain_tree.heading("Date", text="Date / Days", anchor="center")
        self.chain_tree.heading("Time", text="Time", anchor="center")
        self.chain_tree.heading("Note", text="Note", anchor="w")
        
        # Adjust widths for professional feel
        self.chain_tree.column("Idx", width=40, anchor="center")
        self.chain_tree.column("Profile", width=200, anchor="w")
        self.chain_tree.column("TimingType", width=100, anchor="center")
        self.chain_tree.column("Date", width=180, anchor="center")
        self.chain_tree.column("Time", width=120, anchor="center")
        self.chain_tree.column("Note", width=150, anchor="w")
        
        self.chain_tree.pack(side="left", fill="both", expand=True, padx=2, pady=2)
        self.chain_tree.bind("<Double-1>", self._on_chain_double_click)
        
        chain_scroll = ctk.CTkScrollbar(chain_table_frame, command=self.chain_tree.yview)
        chain_scroll.pack(side="right", fill="y", padx=(0, 2), pady=2)
        self.chain_tree.configure(yscrollcommand=chain_scroll.set)

        # Controls panel
        chain_btn_frame = ctk.CTkFrame(content, fg_color="transparent")
        chain_btn_frame.grid(row=0, column=1, sticky="n")
        
        bw = 140
        self.btn_run_chain = ctk.CTkButton(chain_btn_frame, text="▶ RUN NOW", width=bw, height=36,
                                            command=lambda: self._run_chain(force_now=True),
                                            fg_color="#1d8348", hover_color="#27ae60", font=("Helvetica", 11, "bold"))
        self.btn_run_chain.pack(pady=5)
        
        self.btn_run_schedule = ctk.CTkButton(chain_btn_frame, text="⏰ Run schedule", width=bw, height=36,
                                               command=lambda: self._run_chain(force_now=False),
                                               fg_color="#34495e", hover_color="#2c3e50", font=("Helvetica", 11, "bold"))
        self.btn_run_schedule.pack(pady=5)
        
        ctk.CTkLabel(chain_btn_frame, text="──────────", text_color="gray").pack(pady=5)
        
        ctk.CTkButton(chain_btn_frame, text="🗑 Remove", width=bw, command=self._remove_from_chain,
                       fg_color="#e74c3c", hover_color="#c0392b").pack(pady=3)
        ctk.CTkButton(chain_btn_frame, text="▲ Up", width=bw, command=self._chain_move_up,
                       fg_color="#7f8c8d").pack(pady=3)
        ctk.CTkButton(chain_btn_frame, text="▼ Down", width=bw, command=self._chain_move_down,
                       fg_color="#7f8c8d").pack(pady=3)
        
        ctk.CTkLabel(chain_btn_frame, text="──────────", text_color="gray").pack(pady=5)
        
        ctk.CTkButton(chain_btn_frame, text="💾 Save Chain", width=bw,
                       command=self._save_chain_file, fg_color="#27ae60").pack(pady=3)

    # ══════════════════════════════════════════════════════════
    #  TAB 3 - SETUP
    # ══════════════════════════════════════════════════════════
    def _build_setup_tab(self):
        tab = self.tab_frames["⚙  SETUP"]
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1) # Let the table expand

        # --- Part 1: Main App (YMS Vina) Card ---
        yms_card = ctk.CTkFrame(tab, corner_radius=12)
        yms_card.grid(row=0, column=0, padx=25, pady=(20, 10), sticky="ew")
        yms_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(yms_card, text="Main Application (YMS Vina Setup)", 
                      font=("Helvetica", 14, "bold"), text_color="#3498db").grid(
                          row=0, column=0, columnspan=3, padx=15, pady=10, sticky="w")

        # We'll use setup_apps[0] as the main app
        ctk.CTkLabel(yms_card, text="Program Path:",
                      font=("Helvetica", 12)).grid(row=1, column=0, padx=(15, 5), pady=5, sticky="w")
        self.yms_path_entry = ctk.CTkEntry(yms_card, placeholder_text="C:\\...\\program.exe")
        self.yms_path_entry.grid(row=1, column=1, padx=5, pady=5, sticky="ew")
        ctk.CTkButton(yms_card, text="Browse", width=80, command=self._browse_yms_path,
                       fg_color="#7f8c8d", hover_color="#95a5a6").grid(row=1, column=2, padx=(5, 15), pady=5)

        ctk.CTkLabel(yms_card, text="User ID:",
                      font=("Helvetica", 12)).grid(row=2, column=0, padx=(15, 5), pady=5, sticky="w")
        self.yms_id_entry = ctk.CTkEntry(yms_card, placeholder_text="Enter User ID")
        self.yms_id_entry.grid(row=2, column=1, padx=5, pady=5, sticky="ew")

        ctk.CTkLabel(yms_card, text="Password:",
                      font=("Helvetica", 12)).grid(row=3, column=0, padx=(15, 5), pady=5, sticky="w")
        self.yms_pw_entry = ctk.CTkEntry(yms_card, placeholder_text="Enter password", show="*")
        self.yms_pw_entry.grid(row=3, column=1, padx=5, pady=5, sticky="ew")

        ctk.CTkLabel(yms_card, text="Language:",
                      font=("Helvetica", 12)).grid(row=4, column=0, padx=(15, 5), pady=5, sticky="w")
        self.yms_lang_var = tk.StringVar(value="English")
        ctk.CTkOptionMenu(yms_card, values=["Korean", "English", "Vietnamese"],
                           variable=self.yms_lang_var, width=150).grid(row=4, column=1, padx=5, pady=5, sticky="w")

        self.yms_login_enabled_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(yms_card, text="Enable Auto-Login (YMS Flow)",
                         variable=self.yms_login_enabled_var,
                         font=("Helvetica", 12)).grid(row=5, column=0, columnspan=2, padx=15, pady=5, sticky="w")

        # --- Part 2: Additional Apps Table Card ---
        table_card = ctk.CTkFrame(tab, corner_radius=12)
        table_card.grid(row=1, column=0, padx=25, pady=(10, 20), sticky="nsew")
        table_card.grid_columnconfigure(0, weight=1)
        table_card.grid_rowconfigure(1, weight=1)

        header_row = ctk.CTkFrame(table_card, fg_color="transparent")
        header_row.grid(row=0, column=0, sticky="ew", padx=15, pady=(15, 10))
        ctk.CTkLabel(header_row, text="Additional Applications", 
                      font=("Helvetica", 14, "bold")).pack(side="left")
        
        ctk.CTkButton(header_row, text="+ Add App", width=100, command=self._add_new_app_row,
                       fg_color="#2ecc71", hover_color="#27ae60").pack(side="right", padx=5)
        ctk.CTkButton(header_row, text="- Remove", width=100, command=self._delete_app_row,
                       fg_color="#e74c3c", hover_color="#c0392b").pack(side="right", padx=5)
        # New: Dedicated Browse button
        ctk.CTkButton(header_row, text="📂 Select Path", width=110, command=self._on_app_browse_click,
                       fg_color="#3498db", hover_color="#2980b9").pack(side="right", padx=5)

        # Treeview for apps - Border improvement
        style_name = "Apps.Treeview"
        self.style.configure(style_name, rowheight=30)
        # Note: True grid lines are hard in some ttk themes, 
        # but we use 'clam' or similar to get better borders if possible, 
        # or just ensure headings and rows are distinct.
        
        self.apps_tree = ttk.Treeview(table_card, columns=("name", "path"), show="headings", height=8, style=style_name)
        self.apps_tree.heading("name", text="Application Name")
        self.apps_tree.heading("path", text="Program Path (.exe)")
        self.apps_tree.column("name", width=200, anchor="w")
        self.apps_tree.column("path", width=500, anchor="w")
        self.apps_tree.grid(row=1, column=0, sticky="nsew", padx=15, pady=(0, 10))
        
        self.apps_tree.bind("<Double-1>", self._on_app_table_double_click)

        # --- Footer: Save Button ---
        btn_row = ctk.CTkFrame(tab, fg_color="transparent")
        btn_row.grid(row=2, column=0, pady=(10, 20))
        ctk.CTkButton(btn_row, text="💾 Save All Configs", width=200, height=40,
                       command=self._save_setup_config,
                       fg_color="#2ecc71", hover_color="#27ae60",
                       font=("Helvetica", 14, "bold")).pack(side="left", padx=20)
        
        ctk.CTkButton(btn_row, text="🚀 Test Highlighted App", width=200, height=40,
                       command=self._test_app_launch, # Generalized below
                       fg_color="#9b59b6", hover_color="#8e44ad",
                       font=("Helvetica", 14, "bold")).pack(side="left", padx=20)

        self._load_setup_config()

    def _build_guide_tab(self):
        tab = self.tab_frames["📖  GUIDE"]
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        # Use a scrollable frame for the guide content
        scroll_frame = ctk.CTkScrollableFrame(tab, corner_radius=0, fg_color="transparent")
        scroll_frame.grid(row=0, column=0, sticky="nsew", padx=20, pady=10)
        scroll_frame.grid_columnconfigure(0, weight=1)

        # ── Title & Language Toggle ────────────────────────
        header_f = ctk.CTkFrame(scroll_frame, fg_color="transparent")
        header_f.grid(row=0, column=0, pady=(10, 20), sticky="ew")
        header_f.grid_columnconfigure(0, weight=1)

        self.guide_title_lbl = ctk.CTkLabel(header_f, text="📖 SSV Power Automate - User Guide",
                                              font=("Helvetica", 24, "bold"), text_color="#3498db")
        self.guide_title_lbl.grid(row=0, column=0, sticky="w")

        # Language Toggle
        self.guide_lang_var = tk.StringVar(value="VN")
        lang_toggle_f = ctk.CTkFrame(header_f, fg_color="transparent")
        lang_toggle_f.grid(row=0, column=1, sticky="e")
        
        ctk.CTkLabel(lang_toggle_f, text="Language:", font=("Helvetica", 12)).pack(side="left", padx=5)
        self.btn_lang_en = ctk.CTkButton(lang_toggle_f, text="English", width=70, height=26,
                                          fg_color="#34495e", command=lambda: self._set_guide_lang("EN"))
        self.btn_lang_en.pack(side="left", padx=2)
        self.btn_lang_vn = ctk.CTkButton(lang_toggle_f, text="Tiếng Việt", width=70, height=26,
                                          fg_color="#27ae60", command=lambda: self._set_guide_lang("VN"))
        self.btn_lang_vn.pack(side="left", padx=2)

        self.guide_container = ctk.CTkFrame(scroll_frame, fg_color="transparent")
        self.guide_container.grid(row=1, column=0, sticky="nsew")
        self.guide_container.grid_columnconfigure(0, weight=1)
        
        self._set_guide_lang("EN") # Reset to EN

    def _set_guide_lang(self, lang):
        self.guide_lang_var.set(lang)
        # Update button colors
        if lang == "EN":
            self.btn_lang_en.configure(fg_color="#3498db")
            self.btn_lang_vn.configure(fg_color="#34495e")
            self.guide_title_lbl.configure(text="📖 SSV Power Automate - User Guide")
        else:
            self.btn_lang_en.configure(fg_color="#3498db")
            self.btn_lang_vn.configure(fg_color="#27ae60")
            self.guide_title_lbl.configure(text="📖 Hướng Dẫn Sử Dụng SSV Power Automate")
        
        # Clear container and rebuild content
        for widget in self.guide_container.winfo_children():
            widget.destroy()
        
        self._build_guide_content(lang)

    def _build_guide_content(self, lang):
        container = self.guide_container
        
        if lang == "EN":
            # --- English Content ---
            ph_title = "✨ Dynamic Placeholders (Variables)"
            ph_desc = "You can use these special tags in any 'Type Text' or 'Hotkey' step. The system replaces them during playback."
            ph_data = [
                ("{DATE}", "Current date (YYYY-MM-DD)", "2026-03-05"),
                ("{TIME}", "Current time (HHMMSS)", "113544"),
                ("{DATETIME}", "Combined format", "20260305_113544"),
                ("{PROFILE}", "Name of the current profile", "AOI_YIELD"),
                ("{USER_ID}", "User ID from Setup tab", "700031"),
            ]
            feat_title = "🛠 Core Functions"
            features = [
                ("📋 Editor", "Record mouse/keyboard actions, edit steps, and manage profiles."),
                ("📅 Schedule", "Chain multiple profiles and run them on specific schedules."),
                ("⚙ Setup", "Configure YMS auto-launch, credentials, and paths."),
                ("📸 Checkpoint", "Image recognition to wait for specific UI states."),
                ("Looping", "Run profiles or chains multiple times automatically."),
            ]
            btn_title = "⌨ Shortcuts & Buttons"
            btns = [
                ("Alt + R", "Start/Stop Recording"),
                ("Alt + F5", "Play the selected step only"),
                ("ESC", "Emergency Stop during playback"),
                ("▶ PLAY ALL", "Run the entire profile from Step 1"),
            ]
            
            editor_title = "📋 Profile Editor: Creating Steps"
            editor_sections = [
                ("New Profile", "Clear the current workspace to create a fresh, empty profile. Useful for starting a new task from scratch."),
                ("Record / Append", "Capture your live mouse clicks and keyboard key presses. 'Record' starts fresh; 'Append' adds new actions to the end of your existing step list."),
                ("Checkpoint", "Advanced image recognition. The tool will pause and wait until a specific image (like a finished status or a popup) appears on the screen before moving to the next step."),
                ("Loading Check", "Smart synchronization. Automatically detects if a loading spinner is present and waits for it to disappear, ensuring the app is ready for the next action."),
                ("Open App", "Quick launch. Instantly opens any application defined in the 'Setup' tab, such as YMS, Excel, or Chrome, and brings it to the foreground."),
                ("Excel Export", "Data automation. Automatically selects data from YMS grids, copies it, and pastes it into a pre-formatted Excel template using smart positioning."),
                ("Save / Save As", "Persistence. Securely stores your recorded steps and configurations into a file. Regular saving prevents data loss and allows for later reuse."),
            ]
            
            excel_title = "📊 Guide: Excel Export"
            excel_sections = [
                ("1. Config & Save", "• Enter filename (use {DATE}, {TIME} for auto-naming).\n• Click 📁 Set Folder to choose where files are saved."),
                ("2. Form Templates", "• Choose a template from the 'form' folder dropdown.\n• Smart Paste: Starts at Row 2 if Row 1 has headers, otherwise Row 1."),
                ("3. Export Methods", "• Shift+End: Automatically selects the entire data grid.\n• Direct Click: Clicks your specified 'Export/Copy' button in YMS."),
                ("4. Focus Point", "• Click INSIDE the data grid when creating a step to ensure focus."),
            ]
        else:
            # --- Vietnamese Content ---
            ph_title = "✨ Biến Động (Placeholders)"
            ph_desc = "Bạn có thể dùng các thẻ này trong phần 'Type Text' hoặc 'Hotkey'. Hệ thống sẽ tự thay thế giá trị thật khi chạy."
            ph_data = [
                ("{DATE}", "Ngày hiện tại (YYYY-MM-DD)", "2026-03-05"),
                ("{TIME}", "Giờ hiện tại (HHMMSS)", "113544"),
                ("{DATETIME}", "Cả ngày và giờ", "20260305_113544"),
                ("{PROFILE}", "Tên Profile đang chạy", "AOI_YIELD"),
                ("{USER_ID}", "User ID trong tab Setup", "700031"),
            ]
            feat_title = "🛠 Chức Năng Chính"
            features = [
                ("📋 Editor", "Ghi lại thao tác chuột/phím, chỉnh sửa bước và quản lý profile."),
                ("📅 Schedule", "Chuỗi nhiều profile và chạy theo lịch trình cụ thể."),
                ("⚙ Setup", "Cấu hình tự động mởi YMS, tài khoản và đường dẫn."),
                ("📸 Checkpoint", "Nhận diện hình ảnh để chờ trạng thái giao diện cụ thể."),
                ("Looping", "Chạy tự động profile hoặc chuỗi nhiều lần."),
            ]
            btn_title = "⌨ Phím Tắt & Nút Bấm"
            btns = [
                ("Alt + R", "Bắt đầu / Dừng Ghi (Record)"),
                ("Alt + F5", "Chỉ chạy bước đang chọn (Play Step)"),
                ("ESC", "Dừng khẩn cấp khi đang chạy"),
                ("▶ PLAY ALL", "Chạy toàn bộ Profile từ Bước 1"),
            ]
            
            editor_title = "📋 Hướng Dẫn Tạo Profile"
            editor_sections = [
                ("New Profile", "Dọn dẹp khu vực làm việc để tạo một profile mới trống rỗng. Dùng khi đại ca muốn bắt đầu một quy trình tự động hóa hoàn toàn mới."),
                ("Record / Append", "Ghi lại trực tiếp các cú click chuột và gõ phím. 'Record' để ghi mới từ đầu; 'Append' để ghi nối tiếp các bước vào sau profile hiện có."),
                ("Checkpoint", "Công nghệ nhận diện hình ảnh. Công cụ sẽ tạm dừng và chờ cho đến khi một hình ảnh cụ thể (như thông báo hoàn tất hoặc bảng hiện ra) xuất hiện mới chạy tiếp."),
                ("Loading Check", "Đồng bộ thông minh. Tự động phát hiện biểu tượng đang tải (spinner) và chờ cho đến khi nó biến mất, đảm bảo ứng dụng đã sẵn sàng trước khi thực hiện bước tiếp theo."),
                ("Open App", "Khởi động nhanh. Mở ngay các ứng dụng đã cấu hình trong tab 'Setup' (như YMS, Excel, Chrome) và đưa lên vị trí ưu tiên trên màn hình."),
                ("Excel Export", "Tự động hóa dữ liệu. Tự động chọn vùng dữ liệu trên YMS, sao chép và dán vào file Excel mẫu theo đúng vị trí đã được dàn trang sẵn."),
                ("Save / Save As", "Lưu trữ bền vững. Ghi lại vĩnh viễn các bước và cấu hình của đại ca vào file. Hãy lưu thường xuyên để tránh mất dữ liệu và có thể tái sử dụng lâu dài."),
            ]
            
            excel_title = "📊 Hướng Dẫn: Excel Export"
            excel_sections = [
                ("1. Cấu hình & Nơi lưu", "• Nhập tên file (dùng {DATE}, {TIME} để tự động đặt tên).\n• Nhấn 📁 Set Folder để chọn thư mục lưu."),
                ("2. Chọn Form mẫu", "• Chọn file mẫu trong dropdown Form (file .xlsx trong thư mục 'form').\n• Tự động: Nếu Dòng 1 có tiêu đề thì dán từ Dòng 2. Nếu trống thì dán từ Dòng 1."),
                ("3. Chế độ Export", "• Shift+End: Tự động bôi đen toàn bộ lưới dữ liệu.\n• Direct Click: Click trực tiếp vào icon 'Copy/Export' trên YMS."),
                ("4. Điểm tập trung", "• Khi tạo bước, hãy chọn điểm nằm TRONG bảng dữ liệu để đảm bảo focus."),
            ]

        # Render Content Cards
        # 1. Placeholders
        ph_card = ctk.CTkFrame(container, corner_radius=12, border_width=1, border_color=("#ccd1d9", "#2f374a"))
        ph_card.pack(fill="x", pady=10)
        ctk.CTkLabel(ph_card, text=ph_title, font=("Helvetica", 18, "bold")).pack(anchor="w", padx=15, pady=(15, 5))
        ctk.CTkLabel(ph_card, text=ph_desc, font=("Helvetica", 12), justify="left", wraplength=800).pack(anchor="w", padx=15, pady=(0, 15))
        
        for tag, desc, ex in ph_data:
            row_f = ctk.CTkFrame(ph_card, fg_color="transparent")
            row_f.pack(fill="x", padx=15, pady=2)
            ctk.CTkLabel(row_f, text=tag, width=120, anchor="w", font=ctk.CTkFont(weight="bold", family="Consolas"), text_color="#e67e22").pack(side="left")
            ctk.CTkLabel(row_f, text=desc, width=350, anchor="w", font=("Helvetica", 12)).pack(side="left", padx=10)
            ctk.CTkLabel(row_f, text=f"Ex: {ex}", font=("Helvetica", 11), text_color="gray").pack(side="left")

        # 2. Features
        feat_card = ctk.CTkFrame(container, corner_radius=12)
        feat_card.pack(fill="x", pady=10)
        ctk.CTkLabel(feat_card, text=feat_title, font=("Helvetica", 18, "bold")).pack(anchor="w", padx=15, pady=(15, 10))
        for title, desc in features:
            f = ctk.CTkFrame(feat_card, fg_color="transparent")
            f.pack(fill="x", padx=15, pady=5)
            ctk.CTkLabel(f, text=f"• {title}:", font=ctk.CTkFont(weight="bold", size=13), width=120, anchor="w").pack(side="left")
            ctk.CTkLabel(f, text=desc, font=("Helvetica", 12), justify="left", wraplength=650).pack(side="left", padx=5)

        # 2.5 Editor Guide
        editor_card = ctk.CTkFrame(container, corner_radius=12, border_width=1, border_color=("#3498db", "#2980b9"))
        editor_card.pack(fill="x", pady=10)
        ctk.CTkLabel(editor_card, text=editor_title, font=("Helvetica", 18, "bold"), text_color="#3498db").pack(anchor="w", padx=15, pady=(15, 10))
        for etitle, edesc in editor_sections:
            ef = ctk.CTkFrame(editor_card, fg_color="transparent")
            ef.pack(fill="x", padx=15, pady=5)
            ctk.CTkLabel(ef, text=etitle, font=ctk.CTkFont(weight="bold", size=13), width=160, anchor="w", text_color="#3498db").pack(side="left")
            ctk.CTkLabel(ef, text=edesc, font=("Helvetica", 12), justify="left", wraplength=600).pack(side="left", padx=5)

        # 3. Excel Guide
        export_card = ctk.CTkFrame(container, corner_radius=12, border_width=1, border_color=("#27ae60", "#1e8449"))
        export_card.pack(fill="x", pady=10)
        ctk.CTkLabel(export_card, text=excel_title, font=("Helvetica", 18, "bold"), text_color="#27ae60").pack(anchor="w", padx=15, pady=(15, 10))
        for stitle, sdesc in excel_sections:
            sf = ctk.CTkFrame(export_card, fg_color="transparent")
            sf.pack(fill="x", padx=15, pady=5)
            ctk.CTkLabel(sf, text=stitle, font=ctk.CTkFont(weight="bold", size=13), width=160, anchor="w", text_color="#1e8449").pack(side="left")
            ctk.CTkLabel(sf, text=sdesc, font=("Helvetica", 12), justify="left", wraplength=600).pack(side="left", padx=5)

        # 4. Buttons
        btn_card = ctk.CTkFrame(container, corner_radius=12)
        btn_card.pack(fill="x", pady=10)
        ctk.CTkLabel(btn_card, text=btn_title, font=("Helvetica", 18, "bold")).pack(anchor="w", padx=15, pady=(15, 10))
        for key, act in btns:
            f = ctk.CTkFrame(btn_card, fg_color="transparent")
            f.pack(fill="x", padx=15, pady=3)
            ctk.CTkLabel(f, text=key, font=ctk.CTkFont(weight="bold", family="Consolas"), width=120, anchor="w", text_color="#3498db").pack(side="left")
            ctk.CTkLabel(f, text=f"─ {act}", font=("Helvetica", 12)).pack(side="left", padx=5)

        # 5. Support & Feedback (English)
        support_card = ctk.CTkFrame(container, corner_radius=12, fg_color="transparent", border_width=1, border_color=("#ccd1d9", "#2f374a"))
        support_card.pack(fill="x", pady=15)
        
        ctk.CTkLabel(support_card, text="📧 Contact Support & Feedback", 
                      font=("Helvetica", 18, "bold"), text_color=("#3498db", "#5dade2")).pack(anchor="w", padx=20, pady=(15, 5))
        
        ctk.CTkLabel(support_card, text="If you have any feedback or questions, please feel free to contact us.", 
                      font=("Helvetica", 14), text_color=("gray30", "gray70"), justify="left").pack(anchor="w", padx=20, pady=2)
        
        contact_info = "Name: Nguyen Ly Huynh\nEmail: 700301@seoulsemicon.com"
        ctk.CTkLabel(support_card, text=contact_info, 
                      font=("Helvetica", 14, "bold"), text_color=("#3498db", "#5dade2"), justify="left").pack(anchor="w", padx=20, pady=(5, 15))

        ctk.CTkLabel(container, text="SSV Power Automate - System Information", font=("Helvetica", 10), text_color="gray").pack(pady=10)

    def _load_setup_config(self):
        config_path = os.path.join(self.app_dir, "setup", "setup_config.json")
        old_path = os.path.join(self.app_dir, "profiles", "setup_config.json")
        new_dir = os.path.dirname(config_path)

        if os.path.exists(old_path) and not os.path.exists(config_path):
            try:
                os.makedirs(new_dir, exist_ok=True)
                shutil.move(old_path, config_path)
            except Exception: pass

        self.setup_apps = []
        if os.path.exists(config_path):
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if "apps" not in data:
                    self.setup_apps = [{
                        "name": "YMS Vina",
                        "path": data.get("path", ""),
                        "id": data.get("id", ""),
                        "pw": data.get("pw", ""),
                        "lang": data.get("lang", "English"),
                        "auto_login": data.get("auto_login", False)
                    }]
                else:
                    self.setup_apps = data.get("apps", [])
            except Exception: pass
        
        if not self.setup_apps:
            self.setup_apps = [{"name": "YMS Vina", "path": "", "id": "", "pw": "", "lang": "English", "auto_login": False}]

        self._refresh_apps_table()
        self._load_main_app_ui()

    def _load_main_app_ui(self):
        """Loads setup_apps[0] into the YMS card fields."""
        if not self.setup_apps: return
        app = self.setup_apps[0]
        self.yms_path_entry.delete(0, "end")
        self.yms_path_entry.insert(0, app.get("path", ""))
        self.yms_id_entry.delete(0, "end")
        self.yms_id_entry.insert(0, app.get("id", ""))
        self.yms_pw_entry.delete(0, "end")
        self.yms_pw_entry.insert(0, app.get("pw", ""))
        self.yms_lang_var.set(app.get("lang", "English"))
        self.yms_login_enabled_var.set(app.get("auto_login", False))

    def _refresh_apps_table(self):
        if not hasattr(self, 'apps_tree'): return
        self.apps_tree.delete(*self.apps_tree.get_children())
        # Indices 1+ are additional apps
        for i, app in enumerate(self.setup_apps):
            if i == 0: continue # Skip main app for the table? 
                               # Actually, user might want to see all?
                               # "1 cột là tên ứng dụng 1 cột là đường dẫn"
            self.apps_tree.insert("", tk.END, values=(app["name"], app.get("path", "")))

    def _add_new_app_row(self):
        new_name = f"App {len(self.setup_apps) + 1}"
        self.setup_apps.append({"name": new_name, "path": "", "id": "", "pw": "", "lang": "English", "auto_login": False})
        self._refresh_apps_table()

    def _delete_app_row(self):
        sel = self.apps_tree.selection()
        if not sel: return
        idx_in_table = self.apps_tree.index(sel[0])
        idx_in_list = idx_in_table + 1 # Offset by main app
        if 0 < idx_in_list < len(self.setup_apps):
            name = self.setup_apps[idx_in_list]["name"]
            if messagebox.askyesno("Delete", f"Delete app '{name}'?"):
                self.setup_apps.pop(idx_in_list)
                self._refresh_apps_table()

    def _on_app_browse_click(self):
        sel = self.apps_tree.selection()
        if not sel:
            messagebox.showwarning("Warning", "Please select an application from the table first.")
            return
        
        item = sel[0]
        idx_in_table = self.apps_tree.index(item)
        idx_in_list = idx_in_table + 1
        app = self.setup_apps[idx_in_list]
        
        init_path = app.get("path", "").replace("\\", "\\\\").replace('"', '\\"')
        # Fix: Use forward slashes for initialdir to avoid escaping the quote
        self._log("📂 Selecting program executable...")
        top = tk.Toplevel(self)
        top.attributes('-alpha', 0.0)
        top.attributes('-topmost', True)
        new_path = filedialog.askopenfilename(
            parent=top,
            initialdir="C:/",
            title="Select program executable (.exe)",
            filetypes=[("Executable", "*.exe"), ("All Files", "*.*")]
        )
        top.destroy()
        if new_path:
            app["path"] = new_path
            self._refresh_apps_table()
            # Auto-save when path is selected
            self._save_setup_config()
        self.lift()
        self.focus_force()

    def _on_app_table_double_click(self, event):
        item = self.apps_tree.identify_row(event.y)
        column = self.apps_tree.identify_column(event.x)
        if not item: return
        
        idx_in_table = self.apps_tree.index(item)
        idx_in_list = idx_in_table + 1
        app = self.setup_apps[idx_in_list]
        
        if column == "#1": # Name
            new = ModernInputDialog(self, "Edit Name", "App Name:", initial_value=app["name"]).get_result()
            if new: 
                app["name"] = new
                self._refresh_apps_table()
        elif column == "#2": # Path
            init_path = app.get("path", "")
            self._log("📂 Selecting program path...")
            top = tk.Toplevel(self)
            top.attributes('-alpha', 0.0)
            top.attributes('-topmost', True)
            new_path = filedialog.askopenfilename(
                parent=top,
                initialdir=os.path.dirname(init_path) if init_path else "C:/",
                title="Select program executable (.exe)",
                filetypes=[("Executable", "*.exe"), ("All Files", "*.*")]
            )
            top.destroy()
            if new_path:
                app["path"] = new_path
                self._refresh_apps_table()
                # Auto-save when path is selected
                self._save_setup_config()
            self.lift()
            self.focus_force()

    def _save_setup_config(self):
        """Sync Main App UI + Table and save."""
        # Sync Main App
        main_app = self.setup_apps[0]
        main_app["path"] = self.yms_path_entry.get()
        main_app["id"] = self.yms_id_entry.get()
        main_app["pw"] = self.yms_pw_entry.get()
        main_app["lang"] = self.yms_lang_var.get()
        main_app["auto_login"] = self.yms_login_enabled_var.get()
        
        config_path = os.path.join(self.app_dir, "setup", "setup_config.json")
        try:
            os.makedirs(os.path.dirname(config_path), exist_ok=True)
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump({"apps": self.setup_apps}, f, indent=4)
            messagebox.showinfo("Saved", "Setup configuration saved successfully.")
        except Exception as e:
            messagebox.showerror("Error", f"Save failed: {e}")

    def _test_app_launch(self):
        """Generalized test launch for selected app (Main or Table)."""
        sel = self.apps_tree.selection()
        if sel:
            idx = self.apps_tree.index(sel[0]) + 1
            app = self.setup_apps[idx]
        else:
            app = self.setup_apps[0]
            # Update values from entries first for testing
            app["path"] = self.yms_path_entry.get()
        
        if not app.get("path"):
            messagebox.showwarning("Warning", "No path defined for this application.")
            return

        self._log(f"🧪 Testing launch for '{app['name']}'...")
        player = SmartPlayer(status_callback=self._log)
        threading.Thread(target=lambda: player._launch_program(app), daemon=True).start()

    def _insert_open_app(self):
        """Show a dialog to choose an app from setup, then insert 'open_app' step."""
        app_names = [a["name"] for a in self.setup_apps]
        if not app_names:
            messagebox.showwarning("Warning", "No apps configured in Setup tab.")
            return

        dialog = ctk.CTkToplevel(self)
        dialog.title("Select Application")
        dialog.geometry("300x150")
        dialog.grab_set()
        
        ctk.CTkLabel(dialog, text="Choose App to Open:", font=("Helvetica", 12)).pack(pady=10)
        selector = ctk.CTkOptionMenu(dialog, values=app_names, width=200)
        selector.pack(pady=5)
        
        def do_insert():
            app_name = selector.get()
            action = {
                "type": "open_app",
                "app_name": app_name,
                "delay": 1.5
            }
            self.current_actions.append(action)
                
            if self.recorder.is_recording:
                self.recorder.actions.append(action)
            
            self._refresh_table()
            dialog.destroy()
            self._log(f"Inserted Run App step: {app_name}")
            
        ctk.CTkButton(dialog, text="Insert Step", command=do_insert, fg_color="#3498db").pack(pady=10)

    def _get_login_config(self):
        """Return the first app's config synced from UI for immediate playback."""
        if self.setup_apps:
            # Sync main app values from UI before returning
            main_app = self.setup_apps[0]
            try:
                main_app["path"] = self.yms_path_entry.get()
                main_app["id"] = self.yms_id_entry.get()
                main_app["pw"] = self.yms_pw_entry.get()
                main_app["lang"] = self.yms_lang_var.get()
                main_app["auto_login"] = self.yms_login_enabled_var.get()
            except Exception: pass # Entry widgets might not be available in some flows

            cfg = {
                "enabled": main_app.get("auto_login", False),
                "path": main_app.get("path", ""),
                "id": main_app.get("id", ""),
                "pw": main_app.get("pw", ""),
                "lang": main_app.get("lang", "English"),
                "auto_login": main_app.get("auto_login", False)
            }
            self._log(f"📋 Global Config Synced: Enabled={cfg['enabled']}, ID={cfg['id']}")
            return cfg
        return {"enabled": False}

    def _browse_yms_path(self):
        self._log("📂 Selecting YMS path...")
        path = safe_askopenfilename("C:\\", "Select program executable (.exe)", [("Executable files", "*.exe"), ("All files", "*.*")])
        if path:
            self.yms_path_entry.delete(0, "end")
            self.yms_path_entry.insert(0, path)
            # Auto-save when path is selected
            self._save_setup_config()
        self.lift()
        self.focus_force()

    # ══════════════════════════════════════════════════════════
    #  SETTINGS
    # ══════════════════════════════════════════════════════════
    def _load_settings(self):
        if os.path.exists(self.settings_path):
            with open(self.settings_path, "r") as f:
                return json.load(f)
        return {}

    def _save_settings(self):
        with open(self.settings_path, "w") as f:
            json.dump(self.settings, f, indent=4)


    def _save_current_profile_as(self):
        self.after(100, self._do_save_profile_as)

    def _do_save_profile_as(self):
        if not self.current_actions:
            messagebox.showwarning("Empty", "No data to save.")
            return
        self.update_idletasks()
        name = ModernInputDialog(self, "Save As...", "Enter new profile name:").get_result()
        if name:
            self.profile_mgr.save_profile(name, self.current_actions)
            self._load_profile_list()
            self._log(f"Profile saved as '{name}'.")
        self.lift()
        self.focus_force()

    # ── Chain Storage ─────────────────────────────────────────
    def _save_chain_file(self):
        """Save the current schedule to the default configuration file."""
        if not self.chain_items:
            messagebox.showwarning("Empty", "No schedule to save.")
            return
        
        try:
            from profile_manager import CHAIN_FILE
            self.profile_mgr.save_chain_to_file(CHAIN_FILE, self.chain_items)
            self._log("Schedule saved to default configuration.")
        except Exception as e:
            self._log(f"Failed to save schedule: {e}")
            logging.error(f"Error saving chain: {e}", exc_info=True)

    def _auto_load_chain(self):
        """Automatically load the schedule from the default configuration file."""
        try:
            from profile_manager import CHAIN_FILE
            if os.path.exists(CHAIN_FILE):
                items = self.profile_mgr.load_chain_from_file(CHAIN_FILE)
                if items:
                    self.chain_items = items
                    self._refresh_chain_table()
                    self._log("Previous schedule loaded automatically.")
        except Exception as e:
            logging.error(f"Error auto-loading chain: {e}")

    # ══════════════════════════════════════════════════════════
    #  THEME
    # ══════════════════════════════════════════════════════════
    def _toggle_theme(self):
        mode = "light" if self.theme_switch.get() else "dark"
        ctk.set_appearance_mode(mode)
        self._apply_theme()

    def _apply_theme(self):
        is_light = self.theme_switch.get()
        # ── Treeview colors ──
        if is_light:
            bg    = "#ffffff"
            fg    = "#1a2035"
            fbg   = "#ffffff"
            hbg   = "#e8edf5"
            hfg   = "#475569"
            sbg   = "#1e3a5f"
            sfg   = "#60a5fa"
            lbg   = "#f0f4f9"
            lfg   = "#1a2035"
            lsbg  = "#1e3a5f"
            lsfg  = "#60a5fa"
        else:
            bg    = "#111827"
            fg    = "#e2e8f0"
            fbg   = "#111827"
            hbg   = "#0a0d14"
            hfg   = "#475569"
            sbg   = "#1e3a5f"
            sfg   = "#60a5fa"
            lbg   = "#111827"
            lfg   = "#e2e8f0"
            lsbg  = "#1e3a5f"
            lsfg  = "#60a5fa"

        try:
            self.style.theme_use("clam")
        except: pass

        self.style.configure("Treeview",
                              background=bg,
                              foreground=fg,
                              fieldbackground=fbg,
                              borderwidth=0,
                              rowheight=28,
                              font=("Helvetica", 11))
        self.style.map("Treeview",
                       background=[("selected", sbg)],
                       foreground=[("selected", sfg)])
        self.style.configure("Treeview.Heading",
                              background=hbg,
                              foreground=hfg,
                              relief="flat",
                              font=("Helvetica", 9, "bold"),
                              padding=(6, 6))
        self.style.map("Treeview.Heading",
                       background=[("active", hbg)])

        # ── Listboxes ──
        for lb in [self.profile_listbox]:
            try: lb.configure(bg=lbg, fg=lfg,
                               selectbackground=lsbg,
                               selectforeground=lsfg)
            except: pass
        if hasattr(self, "sched_profile_listbox"):
            try: self.sched_profile_listbox.configure(
                    bg=lbg, fg=lfg,
                    selectbackground=lsbg, selectforeground=lsfg)
            except: pass

        # ── Switch label ──
        self.theme_switch.configure(text="Light Mode" if is_light else "Dark Mode")

    # ══════════════════════════════════════════════════════════
    #  PROFILE MANAGEMENT
    # ══════════════════════════════════════════════════════════
    def _load_profile_list(self):
        profiles = self.profile_mgr.list_profiles()
        # Sidebar list
        self.profile_listbox.delete(0, tk.END)
        for name in profiles:
            self.profile_listbox.insert(tk.END, name)
        # Schedule tab mirror list
        if hasattr(self, 'sched_profile_listbox'):
            self.sched_profile_listbox.delete(0, tk.END)
            for name in profiles:
                self.sched_profile_listbox.insert(tk.END, name)
        
        # Restore selection if it exists
        if self.current_profile:
            self._sync_listbox_selection(self.current_profile)

    def _sync_listbox_selection(self, name):
        """Synchronize selection across all profile listboxes without triggering events."""
        for lb in [self.profile_listbox, self.sched_profile_listbox]:
            try:
                all_items = lb.get(0, tk.END)
                lb.selection_clear(0, tk.END)
                if name in all_items:
                    idx = list(all_items).index(name)
                    lb.selection_set(idx)
                    lb.see(idx)
            except Exception as e:
                logging.debug(f"Sync selection failed for {lb}: {e}")

    def _on_profile_select(self, event):
        """Handle profile selection from Editor or Schedule listboxes."""
        if getattr(self, '_syncing_selection', False):
            return
            
        widget = event.widget
        sel = widget.curselection()
        if not sel:
            return
        
        name = widget.get(sel[0])
        self._activate_profile(name)

    def _activate_profile(self, name):
        """Load and activate a profile by name, synchronizing all UI components."""
        self._syncing_selection = True
        try:
            actions = self.profile_mgr.load_profile(name)
            if actions is not None:
                self.current_profile = name
                self.current_actions = actions
                pass  # header stays as SSV AUTOMATE
                if hasattr(self, 'editor_profile_lbl'):
                    pass  # editor_profile_lbl removed
                    pass  # editor_export_lbl removed
                # Ensure visibility in light mode
                
                self._sync_listbox_selection(name)
                self._refresh_table()
                self.update_idletasks()

                # Enable buttons
                btns = [
                    self.btn_record, self.btn_edit_profile, self.btn_save_current,
                    self.btn_save_as, self.btn_delete_profile, self.btn_play,
                    self.btn_play_step, self.btn_checkpoint, self.btn_loading_check,
                    self.btn_open_excel, self.btn_open_app, self.btn_excel_export,
                    self.btn_select_dir, self.btn_select_items
                ]
                for btn in btns:
                    if btn: btn.configure(state="normal")
                
                self._log(f"Profile activated: {name} ({len(actions)} steps).")
            else:
                messagebox.showerror("Error", f"Could not load profile: {name}\nFile may be missing or corrupted.")
                self._log(f"Failed to load profile: {name}")
        except Exception as e:
            logging.error(f"Error in _activate_profile: {e}", exc_info=True)
            messagebox.showerror("Internal Error", f"An unexpected error occurred while activating profile:\n{e}")
        finally:
            self._syncing_selection = False

    def _auto_switch_profile(self, name):
        """Automatically switch the main UI to display the given profile (used during chain)."""
        self.after(0, lambda: self._activate_profile(name))

    def _create_profile(self):
        self.update_idletasks()
        name = ModernInputDialog(self, "New Profile", "Enter new profile name:").get_result()
        if not name:
            return
        self.profile_mgr.save_profile(name, [])
        self._load_profile_list()
        
        # Automatically select and activate the new profile via unified method
        self._activate_profile(name)
        self._log(f"Created profile: {name}")
        self.lift()
        self.focus_force()

    def _delete_profile(self):
        sel = self.profile_listbox.curselection()
        if not sel:
            return
        name = self.profile_listbox.get(sel[0])
        if messagebox.askyesno("Delete", f"Are you sure you want to delete profile '{name}'?"):
            self.profile_mgr.delete_profile(name)
            self._load_profile_list()
            self.current_profile = ""
            self.current_actions = []
            self._refresh_table()
            if hasattr(self, 'editor_profile_lbl'):
                self.editor_profile_lbl.configure(text="Select a profile to start")
                pass  # editor_export_lbl removed
            self.btn_record.configure(state="disabled")
            self.btn_edit_profile.configure(state="disabled")
            self.btn_save_current.configure(state="disabled")
            self.btn_save_as.configure(state="disabled")
            self.btn_delete_profile.configure(state="disabled")
            self.btn_play.configure(state="disabled")
            self.btn_play_step.configure(state="disabled")
            self.btn_checkpoint.configure(state="disabled")
            self.btn_loading_check.configure(state="disabled")
            self.btn_open_app.configure(state="disabled")
            self.btn_excel_export.configure(state="disabled")
            self._log(f"Deleted profile: {name}")

    def _save_current_profile(self):
        if not self.current_profile:
            name = ModernInputDialog(self, "Save Profile", "Enter profile name:").get_result()
            if not name:
                return
            self.current_profile = name

        self.profile_mgr.save_profile(self.current_profile, self.current_actions)
        self._load_profile_list()
        self._log(f"Saved profile: {self.current_profile} ({len(self.current_actions)} actions)")

    # ══════════════════════════════════════════════════════════
    #  TABLE
    # ══════════════════════════════════════════════════════════
    def _refresh_table(self):
        """Clear and rebuild the action table from current_actions list."""
        self.tree.delete(*self.tree.get_children())

        for i, action in enumerate(self.current_actions):
            try:
                if not isinstance(action, dict):
                    continue
                step = i + 1
                atype_raw = action.get('type', 'unknown')
                atype = atype_raw.capitalize()
                obj_name = action.get('object_name', action.get('element', ''))
                delay = action.get('delay', 0)

                # Format target string
                if atype_raw == 'click':
                    target = f"Click {action.get('button', 'left')} @ ({action.get('x', 0)}, {action.get('y', 0)})"
                elif atype_raw == 'key':
                    target = f"Type Key: {action.get('key', 'None')}"
                elif atype_raw == 'hotkey':
                    target = f"Hotkey: {'+'.join(action.get('keys', []))}"
                elif atype_raw == 'scroll':
                    target = f"Scroll (dy={action.get('dy', 0)}) @ ({action.get('x', 0)}, {action.get('y', 0)})"
                elif atype_raw == 'type_text':
                    target = f"Type Text: {action.get('text', '')}"
                elif atype_raw == 'screen_checkpoint':
                    target = "Screen Checkpoint"
                    obj_name = f"Region: {action.get('region', '')}"
                elif atype_raw == 'loading_check':
                    target = "⏳ Loading Check"
                    obj_name = f"Wait Max {action.get('timeout', 30)}s @ {action.get('region', '')}"
                elif atype_raw == 'drag':
                    target = f"Drag: ({action.get('x1', 0)}, {action.get('y1', 0)}) → ({action.get('x2', 0)}, {action.get('y2', 0)})"
                elif atype_raw == 'select_items_by_name':
                    items = action.get('items', [])
                    target = f"☑ Select {len(items)} Items: {', '.join(items[:3])}{'...' if len(items) > 3 else ''}"
                    obj_name = f"Window: {action.get('window_name', 'RankTrend')}"
                    atype = "SelectItem"
                elif atype_raw == 'open_app':
                    target = f"🚀 Open App: {action.get('app_name', 'Unknown')}"
                    obj_name = "Auto Launch"
                elif atype_raw == 'export_excel':
                    fname = action.get('filename', 'Export_{DATETIME}.xlsx')
                    sm = action.get('select_mode', 'standard')
                    as_text = f"All ({sm})" if action.get('auto_select', False) else "Manual"
                    target = f"📊 Export {as_text} → {fname}"
                    export_path = action.get('export_dir', 'exports')
                    obj_name = f"Delay: {action.get('copy_delay', 1.5)}s → {os.path.basename(export_path)}/{fname}"
                    atype = "Excel"
                else:
                    target = str(action)

                # Timeout chỉ hiện cho Click action
                timeout = action.get('smart_wait_timeout', "") if atype_raw == 'click' else ""
                self.tree.insert("", tk.END, values=(step, atype, target, obj_name, delay, timeout))
            except Exception as e:
                logging.error(f"Error drawing step {i}: {e}")
                self.tree.insert("", tk.END, values=(i+1, "ERROR", f"Failed to display step: {e}", "CORRUPT DATA", 0))
        
        self.update_idletasks()
        
        # Auto-scroll and select
        children = self.tree.get_children()
        if not children:
            return

        if self.recorder.is_recording:
            last_item = children[-1]
            self.tree.see(last_item)
            self.tree.selection_set(last_item)
        else:
            # Select first item if nothing is selected (UX improvement)
            if not self.tree.selection():
                first_item = children[0]
                self.tree.selection_set(first_item)
                self.tree.see(first_item)

    def _on_table_double_click(self, event):
        """Unified item editing: double-click ANY part of the row to edit."""
        item = self.tree.identify_row(event.y)
        column = self.tree.identify_column(event.x)
        if not item:
            return

        index = self.tree.index(item)
        if index >= len(self.current_actions):
            return
            
        action = self.current_actions[index]
        atype = action.get('type', '')
        values = self.tree.item(item, "values")

        # Column-specific overrides first
        # #1: Idx, #2: Type, #3: Details, #4: Object, #5: Delay, #6: Timeout

        if column == "#6":  # Timeout Column - Smart Wait timeout per step
            old_t = action.get('smart_wait_timeout', 20)
            res = ModernInputDialog(self, "Edit Smart Wait Timeout",
                "Timeout toi da cho Smart AI Wait (giay). Mac dinh: 20s",
                initial_value=float(old_t), value_type=float).get_result()
            if res is not None:
                action['smart_wait_timeout'] = max(0, round(float(res), 0))
                self._refresh_table()
            return

        elif column == "#5":  # Delay Column
            old = action.get('delay', values[4])
            res = ModernInputDialog(self, "Edit Delay", "Delay (seconds):", initial_value=float(old), value_type=float).get_result()
            if res is not None:
                action['delay'] = round(float(res), 2)
                self._refresh_table()
            return

        elif column == "#4":  # Object Name Column
            old = action.get('object_name', values[3])
            res = ModernInputDialog(self, "Edit Object", "Object Name / Description:", initial_value=old).get_result()
            if res is not None:
                action['object_name'] = res
                self._refresh_table()
            return

        # DEFAULT: Edit the main action details (Coordinates, Text, etc.)
        if atype == 'click':
            x = ModernInputDialog(self, "Edit Click", "X Coordinate:", initial_value=action.get('x', 0), value_type=int).get_result()
            if x is not None:
                y = ModernInputDialog(self, "Edit Click", "Y Coordinate:", initial_value=action.get('y', 0), value_type=int).get_result()
                if y is not None:
                    action['x'] = x
                    action['y'] = y
                    self._refresh_table()

        elif atype == 'type_text':
            new_text = ModernInputDialog(self, "Edit Text", "Text to type:", initial_value=action.get('text', '')).get_result()
            if new_text is not None:
                action['text'] = new_text
                # Sync object name if it follows the "Type: X" pattern
                if action.get('object_name', '').startswith("Type:"):
                    action['object_name'] = f"Type: {new_text}"
                self._refresh_table()

        elif atype == 'key':
            new_key = ModernInputDialog(self, "Edit Key", "Key name:", initial_value=action.get('key', '')).get_result()
            if new_key is not None:
                action['key'] = new_key
                if action.get('object_name', '').startswith("Key:"):
                    action['object_name'] = f"Key: {new_key}"
                self._refresh_table()

        elif atype == 'drag':
            x1 = ModernInputDialog(self, "Edit Drag", "Start X:", initial_value=action.get('x1', 0), value_type=int).get_result()
            if x1 is not None:
                y1 = ModernInputDialog(self, "Edit Drag", "Start Y:", initial_value=action.get('y1', 0), value_type=int).get_result()
                if y1 is not None:
                    x2 = ModernInputDialog(self, "Edit Drag", "End X:", initial_value=action.get('x2', 0), value_type=int).get_result()
                    if x2 is not None:
                        y2 = ModernInputDialog(self, "Edit Drag", "End Y:", initial_value=action.get('y2', 0), value_type=int).get_result()
                        if y2 is not None:
                            action.update({'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2})
                            self._refresh_table()

        elif atype == 'export_excel':
            init_data = {
                'filename': action.get('filename', 'Export_{DATETIME}.xlsx'),
                'export_dir': action.get('export_dir', os.path.join(os.getcwd(), "exports")),
                'select_mode': action.get('select_mode', 'Shift+End'),
                'template_file': action.get('template_file', 'None'),
                'pagedown_count': action.get('pagedown_count', 100),
            }
            templates = ["None"]
            try:
                form_dir = os.path.join(os.getcwd(), "form")
                if os.path.exists(form_dir):
                    templates += sorted([f for f in os.listdir(form_dir) if f.lower().endswith('.xlsx')])
            except: pass
            
            res = ExcelEditDialog(self, init_data, templates).get_result()
            if res:
                action.update(res)
                folder_name = os.path.basename(action['export_dir']) if action['export_dir'] else "exports"
                action['object_name'] = f"{folder_name}/{action['filename']}"
                self._refresh_table()

        elif atype == 'select_items_by_name':
            # Edit danh sách items
            current_items = action.get('items', [])
            current_str = ', '.join(current_items)
            res = ModernInputDialog(self, "Edit Select Items",
                "Danh sách item cần chọn (phân cách bằng dấu phẩy):",
                initial_value=current_str).get_result()
            if res is not None:
                new_items = [x.strip() for x in res.split(',') if x.strip()]
                action['items'] = new_items
                action['object_name'] = f"{len(new_items)} items: {', '.join(new_items[:3])}{'...' if len(new_items) > 3 else ''}"
                self._refresh_table()

        elif atype in ('loading_check', 'screen_checkpoint', 'checkpoint'):
            title = "Edit Screen Checkpoint" if 'checkpoint' in atype else "Edit Loading Check"
            res = CheckpointEditDialog(self, title, action).get_result()
            if res:
                action.update(res)
                prefix = "Check" if 'checkpoint' in atype else "Wait"
                action['object_name'] = f"{prefix} Max {action['timeout']}s (Sim < {action['threshold']})"
                self._refresh_table()

        # Sync with recorder list if we are editing during a recording/pause session
        if self.recorder and index < len(self.recorder.actions):
            if self.recorder.actions[index]['type'] == atype:
                self.recorder.actions[index] = action

        self.lift()
        self.focus_force()

    def _on_table_select(self, event):
        """Handle selection change with debouncing to prevent UI spam/Tcl errors."""
        if not hasattr(self, 'preview_timer'):
            self.preview_timer = None

        if self.preview_timer:
            try:
                self.after_cancel(self.preview_timer)
            except: pass
        
        sel = self.tree.selection()
        if not sel: return
        
        index = self.tree.index(sel[0])
        if index < len(self.current_actions):
            action = self.current_actions[index]
            self.preview_timer = self.after(200, lambda: self._show_step_preview(action, index + 1))

    def _show_step_preview(self, action, step_num):
        """Update the preview panel with multi-layer Tcl handle protection."""
        self.preview_timer = None
        
        # Determine if this type SHOULD have an image
        atype = action.get('type', 'unknown')
        img_b64 = action.get('thumbnail_base64') or action.get('image_b64') or action.get('image_base64')
        img_path = action.get('image_path')
        
        info = f"Step {step_num}: {atype.upper()}\n"
        if atype in ('click', 'drag'):
            info += f"Target: ({action.get('x', action.get('x1', 0))}, {action.get('y', action.get('y1', 0))})"
        elif atype == 'screen_checkpoint':
            reg = action.get('region', [0, 0, 0, 0])
            info += f"Region: {reg}"

        # Try to load image
        pil_img = None
        try:
            if img_path:
                paths_to_try = [
                    os.path.join(self.profile_mgr.profiles_dir, img_path),
                    os.path.join(self.profile_mgr.profiles_dir, f"{self.current_profile}_images", os.path.basename(img_path)),
                    os.path.join(self.profile_mgr.profiles_dir, self.current_profile, img_path),
                    os.path.join(self.profile_mgr.profiles_dir, self.current_profile, os.path.basename(img_path)),
                    os.path.join(img_path) if os.path.isabs(img_path) else img_path
                ]
                for p in paths_to_try:
                    if os.path.exists(p):
                        pil_img = Image.open(p)
                        break
            
            if not pil_img and img_b64 and len(str(img_b64)) > 100:
                import io, base64
                raw_data = base64.b64decode(img_b64)
                pil_img = Image.open(io.BytesIO(raw_data))
        except Exception as e:
            logging.error(f"[Preview] Load error for step {step_num}: {e}")

        # Update UI directly without "Loading..." flash if we already have the info
        if pil_img:
            self._render_preview_image(pil_img, info, step_num)
        else:
            self.preview_image_ref = None
            try:
                self.preview_img_label.config(image="", text="No image available\nfor this step")
                self.preview_info_label.configure(text=info)
            except: pass

        self.btn_update_preview.configure(state="normal")

    def _render_preview_image(self, pil_img, info, step_num):
        """Final image rendering with stability retry logic."""
        try:
            # Resize
            img = pil_img
            
            # Larger preview (fitting fixed width container)
            max_w, max_h = 300, 240
            ratio = min(max_w/img.width, max_h/img.height)
            new_size = (int(img.width * ratio), int(img.height * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)
            
            # PhotoImage creation
            tk_img = ImageTk.PhotoImage(img, master=self)
            
            # Protection against GC
            self.preview_image_ref = tk_img
            self.preview_img_label.image = tk_img 
            
            self.preview_img_label.config(image=tk_img, text="")
            self.preview_info_label.configure(text=info)
        except Exception as e:
            self.preview_image_ref = None
            self.preview_img_label.config(image="", text=f"Load Error:\n{type(e).__name__}")
            logging.error(f"[Preview] Error rendering step {step_num}: {e}")

    def _capture_step_image(self):
        """Manually capture a thumbnail for the currently selected step."""
        sel = self.tree.selection()
        if not sel: return
        
        index = self.tree.index(sel[0])
        if index >= len(self.current_actions): return
        
        action = self.current_actions[index]
        if action['type'] not in ('click', 'drag'):
            messagebox.showinfo("Wait", "Currently only Click/Drag steps support updating the preview image.")
            return

        x = action.get('x', action.get('x1'))
        y = action.get('y', action.get('y1'))
        
        # Hide window briefly to capture screen behind it
        self.withdraw()
        self.after(500, lambda: self._do_capture_step_image(index, x, y))

    def _do_capture_step_image(self, index, x, y):
        try:
            from PIL import ImageGrab, ImageDraw
            import io, base64
            
            size = 60
            ix, iy = int(x), int(y)
            bbox = (ix - size, iy - size, ix + size, iy + size)
            img = ImageGrab.grab(bbox=bbox)
            
            # Crosshair
            draw = ImageDraw.Draw(img)
            draw.line((size-10, size, size+10, size), fill="red", width=2)
            draw.line((size, size-10, size, size+10), fill="red", width=2)
            
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            thumb_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
            
            # Update action and UI
            self.current_actions[index]['thumbnail_base64'] = thumb_b64
            self._show_step_preview(self.current_actions[index], index + 1)
            self._log(f"Captured preview image for Step {index+1}")
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed to capture screen: {e}")
        finally:
            self.deiconify()

    def _move_up(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = self.tree.index(sel[0])
        if idx > 0:
            self.current_actions[idx], self.current_actions[idx - 1] = \
                self.current_actions[idx - 1], self.current_actions[idx]
            self._refresh_table()
            new_item = self.tree.get_children()[idx - 1]
            self.tree.selection_set(new_item)
            self.tree.see(new_item)

    def _move_down(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = self.tree.index(sel[0])
        if idx < len(self.current_actions) - 1:
            self.current_actions[idx], self.current_actions[idx + 1] = \
                self.current_actions[idx + 1], self.current_actions[idx]
            self._refresh_table()
            new_item = self.tree.get_children()[idx + 1]
            self.tree.selection_set(new_item)
            self.tree.see(new_item)

    def _remove_step(self):
        sel = self.tree.selection()
        if not sel:
            return
        
        count = len(sel)
        msg = "Do you want to delete the selected step?" if count == 1 else f"Do you want to delete {count} selected steps?"
        
        if messagebox.askyesno("Confirm", msg):
            # Sort indices descending to avoid shifting
            indices = sorted([self.tree.index(i) for i in sel], reverse=True)
            for idx in indices:
                if 0 <= idx < len(self.current_actions):
                    self.current_actions.pop(idx)
            self._refresh_table()
            self._log(f"Deleted {count} steps.")

    def _clear_all_steps(self):
        if not self.current_actions:
            return
        if messagebox.askyesno("Confirm", "Do you want to clear all steps in this profile?"):
            self.current_actions = []
            if self.recorder.is_recording:
                self.recorder.actions = []
            self._refresh_table()
            self._log("Cleared all steps.")

    def _edit_profile(self):
        if not self.current_profile:
            return
        self.append_mode = True
        self.btn_record.configure(text="⏺ APPEND", fg_color="#d35400")
        self._log(f"Edit Mode: Next recording will append to '{self.current_profile}'")

    # ══════════════════════════════════════════════════════════
    #  RECORDING
    # ── Recorder Callbacks ─────────────────────────────────────

    def _toggle_recording(self):
        if self.recorder.is_recording:
            return  # Already recording

        if not self.current_profile:
            messagebox.showwarning("No Profile Selected", "Please select or create a profile before recording.")
            return

        initial_actions = None
        log_msg = f"Recording: {self.current_profile}"
        
        if self.append_mode:
            initial_actions = self.current_actions
            log_msg = f"Appending to: {self.current_profile}"
            self.append_mode = False
            self.btn_record.configure(text="⏺ RECORD", fg_color="#c0392b")
        else:
            self.current_actions = []
            
        self.recorder.actions = []  # Clear internal list regardless, will be set in start()
        
        # Don't disable record button here, it will be handled by stop/cancel
        self.btn_play.configure(state="disabled")
        self.btn_edit_profile.configure(state="disabled")
        self.btn_checkpoint.configure(state="disabled")
        self.btn_loading_check.configure(state="disabled")
        self.btn_open_app.configure(state="disabled")
        self.btn_excel_export.configure(state="disabled")
        self.btn_select_dir.configure(state="disabled")
        self._log(f"{log_msg}... Use control bar to stop.")

        # Ignore our main window so we don't record clicks on the tool itself
        if hasattr(self.recorder, 'ignore_hwnds'):
            self.recorder.ignore_hwnds.clear()
            # Try to get the real native handle
            try:
                import win32gui
                hwnd = self.winfo_id()
                self.recorder.ignore_hwnds.add(hwnd)
                # Also ignore the top level just in case
                self.recorder.ignore_hwnds.add(win32gui.GetParent(hwnd))
            except:
                self.recorder.ignore_hwnds.add(self.winfo_id())

        self.recorder.start(initial_actions=initial_actions)

        # Show overlay + control bar
        if not self.overlay:
            self.overlay = RecordingOverlay()
        else:
            self.overlay.deiconify()
            self.overlay.flash()

        if not self.control_bar:
            self.control_bar = ControlBar(
                on_stop=self._stop_recording,
                on_pause=self._pause_recording,
                on_resume=self._resume_recording,
                on_cancel=self._cancel_recording,
                on_checkpoint=self._checkpoint_during_recording,
                on_loading_check=self._loading_check_during_recording,
                on_excel=self._excel_during_recording,
                on_copy=self._copy_during_recording,
                on_paste=self._paste_during_recording,
                on_date=self._date_during_recording
            )
        else:
            self.control_bar.deiconify()
            self.control_bar.set_paused(False)

    def _date_during_recording(self):
        """Prompt user for dynamic date macros and append actions."""
        if not self.recorder.is_paused:
            self._pause_recording()
            
        top = ctk.CTkToplevel(self)
        top.title("Auto Date")
        top.geometry("280x240")
        top.attributes('-topmost', True)
        ctk.CTkLabel(top, text="Select date macro:", font=("Helvetica", 13, "bold")).pack(pady=(10,5))
        
        selected_macro = tk.StringVar(value="")
        def set_macro(m=None):
            if m is None:
                val = minus_var.get().strip()
                if val.isdigit():
                    m = f"{{TODAY-{val}}}"
                else:
                    return
            selected_macro.set(m)
            top.destroy()
            
        btn_frame = ctk.CTkFrame(top, fg_color="transparent")
        btn_frame.pack(fill="x", padx=10, pady=2)
        ctk.CTkButton(btn_frame, text="First Day", command=lambda: set_macro("{FIRST_DAY}")).pack(pady=4)
        ctk.CTkButton(btn_frame, text="End Day", command=lambda: set_macro("{LAST_DAY}")).pack(pady=4)
        ctk.CTkButton(btn_frame, text="Today", command=lambda: set_macro("{TODAY}")).pack(pady=4)
        
        custom_frame = ctk.CTkFrame(top, fg_color="transparent")
        custom_frame.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(custom_frame, text="Offset:", width=60).pack(side="left", padx=(5,0))
        minus_var = tk.StringVar(value="1")
        entry = ctk.CTkEntry(custom_frame, textvariable=minus_var, width=40)
        entry.pack(side="left", padx=5)
        ctk.CTkButton(custom_frame, text="Apply (Today-X)", width=120, command=lambda: set_macro(None)).pack(side="left", padx=2)
        
        self.wait_window(top)
        val = selected_macro.get()
        if val:
            delay = self.recorder.get_elapsed_delay()
            
            # Action 1: Go to End + Backspace 8 times
            bs_action = {
                "type": "key", "key": "cleardate_8", "element": "",
                "object_name": "Clear Masked Input", "delay": delay
            }
            self.recorder.actions.append(bs_action)
            self._on_recorded_action(bs_action)
            
            # Action 2: Type Date string
            type_action = {
                "type": "type_text", "text": val, "element": "",
                "object_name": f"Dynamic Date: {val}", "delay": 0.5
            }
            self.recorder.actions.append(type_action)
            self._on_recorded_action(type_action)
            
            self._log(f"Macro Date added: Clear + {val}")
        
        self._resume_recording()

    def _copy_during_recording(self):
        """Manually insert a Ctrl+C hotkey during recording."""
        delay = self.recorder.get_elapsed_delay()
        action = {
            "type": "hotkey", "keys": ["ctrl", "c"], "element": "",
            "object_name": "Hotkey: ctrl+c", "delay": delay
        }
        self.recorder.actions.append(action)
        self._on_recorded_action(action)
        # Perform physical action
        pyautogui.hotkey('ctrl', 'c')

    def _paste_during_recording(self):
        """Manually insert a Ctrl+V hotkey during recording."""
        delay = self.recorder.get_elapsed_delay()
        action = {
            "type": "hotkey", "keys": ["ctrl", "v"], "element": "",
            "object_name": "Hotkey: ctrl+v", "delay": delay
        }
        self.recorder.actions.append(action)
        self._on_recorded_action(action)
        # Perform physical action
        pyautogui.hotkey('ctrl', 'v')

    def _checkpoint_during_recording(self):
        """Called from control bar during recording to insert a checkpoint."""
        # Capture real delay from last action to now
        self._manual_step_delay = self.recorder.get_elapsed_delay()
        
        # Pause recording temporarily
        self.recorder.pause()
        if self.overlay:
            self.overlay.set_paused(True)
        if self.control_bar:
            self.control_bar.withdraw()  # Hide bar temporarily

        time.sleep(0.3)
        self._select_region_for_checkpoint()

    def _loading_check_during_recording(self):
        """Called from control bar during recording to insert a loading check."""
        # Capture real delay from last action to now
        self._manual_step_delay = self.recorder.get_elapsed_delay()

        self.recorder.pause()
        if self.overlay:
            self.overlay.set_paused(True)
        if self.control_bar:
            self.control_bar.withdraw()

        time.sleep(0.3)
        self._select_region_for_checkpoint(is_loading_check=True)

    def _excel_during_recording(self):
        """Called from control bar during recording to insert an excel export step."""
        # Capture real delay from last action to now
        self._manual_step_delay = self.recorder.get_elapsed_delay()

        self.recorder.pause()
        if self.overlay:
            self.overlay.set_paused(True)
        if self.control_bar:
            self.control_bar.withdraw()

        # Excel export always asks for a focus point
        self.after(500, self._insert_excel_export)

    def _pause_recording(self):
        self.recorder.pause()
        if self.overlay:
            self.overlay.set_paused(True)
        self._log("Recording paused.")

    def _resume_recording(self):
        self.recorder.resume()
        if self.overlay:
            self.overlay.set_paused(False)
        if self.control_bar:
            self.control_bar.deiconify()
        self.deiconify() # Ensure main app is visible too if needed
        self._log("Recording resumed.")

    def _stop_recording(self):
        actions = self.recorder.stop()
        self.current_actions = actions

        if self.overlay:
            self.overlay.stop_flash()
            self.overlay.withdraw()
        if self.control_bar:
            self.control_bar.withdraw()

        self._refresh_table()
        self.btn_record.configure(state="normal")
        self.btn_play.configure(state="normal")
        self.btn_play_step.configure(state="normal")
        self.btn_checkpoint.configure(state="normal")
        self.btn_loading_check.configure(state="normal")
        self.btn_open_excel.configure(state="normal")
        self.btn_open_app.configure(state="normal")
        self.btn_excel_export.configure(state="normal")
        self.btn_select_dir.configure(state="normal")
        pass  # header stays as SSV AUTOMATE
        if hasattr(self, 'editor_profile_lbl'):
            pass  # editor_profile_lbl removed
        self._log(f"Recording stopped. {len(actions)} actions captured.")

    def _cancel_recording(self):
        self.recorder.stop()
        if self.overlay:
            self.overlay.stop_flash()
            self.overlay.withdraw()
        if self.control_bar:
            self.control_bar.withdraw()
        self.btn_record.configure(state="normal")
        self.btn_play.configure(state="normal")
        self.btn_play_step.configure(state="normal")
        self.btn_checkpoint.configure(state="normal")
        self.btn_loading_check.configure(state="normal")
        self.btn_open_excel.configure(state="normal")
        self.btn_open_app.configure(state="normal")
        self.btn_excel_export.configure(state="normal")
        self.btn_select_dir.configure(state="normal")
        self._log("Recording cancelled.")

    # ══════════════════════════════════════════════════════════
    #  PLAYBACK
    # ══════════════════════════════════════════════════════════
    def _start_playback_from_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("No Step Selected", "Please select a step in the table to start playback from.")
            return
        idx = self.tree.index(sel[0])
        self._start_playback(start_index=idx)

    def _start_playback(self, start_index=0):
        if not self.current_actions:
            messagebox.showwarning("No Actions", "No actions recorded to play.")
            return

        actions_to_play = self.current_actions[start_index:]
        if not actions_to_play:
            return

        try:
            loops = int(self.loop_entry.get())
        except ValueError:
            loops = 1

        self.player._stop_event.clear()
        self.smart_player._stop_event.clear()
        self.smart_player.is_playing = True
        
        self.btn_play.configure(state="disabled")
        self.btn_play_step.configure(state="disabled")
        self.btn_record.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        
        start_msg = f"Playing {len(actions_to_play)} actions"
        if start_index > 0:
            start_msg = f"Playing from Step {start_index+1} ({len(actions_to_play)} steps)"
        
        self._log(f"{start_msg} ({loops} loops)...")

        # ESC to stop
        self.playback_listener = keyboard.Listener(on_press=self._on_playback_key)
        self.playback_listener.start()

        threading.Thread(target=self._playback_thread, args=(loops, actions_to_play), daemon=True).start()

    def _on_playback_key(self, key):
        try:
            if key == keyboard.Key.esc:
                self._stop_playback()
        except Exception:
            pass

    def _playback_thread(self, loops, actions):
        login_config = self._get_login_config()
        # Set context for dynamic variables
        self.smart_player.current_profile_name = self.current_profile
        self.smart_player.setup_apps = self.setup_apps # Pass in-memory config
        
        # Set physical path for image resolution
        p_path = os.path.join(self.profile_mgr.profiles_dir, f"{self.current_profile}.json")
        self.player.current_profile_path = p_path
        self.smart_player.current_profile_path = p_path

        # ── Sync Robot Intelligence settings từ UI vào player ──
        try:
            use_hl = self.use_highlight_var.get()
            use_silent = self.use_silent_click_var.get()
            use_smart = self.smart_wait_var.get()
            for p in (self.player, self.smart_player):
                p.use_highlight = use_hl
                p.use_native_click = use_silent
                p.smart_wait_enabled = use_smart
        except Exception:
            pass

        # SmartPlayer handles both standard and auto-login playback
        self.smart_player.play(actions, loop_count=loops, login_config=login_config)
        self.after(0, self._cleanup_playback)

    def _stop_playback(self):
        self.player.stop()
        self.smart_player.stop()

    def _cleanup_playback(self):
        if self.playback_listener:
            self.playback_listener.stop()
            self.playback_listener = None
        self.btn_play.configure(state="normal")
        self.btn_play_step.configure(state="normal")
        self.btn_record.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.tree.selection_remove(self.tree.selection())
        self._log("Playback finished.")

    # ══════════════════════════════════════════════════════════
    #  SCREEN CHECKPOINT
    # ══════════════════════════════════════════════════════════
    def _insert_checkpoint(self):
        messagebox.showinfo("Screen Checkpoint",
                            "After clicking OK, select the screen region to capture.\n"
                            "Click and drag to select, then release.")
        time.sleep(0.3)

        # Simple region selector using tkinter
        self._select_region_for_checkpoint()

    def _insert_loading_check(self):
        messagebox.showinfo("Loading Check",
                            "After clicking OK, select the screen region that contains the loading indicator.\n\n"
                            "The tool will wait for this indicator to DISAPPEAR.\n"
                            "If it doesn't disappear within the timeout, YMS will be restarted.")
        time.sleep(0.3)
        self._select_region_for_checkpoint(is_loading_check=True)

    def _insert_excel_export(self):
        """Insert an Excel Export action step at the end of the current profile."""
        raw_filename = self.excel_filename_entry.get().strip()
        if not raw_filename:
            raw_filename = "Export_{DATETIME}.xlsx"
        if not raw_filename.lower().endswith('.xlsx'):
            raw_filename += '.xlsx'

        try:
            copy_delay = float(self.excel_delay_entry.get())
        except (ValueError, AttributeError):
            copy_delay = 1.5

        step = {
            "type": "export_excel",
            "filename": raw_filename,
            "copy_delay": copy_delay,
            "auto_select": self.excel_autoselect_var.get(),
            "select_mode": self.excel_mode_var.get(),
            "pagedown_count": int(self.excel_pgdn_entry.get()) if self.excel_pgdn_entry.get().strip().isdigit() else 100,
            "template_file": self.excel_template_var.get(),
            "export_dir": self.excel_export_dir.get(),
            "object_name": f"{os.path.basename(self.excel_export_dir.get())}/{raw_filename}",
            "element": "",
            "delay": 0.5
        }

        # ENFORCE coordinator picker during creation
        if messagebox.askyesno("Focus Point Setup", "Do you want to select a focus point in the grid?\n(Or 'Copy' button if using Case 2 Copy mode)"):
            def picked(x, y):
                # ── VALIDATION: Check if clicked inside the tool itself ──
                tx, ty = self.winfo_rootx(), self.winfo_rooty()
                tw, th = self.winfo_width(), self.winfo_height()
                
                if tx <= x <= tx + tw and ty <= y <= ty + th:
                    messagebox.showwarning("Wrong Point", 
                        "You clicked INSIDE the SSV tool window!\n\n"
                        "Please click on the YMS Data Table (the grid with data) on the left side of your screen instead.")
                    # Re-launch picker
                    self.after(100, lambda: PointPicker(picked))
                    return

                step['x'] = x
                step['y'] = y
                if self.recorder and self.recorder.is_recording:
                    self.recorder.actions.append(step)
                    self.recorder.resume()
                    if self.overlay: self.overlay.set_paused(False)
                    if self.control_bar: self.control_bar.deiconify()
                    
                self._refresh_table()
                self._log(f"📊 Excel Export step ({self.excel_mode_var.get()}) added → '{raw_filename}'")
            self.after(100, lambda: PointPicker(picked))
            self._refresh_table()
            self._log(f"📊 Excel Export step ({self.excel_mode_var.get()}) added → '{raw_filename}'")

    # Redundant method removed to avoid EXE re-launch bugs

    def _insert_select_items(self):
        """Insert một step Select Items by Name.
        Bước 1: PointPicker → click vào box để detect AutomationId
        Bước 2: Dialog nhập danh sách items
        Recorder bị pause trong suốt quá trình để tránh ghi nhầm thao tác.
        """
        # ── PAUSE recorder ngay lập tức ──
        was_recording = self.recorder.is_recording if self.recorder else False
        if was_recording:
            self.recorder.pause()
            if self.overlay: self.overlay.set_paused(True)
            if self.control_bar: self.control_bar.withdraw()

        def _resume():
            if was_recording:
                self.recorder.resume()
                if self.overlay: self.overlay.set_paused(False)
                if self.control_bar: self.control_bar.deiconify()
            self.lift()
            self.focus_force()

        # ── Map AutomationId → (tên hiển thị, group_automation_id dùng trong player) ──
        # Dùng AutomationId của từng box để scan BoundingRectangle,
        # kiểm tra tọa độ click có nằm trong box đó không.
        BOX_MAP = {
            'ultraGroupBox1':  ('RANK',          'ultraGroupBox1'),
            'ctlItemGroup':    ('Itemgroup',     'ctlItemGroup'),
            'ctlProductGroup': ('Product Group', 'ctlProductGroup'),
            'ctlProcessID':    ('Process ID',    'ctlProcessID'),
            'ctlDeviceID':     ('Device',        'ctlDeviceID'),
            'ctlLotID':        ('Lot ID',        'ctlLotID'),
            'ctlProcess1':     ('Process1',      'ctlProcess1'),
            'ctlProcess2':     ('Process2',      'ctlProcess2'),
        }

        def _on_point_picked(x, y):
            """Callback sau khi user click vào box.
            Thay vì leo parent tree (dễ lỗi), scan tất cả box đã biết
            và kiểm tra tọa độ click có nằm trong BoundingRectangle của box không.
            """
            import uiautomation as _auto
            import time as _time
            _time.sleep(0.2)  # Chờ overlay biến mất

            detected_id = None
            detected_name = None

            try:
                # Tìm cửa sổ YMS
                rank_win = _auto.WindowControl(
                    searchDepth=5, Name="Quality Analysis [RankTrend]"
                )
                if not rank_win.Exists(2):
                    self._log("⚠ Không tìm thấy cửa sổ YMS RankTrend")
                else:
                    # Duyệt tất cả box trong BOX_MAP, tìm box chứa tọa độ (x, y)
                    for aid, (bname, bid) in BOX_MAP.items():
                        ctrl = rank_win.Control(searchDepth=10, AutomationId=aid)
                        if not ctrl.Exists(0.3):
                            continue
                        rect = ctrl.BoundingRectangle
                        if rect.left <= x <= rect.right and rect.top <= y <= rect.bottom:
                            detected_name = bname
                            detected_id = bid
                            self._log(f"  ✅ Detected: '{bname}' (aid={aid}) rect={rect}")
                            break
            except Exception as e:
                self._log(f"⚠ Detect box lỗi: {e}")

            if not detected_id:
                self._log(f"  ⚠ Không tìm thấy box tại ({x}, {y}). Các box đã biết: {list(BOX_MAP.keys())}")

            if not detected_id:
                messagebox.showwarning("Không nhận ra Box",
                    "Không tìm thấy box hợp lệ tại vị trí đó.\nHãy click vào vùng list của box (Itemgroup, RANK, Product Group...)")
                _resume()
                return

            self._log(f"✅ Detected box: '{detected_name}' (id={detected_id})")

            # ── Dialog nhập items (recorder vẫn pause) ──
            res = ModernInputDialog(self, f"Select Items — {detected_name}",
                f"Nhập tên các item cần chọn trong [{detected_name}] (phân cách bằng dấu phẩy):",
                initial_value="").get_result()

            if not res:
                _resume()
                return

            items = [x.strip() for x in res.split(',') if x.strip()]
            if not items:
                _resume()
                return

            step = {
                "type": "select_items_by_name",
                "items": items,
                "group_automation_id": detected_id,
                "box_name": detected_name,
                "window_name": "Quality Analysis [RankTrend]",
                "checkbox_offset_x": 10,
                "object_name": f"[{detected_name}] {', '.join(items[:3])}{'...' if len(items) > 3 else ''}",
                "element": "",
                "delay": 1.0
            }

            self.current_actions.append(step)
            if was_recording and self.recorder:
                self.recorder.actions.append(step)
            self._refresh_table()
            self._log(f"☑ Added Select Items: [{detected_name}] {items}")
            _resume()

        # ── Hiện PointPicker sau 300ms (để UI kịp vẽ) ──
        self.after(300, lambda: PointPicker(_on_point_picked))

    def _insert_open_excel(self):
        """Action for the 'Open Excel' button: Select a file and insert a step."""
        f_path = safe_askopenfilename(os.getcwd(), "Select Excel file", [("Excel files", "*.xlsx *.xls *.csv"), ("All files", "*.*")])
        if f_path:
            step = {
                "type": "open_excel",
                "path": f_path,
                "object_name": f"Open Excel: {os.path.basename(f_path)}",
                "delay": 2.0
            }
            self.current_actions.append(step)
            if self.recorder and self.recorder.is_recording:
                self.recorder.actions.append(step)
                self.recorder.resume()
                if self.overlay: self.overlay.set_paused(False)
            self._refresh_table()
            self._log(f"Added Open Excel step: {f_path}")
        self.lift()
        self.focus_force()

    def _sync_sidebar_export_path(self, *args):
        """Sync export path label khi export dir thay đổi."""
        path = self.excel_export_dir.get()
        short = path if path else "exports"
        if hasattr(self, 'sidebar_export_lbl'):
            pass  # sidebar_export_lbl removed
        pass  # editor_export_lbl removed

    def _select_export_folder(self):
        """Native fix: Open folder picker directly in the main process to avoid re-launch issues."""
        init_dir = self.excel_export_dir.get()
        if not init_dir or not os.path.isdir(init_dir):
            if getattr(sys, 'frozen', False):
                init_dir = os.path.dirname(sys.executable)
            else:
                init_dir = os.getcwd()
            
        self._log("📂 Opening directory selector...")
        folder = safe_askdirectory(init_dir, "Select Excel export directory")
        
        if folder:
            folder_norm = os.path.normpath(folder)
            self.excel_export_dir.set(folder_norm)
            self._log(f"✅ Directory selected: {os.path.basename(folder_norm)}")
            # Sync sidebar export label
            if hasattr(self, 'sidebar_export_lbl'):
                pass  # sidebar_export_lbl removed
            logging.info(f"Folder selected directly: {folder_norm}")
        else:
            self._log("⚠️ Directory selection cancelled.")
            
        self.lift()
        self.focus_force()

    def _refresh_excel_templates(self):
        """Scan the 'form' directory for .xlsx files and update the dropdown."""
        try:
            form_dir = os.path.join(os.getcwd(), "form")
            if not os.path.exists(form_dir):
                os.makedirs(form_dir, exist_ok=True)
            
            files = [f for f in os.listdir(form_dir) if f.lower().endswith('.xlsx')]
            if not files:
                files = ["None"]
            else:
                files = ["None"] + sorted(files)
            
            self.excel_template_menu.configure(values=files)
            if self.excel_template_var.get() not in files:
                self.excel_template_var.set(files[0])
        except Exception as e:
            logging.error(f"Error refreshing templates: {e}")

    def _open_export_dir(self):
        """Open the 'exports' directory in Windows Explorer."""
        export_dir = os.path.join(os.getcwd(), "exports")
        if not os.path.exists(export_dir):
            os.makedirs(export_dir)
        
        try:
            os.startfile(export_dir)
            self._log(f"Opening folder: {export_dir}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to open folder:\n{e}")

    def _select_region_for_checkpoint(self, is_loading_check=False):
        """Opens a full-screen transparent window for region selection."""
        self.sel_win = tk.Toplevel()
        self.sel_win.attributes("-fullscreen", True)
        self.sel_win.attributes("-alpha", 0.3)
        self.sel_win.attributes("-topmost", True)
        self.sel_win.config(bg="black", cursor="crosshair")

        self.sel_canvas = tk.Canvas(self.sel_win, bg="black", highlightthickness=0)
        self.sel_canvas.pack(fill="both", expand=True)

        self.sel_start = None
        self.sel_rect = None

        self.sel_loading_mark = is_loading_check # Flag for release
        
        # Use captured delay if available, otherwise default to 0.5
        if not hasattr(self, '_manual_step_delay'):
             self._manual_step_delay = 0.5
        
        self.sel_canvas.bind("<ButtonPress-1>", self._sel_on_press)
        self.sel_canvas.bind("<B1-Motion>", self._sel_on_drag)
        self.sel_canvas.bind("<ButtonRelease-1>", self._sel_on_release)

    def _sel_on_press(self, event):
        self.sel_start = (event.x, event.y)
        self.sel_rect = self.sel_canvas.create_rectangle(event.x, event.y, event.x, event.y,
                                                          outline="red", width=2)

    def _sel_on_drag(self, event):
        if self.sel_rect and self.sel_start:
            self.sel_canvas.coords(self.sel_rect, self.sel_start[0], self.sel_start[1], event.x, event.y)

    def _sel_on_release(self, event):
        if not self.sel_start:
            return

        x1, y1 = self.sel_start
        x2, y2 = event.x, event.y
        # Normalize
        region = (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))

        # Cancel if the box is just a click or too small (which crashes PIL Base64 encode)
        if region[2] - region[0] < 5 or region[3] - region[1] < 5:
            self.sel_win.destroy()
            self._log("ℹ Checkpoint cancelled: Region too small or click detected.")
            self._resume_recording()
            return

        self.sel_win.destroy()

        # Capture
        time.sleep(0.2)
        img = capture_region(region)
        img_b64 = image_to_base64(img)

        if self.sel_loading_mark:
            popup_timeout = ModernInputDialog(self, "Loading Check", "Enter timeout (seconds):", initial_value=120, value_type=int).get_result()
            if popup_timeout is None:
                self._log("Loading check cancelled.")
                return
            timeout = float(popup_timeout)
        else:
            timeout = 30.0 # Default
        
        if self.sel_loading_mark:
            threshold = 0.8 # Default for disappearance
            
            # Create a loading check step
            checkpoint = {
                "type": "loading_check",
                "image_b64": img_b64,
                "region": list(region),
                "threshold": threshold,
                "timeout": timeout,
                "element": "",
                "object_name": f"Wait Max {timeout}s (Sim < {threshold})",
                "delay": self._manual_step_delay
            }
            log_suffix = f"Loading check added. Region: {region}"
        else:
            threshold = 0.85 # Default
            
            checkpoint = {
                "type": "screen_checkpoint",
                "image_b64": img_b64,
                "region": list(region),
                "threshold": threshold,
                "timeout": timeout,
                "check_interval": 0.5,
                "element": "",
                "object_name": f"Checkpoint (Thresh {threshold})",
                "delay": self._manual_step_delay
            }
            log_suffix = f"Screen checkpoint added. Region: {region}"

        self.current_actions.append(checkpoint)

        # If we're recording, also add to recorder's actions and resume
        if self.recorder.is_recording:
            self.recorder.actions.append(checkpoint)
            self.recorder.resume()
            if self.overlay:
                self.overlay.set_paused(False)
                self.overlay.show_action(checkpoint)
            if self.control_bar:
                self.control_bar.deiconify()  # Show bar again
            self._log(f"Step inserted during recording. Delay: {self._manual_step_delay}s. {log_suffix}")
            
            # Reset manual delay
            if hasattr(self, '_manual_step_delay'):
                delattr(self, '_manual_step_delay')
        else:
            self._refresh_table()
            self._log(log_suffix)

    # ══════════════════════════════════════════════════════════
    #  PROFILE CHAINING & SCHEDULER
    # ══════════════════════════════════════════════════════════
    def _refresh_chain_table(self):
        for item in self.chain_tree.get_children():
            self.chain_tree.delete(item)
            
        day_map = {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}
        
        for i, entry in enumerate(self.chain_items):
            freq = entry.get("frequency", "Once")
            
            # Format Date column based on frequency
            date_display = "-"
            if freq == "Once":
                # Entry raw_value might contain full YYYY-MM-DD HH:MM:SS
                raw = entry.get("raw_value", "")
                date_display = raw.split(' ')[0] if ' ' in raw else datetime.now().strftime("%Y-%m-%d")
            elif freq == "Weekly":
                days = entry.get("days", [0, 1, 2, 3, 4, 5, 6])
                if len(days) == 7:
                    date_display = "Daily"
                else:
                    date_display = ", ".join([day_map[d] for d in sorted(days)])
            elif freq == "Monthly":
                date_display = f"Day {entry.get('day', 1)}"
            elif freq == "Daily":
                date_display = "Every Day"
            elif freq == "Hourly":
                date_display = "Every Hour"
            elif freq == "Every X Hours":
                date_display = f"Every {entry.get('interval', 2)} hours"

            time_display = str(entry.get("time", entry.get("raw_value", "12:00:00")))
            if freq == "Hourly":
                time_display = str(entry.get("raw_value", ":00")) # Shows minute
            elif freq == "Once" and ' ' in time_display:
                time_display = time_display.split(' ')[1]

            self.chain_tree.insert("", tk.END, values=(
                i + 1,
                entry["profile"],
                freq,
                date_display,
                time_display,
                entry.get("note", "")
            ))

    def _add_to_chain(self):
        # Try Schedule tab listbox first, then fall back to sidebar
        sel = None
        name = None
        if hasattr(self, 'sched_profile_listbox'):
            sel = self.sched_profile_listbox.curselection()
            if sel:
                name = self.sched_profile_listbox.get(sel[0])
        if not name:
            sel = self.profile_listbox.curselection()
            if sel:
                name = self.profile_listbox.get(sel[0])
        if not name:
            messagebox.showinfo("Info", "Please select a profile from the Profile List first.")
            return
        
        self.chain_items.append({
            "profile": name,
            "frequency": "Daily",
            "time": "12:00:00",
            "raw_value": "12:00:00",
            "days": [0, 1, 2, 3, 4, 5, 6],
            "day": 1,
            "note": ""
        })
        self._refresh_chain_table()
        self._log(f"Added {name} to schedule.")

    def _remove_from_chain(self):
        sel = self.chain_tree.selection()
        if sel:
            idx = self.chain_tree.index(sel[0])
            self.chain_items.pop(idx)
            self._refresh_chain_table()

    def _chain_move_up(self):
        sel = self.chain_tree.selection()
        if not sel:
            return
        idx = self.chain_tree.index(sel[0])
        if idx > 0:
            self.chain_items[idx], self.chain_items[idx - 1] = \
                self.chain_items[idx - 1], self.chain_items[idx]
            self._refresh_chain_table()
            new_item = self.chain_tree.get_children()[idx - 1]
            self.chain_tree.selection_set(new_item)

    def _chain_move_down(self):
        sel = self.chain_tree.selection()
        if not sel:
            return
        idx = self.chain_tree.index(sel[0])
        if idx < len(self.chain_items) - 1:
            self.chain_items[idx], self.chain_items[idx + 1] = \
                self.chain_items[idx + 1], self.chain_items[idx]
            self._refresh_chain_table()
            new_item = self.chain_tree.get_children()[idx + 1]
            self.chain_tree.selection_set(new_item)

    def _on_chain_double_click(self, event):
        """Double-click on chain table to edit timing type or value."""
        item = self.chain_tree.identify_row(event.y)
        column = self.chain_tree.identify_column(event.x)
        if not item:
            return
        idx = self.chain_tree.index(item)
        entry = self.chain_items[idx]

        if column == "#3":  # Frequency
            picker = FrequencyPicker(self, initial_value=entry.get("frequency", "Once"))
            new_f = picker.get_result()
            if not new_f or new_f == entry.get("frequency"):
                return
            
            entry["frequency"] = new_f
            
            # Reset values to sensible defaults for new frequency
            now = datetime.now()
            if new_f == "Once":
                entry["raw_value"] = now.strftime("%Y-%m-%d %H:%M:%S")
                entry["time"] = now.strftime("%H:%M:%S")
            elif new_f == "Hourly":
                entry["raw_value"] = f":{now.minute:02d}"
                entry["time"] = f":{now.minute:02d}"
            elif new_f == "Every X Hours":
                entry["interval"] = 2
                entry["time"] = now.strftime("%H:%M:%S")
                entry["raw_value"] = entry["time"]
            elif new_f in ("Daily", "Weekly"):
                entry["time"] = now.strftime("%H:%M:%S")
                entry["raw_value"] = entry["time"]
            elif new_f == "Monthly":
                entry["day"] = 1
                entry["time"] = now.strftime("%H:%M:%S")
                entry["raw_value"] = entry["time"]
            
            self._refresh_chain_table()
            return

        elif column == "#4":  # Date / Days
            freq = entry.get("frequency", "Once")
            if freq == "Once":
                picker = DateTimePicker(self, initial_dt_str=entry.get("raw_value"))
                res = picker.get_result()
                if res:
                    entry["raw_value"] = res # Contains full DT
                    entry["time"] = res.split(' ')[1]
            elif freq == "Weekly":
                picker = WeekdayPicker(self, initial_days=entry.get("days", [0,1,2,3,4,5,6]))
                self.wait_window(picker)
                if picker.result is not None:
                    entry["days"] = picker.result
            elif freq == "Monthly":
                day = ModernInputDialog(self, "Monthly", "Day of month (1-31):", initial_value=entry.get("day", 1), value_type=int).get_result()
                if day:
                    entry["day"] = day
            elif freq == "Every X Hours":
                iv = ModernInputDialog(self, "Interval", "Repeat every X hours:", initial_value=entry.get("interval", 2), value_type=int).get_result()
                if iv:
                    entry["interval"] = iv
            elif freq in ("Daily", "Hourly"):
                messagebox.showinfo("Info", f"Date column is not editable for {freq} frequency.")
            
            self._refresh_chain_table()

        elif column == "#5":  # Time
            freq = entry.get("frequency", "Once")
            if freq == "Hourly":
                current_min = str(entry.get("time", ":00"))
                picker = TimePicker(self, initial_time_str=current_min, title="Hourly Minute", hourly_mode=True)
                new_m = picker.get_result()
                if new_m:
                    entry["raw_value"] = new_m
                    entry["time"] = new_m
            else:
                current_time = str(entry.get("time", "12:00:00"))
                picker = TimePicker(self, initial_time_str=current_time)
                new_t = picker.get_result()
                if new_t:
                    entry["time"] = new_t
                    if freq == "Once":
                        # Update raw_value date part
                        date_part = entry.get("raw_value", "").split(' ')[0] if ' ' in entry.get("raw_value", "") else datetime.now().strftime("%Y-%m-%d")
                        entry["raw_value"] = f"{date_part} {new_t}"
                    else:
                        entry["raw_value"] = new_t
            
            self._refresh_chain_table()

        elif column == "#6":  # Note
            old_note = entry.get("note", "")
            new_note = ModernInputDialog(self, "Edit Note", "Enter new note:", initial_value=old_note).get_result()
            if new_note is not None:
                entry["note"] = new_note
                self._refresh_chain_table()

    def _open_picker(self):
        initial = self.chain_value_entry.get() if ":" in self.chain_value_entry.get() else None
        picker = DateTimePicker(self, initial_dt_str=initial)
        res = picker.get_result()
        if res:
            self.chain_value_entry.delete(0, tk.END)
            self.chain_value_entry.insert(0, res)
            # Switch to Date & Time mode automatically so validation passes
            self.chain_timing_var.set("At Date & Time")

    def _get_next_run_time(self, entry):
        freq = entry.get("frequency", "Once")
        now = datetime.now()
        
        if freq == "Once":
            try:
                # raw_value should be "YYYY-MM-DD HH:MM:SS"
                val = entry["raw_value"]
                target = datetime.strptime(val, "%Y-%m-%d %H:%M:%S")
                return target if target > now else None
            except: return None
            
        elif freq == "Hourly":
            try:
                m_str = entry["time"].replace(":", "")
                m = int(m_str) if m_str else 0
                target = now.replace(minute=m, second=0, microsecond=0)
                if target <= now:
                    target += timedelta(hours=1)
                return target
            except: return None
            
        elif freq == "Every X Hours":
            try:
                t_str = entry.get("time", now.strftime("%H:%M:%S"))
                t_base = datetime.strptime(t_str, "%H:%M:%S").time()
                interval = int(entry.get("interval", 2))
                # Start from the base time today
                next_run = datetime.combine(now.date(), t_base)
                # If the base time was in the past, increment by interval until it's in the future
                while next_run <= now:
                    next_run += timedelta(hours=interval)
                return next_run
            except: return None

        elif freq == "Daily":
            try:
                t_str = entry.get("time", "12:00:00")
                t = datetime.strptime(t_str, "%H:%M:%S").time()
                target = datetime.combine(now.date(), t)
                if target <= now:
                    target += timedelta(days=1)
                return target
            except: return None
            
        elif freq == "Weekly":
            try:
                t_str = entry.get("time", "12:00:00")
                t = datetime.strptime(t_str, "%H:%M:%S").time()
                days = entry.get("days", [0,1,2,3,4,5,6])
                if not days: return None
                
                for i in range(8):
                    target = datetime.combine((now + timedelta(days=i)).date(), t)
                    if target > now and target.weekday() in days:
                        return target
                return None
            except: return None
            
        elif freq == "Monthly":
            try:
                d = entry.get("day", 1)
                t_str = entry.get("time", "12:00:00")
                t = datetime.strptime(t_str, "%H:%M:%S").time()
                
                # Check current month
                try:
                    target = datetime.combine(now.replace(day=d).date(), t)
                except ValueError: # Day too large
                    target = datetime.combine((now.replace(day=1) + timedelta(days=32)).replace(day=d).date(), t)
                
                if target <= now:
                    m = now.month + 1
                    y = now.year
                    if m > 12: m = 1; y += 1
                    target = datetime.combine(datetime(y, m, d).date(), t)
                return target
            except: return None
        return None

    def _run_chain(self, force_now=False):
        if not self.chain_items:
            messagebox.showwarning("Empty List", "Please add a profile to the schedule before running.")
            return

        # NẾU ĐANG CHẠY MÀ ẤN "RUN SCHEDULE" LẦN NỮA THÌ DỪNG LẠI (TOGGLE)
        if self.is_scheduler_active and not force_now:
            self.player._stop_event.set()
            self._log("⏹ Scheduler stop requested...")
            if hasattr(self, 'btn_run_schedule'):
                self.btn_run_schedule.configure(text="⏳ Stopping...", state="disabled")
            return

        # NẾU ĐANG CHẠY MÀ MUỐN "RUN NOW" THÌ CẢNH BÁO
        if self.is_scheduler_active and force_now:
             messagebox.showinfo("Running", "Scheduler is already running. Please stop it first if you want to run manually.")
             return

        try:
            loops = int(self.loop_entry.get())
        except ValueError:
            loops = 1

        # Cập nhật UI trạng thái đang chạy
        self.btn_run_chain.configure(state="disabled")
        if hasattr(self, 'btn_run_schedule'): 
            self.btn_run_schedule.configure(text="⏹ STOP SCHEDULE", fg_color="#c0392b", hover_color="#e74c3c")
        
        self.btn_play.configure(state="disabled")
        self.btn_play_step.configure(state="disabled")
        self.btn_record.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        
        # Clear stop events của cả 2 player
        self.player._stop_event.clear()
        self.smart_player._stop_event.clear()
        try: self.smart_player.stop_event.clear()
        except: pass

        names = [e["profile"] for e in self.chain_items]
        self._log(f"Running chain: {' → '.join(names)}")

        # Global stop listener for chain
        self.playback_listener = keyboard.Listener(on_press=self._on_playback_key)
        if self.playback_listener:
            self.playback_listener.start()

        self.is_scheduler_active = True
        threading.Thread(target=self._chain_thread, args=(list(self.chain_items), loops, force_now), daemon=True).start()

    def _chain_thread(self, chain_entries, loops, force_now=False):
        """
        Main scheduler loop. Dùng chain_entries (snapshot lúc start) thay vì
        self.chain_items trực tiếp để tránh crash khi user edit trong lúc chạy.
        """
        # Helper kiểm tra stop từ cả player lẫn smart_player
        def _should_stop():
            return (self.smart_player._stop_event.is_set()
                    or self.player._stop_event.is_set()
                    or not self.is_scheduler_active)

        try:
            self._log("📅 Scheduler started.")

            while True:
                # Kiểm tra app đang tồn tại
                try:
                    if not self.winfo_exists(): break
                except: break

                if _should_stop():
                    self._log("⏹ Scheduler stopped by user.")
                    return

                now = datetime.now()
                next_runs = []

                # Dùng chain_entries (snapshot) thay vì self.chain_items
                for i, entry in enumerate(chain_entries):
                    nt = self._get_next_run_time(entry)
                    if nt:
                        next_runs.append((nt, i, entry))

                if not next_runs:
                    # Kiểm tra có profile "Once" đã chạy xong không
                    once_done = all(
                        e.get("frequency", "Once") == "Once"
                        for e in chain_entries
                    )
                    if once_done:
                        self.after(0, lambda: self._log("✅ All 'Once' schedules completed."))
                    else:
                        self.after(0, lambda: self._log("⚠ No upcoming schedules found. Check schedule settings."))
                    self.after(0, lambda: self.status_sched_lbl.configure(text="No schedule", text_color="gray"))
                    break

                next_runs.sort()
                target_t, idx, entry = next_runs[0]

                # Update UI next run time
                self.after(0, lambda t=target_t: self.next_run_lbl.configure(text=t.strftime('%H:%M:%S')))
                self.after(0, lambda: self.status_sched_lbl.configure(text="Waiting...", text_color="#e67e22"))

                # Force now: chạy ngay lập tức
                if force_now:
                    target_t = now
                    force_now = False

                # Chờ đến giờ chạy - check stop mỗi giây
                if target_t > now:
                    remaining = (target_t - now).total_seconds()
                    self._log(f"⏳ Next run: {target_t.strftime('%H:%M:%S')} ({remaining:.0f}s)")
                    while datetime.now() < target_t:
                        if _should_stop():
                            self._log("⏹ Scheduler stopped while waiting.")
                            return
                        time.sleep(1)

                if _should_stop(): return

                # ── EXECUTION ──
                self.after(0, lambda: self.status_sched_lbl.configure(text="RUNNING", text_color="#2ecc71"))
                profile_name = entry["profile"]
                self.after(0, lambda i=idx: self._highlight_chain_row(i))
                self.after(0, lambda n=profile_name: self._auto_switch_profile(n))
                self.after(0, lambda n=profile_name: self._log(f"🚀 Running schedule: {n}"))

                actions = self.profile_mgr.load_profile(profile_name)
                if actions:
                    login_config = self._get_login_config()
                    self.smart_player.current_profile_name = profile_name
                    self.smart_player.setup_apps = self.setup_apps

                    p_path = os.path.join(self.profile_mgr.profiles_dir, f"{profile_name}.json")
                    self.player.current_profile_path = p_path
                    self.smart_player.current_profile_path = p_path

                    # ── Sync Robot Intelligence settings (giống _playback_thread) ──
                    try:
                        for p in (self.player, self.smart_player):
                            p.use_highlight = self.use_highlight_var.get()
                            p.use_native_click = self.use_silent_click_var.get()
                            p.smart_wait_enabled = self.smart_wait_var.get()
                    except Exception: pass

                    # Clear stop events trước khi chạy
                    self.player._stop_event.clear()
                    self.smart_player._stop_event.clear()
                    self.smart_player.stop_event.clear()

                    success = self.smart_player.play(
                        actions, loop_count=loops, login_config=login_config
                    )

                    # Scheduler safety net retry
                    if not success and not _should_stop():
                        self.after(0, lambda n=profile_name: self._log(
                            f"⚠ {n} failed. Safety net retry (Attempt 2)..."
                        ))
                        self.smart_player.kill_program()
                        time.sleep(10)
                        if _should_stop(): return

                        needs_main_app = any(a.get('type') == 'open_app' for a in actions)
                        if login_config and login_config.get("enabled") and needs_main_app:
                            self.smart_player._launch_program(login_config)

                        self.player._stop_event.clear()
                        self.smart_player._stop_event.clear()
                        success = self.smart_player.play(
                            actions, loop_count=loops, login_config=login_config
                        )

                    # Update last run status
                    finish_t = datetime.now().strftime("%H:%M:%S")
                    color = "#2ecc71" if success else "#e74c3c"
                    self.after(0, lambda t=finish_t, c=color: self.last_run_lbl.configure(text=t, text_color=c))
                    self.after(0, lambda n=profile_name, s=success: self._log(
                        f"{'✅' if s else '❌'} {n} {'completed' if s else 'failed'}."
                    ))
                else:
                    self.after(0, lambda n=profile_name: self._log(f"⚠ Profile '{n}' not found or empty."))

                # Cooldown giữa các lần chạy
                for _ in range(20):  # 2s cooldown, check stop mỗi 0.1s
                    if _should_stop(): return
                    time.sleep(0.1)

        except Exception as e:
            self.after(0, lambda msg=str(e): self._log(f"❌ Scheduler Error: {msg}"))
            logging.error(f"Scheduler error: {e}", exc_info=True)
        finally:
            self.is_scheduler_active = False
            self.after(0, self._cleanup_chain)
            self.after(0, lambda: self.status_sched_lbl.configure(text="Stopped", text_color="#95a5a6"))

    def _cleanup_chain(self):
        """Restore all buttons and stop listeners after chain ends."""
        self.is_scheduler_active = False
        try:
            if self.playback_listener:
                self.playback_listener.stop()
                self.playback_listener = None
            
            self.btn_run_chain.configure(state="normal")
            if hasattr(self, 'btn_run_schedule'): 
                self.btn_run_schedule.configure(state="normal", text="⏰ Run schedule", fg_color="#34495e", hover_color="#2c3e50")
            
            # Restore main playback buttons
            if self.current_profile:
                self.btn_play.configure(state="normal")
                self.btn_play_step.configure(state="normal")
                self.btn_record.configure(state="normal")
                self.btn_edit_profile.configure(state="normal")
                self.btn_save_current.configure(state="normal")
                self.btn_save_as.configure(state="normal")
                self.btn_delete_profile.configure(state="normal")
            
            self.btn_stop.configure(state="disabled")
            self._log("Profile chain completed.")
        except Exception:
            pass

    def _highlight_chain_row(self, index):
        """Highlight a row in the Profile Chain table."""
        try:
            items = self.chain_tree.get_children()
            if 0 <= index < len(items):
                item = items[index]
                self.chain_tree.selection_set(item)
                self.chain_tree.see(item)
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════
    #  STATUS & TOOLS
    # ══════════════════════════════════════════════════════════
    def _mouse_tracking_thread(self):
        """Background thread to track mouse without blocking GIL or UI."""
        while self._mouse_thread_alive:
            try:
                self._mouse_pos = pyautogui.position()
            except Exception:
                pass
            time.sleep(0.3)

    def _poll_mouse(self):
        """Update live mouse coordinates in the footer using cached position."""
        x, y = self._mouse_pos
        self.mouse_label.configure(text=f"Mouse: {x}, {y}")
        self.after(200, self._poll_mouse) # Slower poll for UI label

    def _update_marquee(self):
        """Circularly scroll the author and member text."""
        text = self.marquee_full_text
        display_width = 80 # Display length in characters
        
        # Create the scrolling effect
        total_len = len(text)
        start = self.marquee_index
        if start + display_width <= total_len:
            display_text = text[start : start + display_width]
        else:
            # Wrap around
            remaining = total_len - start
            display_text = text[start:] + text[: display_width - remaining]
            
        try:
            self.marquee_label.configure(text=display_text)
        except: pass
        
        self.marquee_index = (self.marquee_index + 1) % total_len
        self.after(150, self._update_marquee)

    def _log(self, msg):
        """Thread-safe logging to the status bar and log textbox."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        full_msg = f"[{timestamp}] {msg}"
        
        try:
            # Update status bar
            if threading.current_thread() is threading.main_thread():
                self.status_label.configure(text=msg)
                self._append_to_log(full_msg)
            else:
                self.after(0, lambda: self.status_label.configure(text=msg))
                self.after(0, lambda: self._append_to_log(full_msg))
        except Exception:
            pass

    def _append_to_log(self, msg):
        """Append a message to the log textbox if it exists."""
        if not hasattr(self, 'log_textbox'):
            return
        
        try:
            self.log_textbox.configure(state="normal")
            self.log_textbox.insert("end", msg + "\n")
            self.log_textbox.see("end")
            self.log_textbox.configure(state="disabled")
            
            # Auto-limit lines to maintain performance
            line_count = int(self.log_textbox.index('end-1c').split('.')[0])
            if line_count > 500:
                self.log_textbox.configure(state="normal")
                self.log_textbox.delete("1.0", "100.0")
                self.log_textbox.configure(state="disabled")
        except:
            pass

    def _clear_log(self):
        """Clear all messages from the log textbox."""
        if hasattr(self, 'log_textbox'):
            self.log_textbox.configure(state="normal")
            self.log_textbox.delete("1.0", "end")
            self.log_textbox.configure(state="disabled")

    def _on_player_status(self, msg):
        self.after(0, lambda: self._log(msg))

    def _on_playback_step(self, index):
        """Callback from player - highlight the current step in the table."""
        self.after(0, lambda: self._highlight_row(index))

    def _highlight_row(self, index):
        items = self.tree.get_children()
        if 0 <= index < len(items):
            item = items[index]
            self.tree.selection_set(item)
            self.tree.see(item)

    # ══════════════════════════════════════════════════════════
    #  SYSTEM TRAY & EXIT
    # ══════════════════════════════════════════════════════════
    def _setup_tray(self):
        try:
            icon_path = os.path.join(self.app_dir, "resources", "logo.png")
            if os.path.exists(icon_path):
                image = Image.open(icon_path)
            else:
                image = Image.new('RGB', (64, 64), color=(52, 152, 219))
                draw = ImageDraw.Draw(image)
                draw.rectangle([16, 16, 48, 48], fill=(255, 255, 255))
            
            # Set window icon as well
            if os.path.exists(icon_path):
                try:
                    photo = ImageTk.PhotoImage(image.resize((32, 32)))
                    self.iconphoto(False, photo)
                except: pass

            menu = (item('Show Tool', self._show_from_tray, default=True),
                    item('Exit', self._exit_app))
            self.tray_icon = pystray.Icon("ssv_auto", image, "SSV Automation", menu)
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
        except Exception as e:
            logging.error(f"Tray setup failed: {e}")

    def _show_from_tray(self, icon=None, item=None):
        self.after(0, self.deiconify)
        self.after(0, self.lift)
        self.after(0, self.focus_force)

    def _hide_to_tray(self):
        self.withdraw()
        self._log("Application hidden to system tray.")

    def _exit_app(self, icon=None, item=None):
        if messagebox.askokcancel("Exit", "Do you want to exit SSV Automation Tool?\n(All active tasks and YMS will be closed)"):
            logging.info("Application exiting...")
            
            # 1. Stop components
            try:
                self.player.stop()
                self.smart_player.stop()
                self._mouse_thread_alive = False
            except: pass
            
            # 2. Cleanup tray (dùng try-except kỹ hơn)
            try:
                if self.tray_icon:
                    temp_tray = self.tray_icon
                    self.tray_icon = None
                    temp_tray.stop()
            except: pass
            
            # 3. Kill YMS (Optional cleanup)
            try:
                if hasattr(self, 'smart_player'):
                    self.smart_player.kill_program()
            except: pass
            
            # 4. Final Exit
            try:
                self.quit() # Dừng mainloop trước
            except: pass
            
            os._exit(0) # Thoát hẳn tiến trình
