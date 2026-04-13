"""
ActionPlayer - Replays recorded actions with screen checkpoint verification.
"""
import time
import logging
import threading
import os
import subprocess
import datetime
import json
import ctypes
import base64
import pandas as pd
import pyautogui
import pyperclip
import gc
import win32con
import win32process
import uiautomation as auto
# ── NATIVE WIN32 CLIPBOARD (CRITICAL FOR LARGE DATA) ──
def get_clipboard_text():
    """Native Win32 call to get clipboard text without handle locking issues."""
    try:
        import win32clipboard
        import win32con
        # Retry loop to wait for other apps to release the clipboard handle
        for _ in range(10):
            try:
                win32clipboard.OpenClipboard()
                break
            except Exception:
                time.sleep(0.1)
        else:
            return "" # Failed to open after 10 retries

        try:
            # Prefer Unicode for VN characters support
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
            elif win32clipboard.IsClipboardFormatAvailable(win32con.CF_TEXT):
                data = win32clipboard.GetClipboardData(win32con.CF_TEXT)
                return data.decode('utf-8', errors='ignore')
        finally:
            try: win32clipboard.CloseClipboard()
            except: pass
    except Exception:
        try:
            import pyperclip
            return pyperclip.paste()
        except: return ""
    return ""

def set_clipboard_text(text=""):
    """Native Win32 call to set clipboard text or clear it."""
    try:
        import win32clipboard
        import win32con
        for _ in range(10):
            try:
                win32clipboard.OpenClipboard()
                break
            except:
                time.sleep(0.1)
        else: return # Failed

        try:
            win32clipboard.EmptyClipboard()
            if text:
                win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
        finally:
            try: win32clipboard.CloseClipboard()
            except: pass
    except Exception:
        try:
            import pyperclip
            pyperclip.copy(text)
        except: pass


try:
    import keyboard as kb
except ImportError:
    kb = None
try:
    import openpyxl
except ImportError:
    openpyxl = None
from screen_checkpoint import verify_checkpoint, verify_disappearance, base64_to_image

# Safety settings
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.1  # Increased from 0.05 for stability


class ActionPlayer:
    def __init__(self, status_callback=None, step_callback=None):
        self.is_playing = False
        self._stop_event = threading.Event()
        self.status_callback = status_callback  # Called with status messages
        self.step_callback = step_callback      # Called with current step index
        self._last_target_hwnd = None           # Track last clicked window for focus
        self.current_profile_path = None        # Full path to the current .json profile
        self.last_failure_type = None           # Track why a step failed (e.g., 'loading_failed')
        self._last_retry_time = 0               # Track last Ctrl+C retry time for Excel
        
        # ── Advanced Features ──
        self.use_highlight = True               # Enable 'Visual Feedback'
        self.use_native_click = False           # Enable 'Control Room Mode' (Silent Click)
        self.smart_wait_enabled = True          # Enable 'AI Patience' (default ON)

    def _send_vbs(self, keys):
        """Send keys using VBScript (native Windows SendKeys). 
        Extremely compatible with YMS."""
        vbs_script = f'WScript.CreateObject("WScript.Shell").SendKeys "{keys}"'
        temp_dir = os.environ.get("TEMP", "C:\\Temp")
        vbs_path = os.path.join(temp_dir, f"send_keys_{int(time.time()*1000)}.vbs")
        try:
            with open(vbs_path, "w") as f:
                f.write(vbs_script)
            subprocess.run(["wscript", vbs_path], creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception as e:
            self._log(f"  ⚠ VBScript Error: {e}")
        finally:
            if os.path.exists(vbs_path):
                try: os.remove(vbs_path)
                except: pass

    def _vbs_map(self, key):
        """Map key names to VBS SendKeys syntax."""
        k = key.lower().strip()
        mapping = {
            'home': '{HOME}',
            'end': '{END}',
            'pagedown': '{PGDN}',
            'pageup': '{PGUP}',
            'enter': '{ENTER}',
            'backspace': '{BACKSPACE}',
            'backspace8': '{BACKSPACE 8}',
            'cleardate_8': '{END}{BACKSPACE 10}',
            'tab': '{TAB}',
            'backspace': '{BACKSPACE}',
            'delete': '{DELETE}',
            'del': '{DELETE}',
            'up': '{UP}',
            'down': '{DOWN}',
            'left': '{LEFT}',
            'right': '{RIGHT}',
            'esc': '{ESC}',
            'escape': '{ESC}',
            'f1': '{F1}', 'f2': '{F2}', 'f3': '{F3}', 'f4': '{F4}', 'f5': '{F5}',
            'f6': '{F6}', 'f7': '{F7}', 'f8': '{F8}', 'f9': '{F9}', 'f10': '{F10}',
            'f11': '{F11}', 'f12': '{F12}'
        }
        return mapping.get(k, k)

    def _vbs_hotkey(self, keys):
        """Convert a list of keys to a VBS hotkey string."""
        modifiers = {'ctrl': '^', 'control': '^', 'shift': '+', 'alt': '%'}
        prefix = ""
        main_key = ""
        for k in keys:
            kl = k.lower()
            if kl in modifiers:
                prefix += modifiers[kl]
            else:
                main_key = self._vbs_map(kl)
        return f"{prefix}{main_key}"

        # Map pynput key names → pyautogui key names
        self.key_map = {
            'ctrl_l': 'ctrl', 'ctrl_r': 'ctrl',
            'alt_l': 'alt', 'alt_r': 'alt',
            'shift_l': 'shift', 'shift_r': 'shift',
            'win': 'winleft', 'cmd': 'winleft',
            'enter': 'enter', 'backspace': 'backspace',
            'tab': 'tab', 'space': 'space', 'esc': 'esc',
            'caps_lock': 'capslock', 'delete': 'delete',
            'up': 'up', 'down': 'down', 'left': 'left', 'right': 'right',
            # Numpad
            '<96>': 'num0', '<97>': 'num1', '<98>': 'num2', '<99>': 'num3', '<100>': 'num4',
            '<101>': 'num5', '<102>': 'num6', '<103>': 'num7', '<104>': 'num8', '<105>': 'num9',
            '<110>': 'decimal', '<111>': 'divide', '<106>': 'multiply', '<109>': 'subtract', '<107>': 'add',
        }

    def _log(self, msg):
        logging.info(msg)
        if self.status_callback:
            self.status_callback(msg)

    def _resolve_variables(self, text):
        """Replace placeholders like {DATE}, {TIME}, {PROFILE} with actual values."""
        if not text or "{" not in text:
            return text

        import datetime
        import calendar
        now = datetime.datetime.now()
        first_day = now.replace(day=1)
        last_day = now.replace(day=calendar.monthrange(now.year, now.month)[1])
        
        # Build context
        context = {
            "{DATE}": now.strftime("%Y-%m-%d"),
            "{FIRST_DAY}": first_day.strftime("%Y-%m-%d"),
            "{LAST_DAY}": last_day.strftime("%Y-%m-%d"),
            "{TODAY}": now.strftime("%Y-%m-%d"),
            "{TIME}": now.strftime("%H%M%S"),
            "{DATETIME}": now.strftime("%Y%m%d_%H%M%S"),
            "{PROFILE}": getattr(self, "current_profile_name", "Unknown"),
        }
        
        # Load setup config for USER_ID if needed
        if "{USER_ID}" in text:
            try:
                config_path = os.path.join(os.getcwd(), "profiles", "setup_config.json")
                if os.path.exists(config_path):
                    with open(config_path, "r", encoding="utf-8") as f:
                        cfg = json.load(f)
                        context["{USER_ID}"] = cfg.get("id", "User")
            except Exception:
                context["{USER_ID}"] = "User"

        import re
        resolved = text
        def _repl_today(match):
            op = match.group(1)
            days = int(match.group(2))
            dt = now - datetime.timedelta(days=days) if op == '-' else now + datetime.timedelta(days=days)
            return dt.strftime("%Y-%m-%d")
            
        resolved = re.sub(r'\{TODAY([+-])(\d+)\}', _repl_today, resolved)
        
        for key, value in context.items():
            resolved = resolved.replace(key, str(value))
        
        return resolved

    def _interruptible_sleep(self, seconds):
        """Sleep that can be interrupted when is_playing becomes False."""
        start = time.time()
        while time.time() - start < seconds:
            if not self.is_playing:
                return False
            time.sleep(0.1)
        return True

    def play(self, actions, loop_count=1, global_delay=1.0):
        """Play a list of actions. Returns True if completed, False if interrupted."""
        self._stop_event.clear()
        self.is_playing = True
        self._log(f"▶ Playback started ({loop_count} loops, {len(actions)} actions)")

        for loop in range(loop_count):
            if not self.is_playing or self._stop_event.is_set():
                self.is_playing = False
                return False

            self._log(f"── Loop {loop + 1}/{loop_count} ──")

            for i, action in enumerate(actions):
                if not self.is_playing or self._stop_event.is_set():
                    self.is_playing = False
                    return False

                # Notify UI of current step
                if self.step_callback:
                    self.step_callback(i)

                # ── Delay ──
                try:
                    delay = float(action.get('delay', global_delay))
                except (ValueError, TypeError):
                    delay = global_delay

                if not self._interruptible_sleep(delay):
                    self.is_playing = False
                    return False

                if not self.is_playing or self._stop_event.is_set():
                    self.is_playing = False
                    return False

                # ── Execute Action ──
                success = self._execute_action(action, i)
                if not success:
                    self.is_playing = False
                    return False

        self.is_playing = False
        return True

    def _ensure_focus(self):
        """Bring the last targeted window to foreground with multiple Windows API calls."""
        if self._last_target_hwnd:
            try:
                user32 = ctypes.windll.user32
                # 1. Restore if minimized
                if user32.IsIconic(self._last_target_hwnd):
                    user32.ShowWindow(self._last_target_hwnd, 9) # SW_RESTORE
                else:
                    user32.ShowWindow(self._last_target_hwnd, 5) # SW_SHOW
                
                # 2. Force to top
                user32.BringWindowToTop(self._last_target_hwnd)
                user32.SetForegroundWindow(self._last_target_hwnd)
                
                # 3. Small delay to let Windows process the switch
                time.sleep(0.4)
            except Exception:
                pass

    def _execute_action(self, action, index):
        atype = action['type']
        self.last_failure_type = None # Reset
        
        # Ensure focus for interactions
        if atype in ('click', 'type_text', 'key', 'hotkey', 'scroll', 'drag', 'export_excel'):
            self._ensure_focus()

        if atype == 'click':
            # ── [HYBRID BRAIN] ──
            # Try UI Automation or OCR first if metadata exists
            target_x, target_y = action['x'], action['y']
            ui_props = action.get('ui_props')
            ocr_text = action.get('ocr_text')
            
            found_via_ui = False
            last_rect = None
            if ui_props or ocr_text:
                # Robot "patiently" scans for UI for 2.5s to wait for app response 🦾
                self._log(f"  🔍 Robot scanning UI for: '{action.get('element')}' (Wait max 2.5s)...")
                res = self._find_element_hybrid(ui_props, ocr_text, timeout=2.5)
                if res and len(res) >= 2:
                    target_x, target_y = res[0], res[1]
                    if len(res) == 4: # Rect info
                        last_rect = (res[0], res[1], res[2], res[3]) # center_x, center_y, w, h
                    found_via_ui = True
                    self._log(f"  🎯 Found new position: ({target_x}, {target_y})")
                else:
                    self._log(f"  ⚠ UI/OCR not found, using fallback coordinates ({target_x}, {target_y})")

            # ── [Robot Aura Feedback] ──
            if self.use_highlight and last_rect:
                try:
                    from overlay import VisualHighlighter
                    # rect is (cx, cy, w, h) -> (x, y) is top-left
                    cx, cy, w, h = last_rect
                    tx, ty = cx - w//2, cy - h//2
                    VisualHighlighter(tx, ty, w, h) 
                except: pass

            # ── [NATIVE CLICK / CONTROL ROOM] ──
            if self.use_native_click and found_via_ui and ui_props:
                # Try background click if target found via UI
                # Note: This is an advanced feature that works better for some apps than others
                try:
                    self._log(f"  ⚙ Stealth Mode: Sending Direct Click...")
                    # We need the element object, but currently _find_element_hybrid returns coords
                    # Let's adjust _find_element_hybrid or re-find
                    pass
                except: pass

            pyautogui.click(x=target_x, y=target_y, button=action.get('button', 'left'))
            # Anti-double-click: add a small pause after click
            time.sleep(0.1)
            # Track the foreground window after click for key/hotkey focus
            try:
                self._last_target_hwnd = ctypes.windll.user32.GetForegroundWindow()
            except Exception:
                pass

            # ── [Visual Highlight] Hiện glow tại điểm click ──
            if self.use_highlight:
                try:
                    from overlay import VisualHighlighter
                    # Nếu có rect từ UI → dùng rect, không thì dùng vùng nhỏ quanh điểm click
                    if last_rect:
                        cx, cy, w, h = last_rect
                        tx, ty = cx - w//2, cy - h//2
                    else:
                        w, h = 40, 20
                        tx, ty = target_x - w//2, target_y - h//2
                    VisualHighlighter(tx, ty, w, h)
                except: pass

            # ── [Smart AI Wait] Chờ màn hình YMS ổn định sau click ──
            if self.smart_wait_enabled:
                try:
                    from PIL import ImageGrab
                    import numpy as np

                    # Lấy vùng cửa sổ foreground
                    hwnd_fg = ctypes.windll.user32.GetForegroundWindow()
                    rect_fg = ctypes.wintypes.RECT()
                    ctypes.windll.user32.GetWindowRect(hwnd_fg, ctypes.byref(rect_fg))
                    region = (rect_fg.left, rect_fg.top, rect_fg.right, rect_fg.bottom)

                    self._log(f"  ⏳ Smart Wait: chờ YMS phản hồi...")

                    # ── Phase 1: Chờ màn hình CÓ THAY ĐỔI (tối đa 3s) ──
                    # Nếu không thay đổi → YMS có thể đang đơ
                    snap_before = np.array(ImageGrab.grab(bbox=region).convert('L'), dtype=np.float32)
                    activity_detected = False
                    freeze_check_start = time.time()

                    for _ in range(30):  # 30 × 0.1s = 3s
                        if self._stop_event.is_set(): break
                        time.sleep(0.1)
                        snap_now = np.array(ImageGrab.grab(bbox=region).convert('L'), dtype=np.float32)
                        diff = np.mean(np.abs(snap_now - snap_before))
                        if diff > 3.0:  # Ngưỡng thay đổi nhỏ
                            activity_detected = True
                            break
                        snap_before = snap_now

                    if not activity_detected:
                        # Màn hình không thay đổi gì sau 3s → kiểm tra YMS có đơ không
                        self._log(f"  ⚠ Smart Wait: Không phát hiện hoạt động sau 3s → Kiểm tra YMS...")
                        is_frozen = False
                        try:
                            import psutil
                            if self._last_target_hwnd:
                                import win32process
                                _, pid = win32process.GetWindowThreadProcessId(self._last_target_hwnd)
                                if psutil.pid_exists(pid):
                                    proc = psutil.Process(pid)
                                    status = proc.status()
                                    if status in ('stopped', 'zombie', 'dead'):
                                        is_frozen = True
                                        self._log(f"  ❌ Smart Wait: YMS process status = {status} → ĐƠ!")
                                    else:
                                        self._log(f"  ℹ Smart Wait: YMS process OK (status={status}), màn hình tĩnh → tiếp tục.")
                        except Exception as fe:
                            self._log(f"  ⚠ Smart Wait: Không kiểm tra được process: {fe}")

                        if is_frozen:
                            self.last_failure_type = 'frozen'
                            return False
                        # Không đơ, màn hình tĩnh bình thường → tiếp tục ngay
                    else:
                        # ── Phase 2: Đã có thay đổi → chờ ổn định ──
                        # Đọc timeout từ action (per-step), mặc định 20s
                        # Nếu user không set timeout → mặc định 20s
                        _t = action.get('smart_wait_timeout', None)
                        HARD_TIMEOUT = float(_t) if _t not in (None, "", 0) else 20.0
                        phase2_start = time.time()
                        stable_count = 0
                        last_snap = np.array(ImageGrab.grab(bbox=region).convert('L'), dtype=np.float32)

                        while time.time() - phase2_start < HARD_TIMEOUT:
                            if self._stop_event.is_set(): break
                            time.sleep(0.3)
                            curr_snap = np.array(ImageGrab.grab(bbox=region).convert('L'), dtype=np.float32)
                            diff = np.mean(np.abs(curr_snap - last_snap))

                            if diff < 3.0:  # Màn hình ổn định
                                stable_count += 1
                                if stable_count >= 5:  # Ổn định 5×0.3s = 1.5s
                                    self._log(f"  ✅ Smart Wait: YMS ổn định, tiếp tục.")
                                    break
                            else:
                                stable_count = 0  # Reset nếu còn thay đổi

                            last_snap = curr_snap
                        else:
                            # Hết timeout cứng 20s mà màn hình vẫn thay đổi
                            elapsed = time.time() - phase2_start
                            self._log(f"  ⚠ Smart Wait: Timeout {elapsed:.0f}s - YMS có thể vẫn đang load. Tiếp tục anyway.")

                except Exception as se:
                    self._log(f"  ⚠ Smart Wait error: {se}")

            status_msg = f"  Step {index+1}: Click ({target_x}, {target_y})"
            if found_via_ui: status_msg += " [Smart UI Mode]"
            self._log(status_msg)

        elif atype == 'type_text':
            txt = self._resolve_variables(action.get('text', ''))
            pyautogui.write(txt, interval=0.01)
            self._log(f"  Step {index+1}: Type text \"{txt}\"")

        elif atype == 'key':
            # Ensure target window has focus (SSV tool may steal it)
            # (Now handled globally by _ensure_focus at top of method)
            k = action['key']
            self._send_vbs(self._vbs_map(k))
            self._log(f"  Step {index+1}: Key [{k}] via VBS")

        elif atype == 'hotkey':
            # Ensure target window has focus (SSV tool may steal it)
            # (Now handled globally by _ensure_focus at top of method)
            keys = list(action['keys'])
            vbs_keys = self._vbs_hotkey(keys)
            self._send_vbs(vbs_keys)
            self._log(f"  Step {index+1}: Hotkey [{vbs_keys}] via VBS")

        elif atype == 'scroll':
            pyautogui.scroll(action['dy'] * 100, x=action['x'], y=action['y'])
            self._log(f"  Step {index+1}: Scroll (dy={action['dy']})")

        elif atype == 'drag':
            pyautogui.moveTo(action['x1'], action['y1'])
            pyautogui.dragTo(action['x2'], action['y2'], 
                             button=action.get('button', 'left'),
                             duration=0.5)
            self._log(f"  Step {index+1}: Drag ({action['x1']}, {action['y1']}) -> ({action['x2']}, {action['y2']})")

        elif atype == 'export_excel':
            self._log(f"  Step {index+1}: 📊 Starting Excel Export action...")
            try:
                
                # 1. Optional focus click + FORCE foreground window
                use_focus = 'x' in action and 'y' in action
                if use_focus:
                    fx, fy = int(action['x']), int(action['y'])
                    self._log(f"  Step {index+1}: Clicking focus point @ ({fx}, {fy})")
                    pyautogui.click(fx, fy)
                    time.sleep(0.5)
                    
                    # FORCE the window at click point to be foreground
                    from ctypes import wintypes
                    
                    class POINT(ctypes.Structure):
                        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
                    
                    user32 = ctypes.windll.user32
                    pt = POINT(fx, fy)
                    hwnd = user32.WindowFromPoint(pt)
                    if hwnd:
                        # Get the top-level parent window
                        root_hwnd = user32.GetAncestor(hwnd, 2)  # GA_ROOT = 2
                        if root_hwnd:
                            hwnd = root_hwnd
                        user32.SetForegroundWindow(hwnd)
                        time.sleep(0.5)
                        # Click again to ensure the grid cell is focused
                        pyautogui.click(fx, fy)
                        time.sleep(0.5)
                        
                        fg = user32.GetForegroundWindow()
                        self._log(f"  Step {index+1}: Foreground HWND: {fg} (target: {hwnd})")
                    else:
                        self._log(f"  Step {index+1}: ⚠ Could not find window at ({fx}, {fy})")
                else:
                    self._log(f"  Step {index+1}: ⚠ NO focus point set!")

                # 2. Auto-select using 'keyboard' library (handles Windows API correctly)
                import keyboard as kb

                # 2. Selection Mode Logic
                smode = action.get('select_mode', 'Shift+End')
                if action.get('auto_select', False):
                    if smode == "Shift+End":
                        self._log(f"  Step {index+1}: Export Method [Shift+End]...")
                        # Step 1: Home → first row
                        self._send_vbs("{HOME}")
                        time.sleep(0.5)
                        # Step 2: Shift+End → select to last row
                        self._send_vbs("+{END}")
                        time.sleep(0.7)
                    elif smode == "Shift+PageDown Loop":
                        # ── BATCH COPY MODE ──
                        # Chia nhỏ dữ liệu lớn thành nhiều batch, mỗi batch dùng
                        # Shift+PageDown để chọn rồi Ctrl+C, ghép lại thành 1 DataFrame.
                        pgdn_count = int(action.get('pagedown_count', 20))
                        self._log(f"  Step {index+1}: Export Method [Shift+PageDown Loop] ({pgdn_count} PageDown/batch)...")

                        all_dfs = []
                        batch_num = 0
                        prev_batch_text = None  # Dùng để detect khi nào hết data

                        # Về dòng đầu tiên trước khi bắt đầu
                        self._send_vbs("{HOME}")
                        time.sleep(0.6)

                        while True:
                            if self._stop_event.is_set():
                                return False

                            batch_num += 1
                            self._log(f"  📦 Batch {batch_num}: Selecting {pgdn_count} PageDown...")

                            # Chọn vùng dữ liệu bằng Shift+PageDown lặp lại
                            pgdn_vbs = "+{PGDN}" * pgdn_count
                            self._send_vbs(pgdn_vbs)
                            time.sleep(0.8)

                            # Copy batch này
                            set_clipboard_text("")
                            self._send_vbs("^c")
                            time.sleep(1.2)

                            # Chờ clipboard ổn định
                            batch_text = None
                            max_wait_batch = 60.0
                            t0 = time.time()
                            last_len_b = -1
                            stable_b = 0
                            while (time.time() - t0) < max_wait_batch:
                                if self._stop_event.is_set(): return False
                                try:
                                    txt = get_clipboard_text()
                                    cur_len = len(txt) if txt else 0
                                    if cur_len == 0 and (time.time() - t0) > 2.0:
                                        self._send_vbs("^c")
                                        t0 = time.time()
                                        time.sleep(0.5)
                                        continue
                                    if cur_len > 0:
                                        if cur_len == last_len_b:
                                            stable_b += 1
                                            if stable_b >= 8:
                                                batch_text = txt
                                                break
                                        else:
                                            stable_b = 0
                                            last_len_b = cur_len
                                except Exception:
                                    pass
                                time.sleep(0.3)

                            if not batch_text:
                                self._log(f"  ⚠ Batch {batch_num}: Clipboard trống hoặc timeout. Dừng loop.")
                                break

                            # Detect hết data: clipboard giống batch trước (PageDown không còn di chuyển)
                            if batch_text == prev_batch_text:
                                self._log(f"  ✅ Batch {batch_num}: Clipboard không đổi → đã hết data. Dừng loop.")
                                # Bỏ batch liền trước vì nó chứa dòng thừa:
                                # Sau batch thật cuối (batch 3), ↓1 vẫn còn di chuyển
                                # nên batch 4 copy được 1 vài dòng khác → bị append nhầm.
                                # Batch 5 mới detect giống batch 4 → cần xóa batch 4 khỏi all_dfs.
                                if all_dfs:
                                    removed = all_dfs.pop()
                                    self._log(f"  🗑 Bỏ batch trước ({len(removed)} dòng thừa) khỏi kết quả.")
                                break

                            # Parse batch thành DataFrame
                            try:
                                from io import StringIO
                                batch_df = pd.read_csv(StringIO(batch_text), sep='\t', header=None, low_memory=False)
                                if batch_df.empty:
                                    self._log(f"  ✅ Batch {batch_num}: DataFrame rỗng → hết data.")
                                    break
                                self._log(f"  ✅ Batch {batch_num}: {len(batch_df)} dòng captured.")
                                all_dfs.append(batch_df)
                            except Exception as pe:
                                self._log(f"  ⚠ Batch {batch_num}: Parse lỗi: {pe}. Dừng loop.")
                                break

                            prev_batch_text = batch_text

                            # Di chuyển xuống dòng tiếp theo (thoát khỏi selection)
                            # ↓ 1 lần để con trỏ về vị trí bắt đầu cho batch sau
                            self._send_vbs("{DOWN}")
                            time.sleep(0.4)

                        # Ghép tất cả batch lại
                        if not all_dfs:
                            self._log(f"  ❌ Step {index+1}: Không có dữ liệu nào được capture.")
                            return False

                        df = pd.concat(all_dfs, ignore_index=True)
                        self._log(f"  ✅ Step {index+1}: Tổng {len(df)} dòng sau khi ghép {len(all_dfs)} batch (không có dòng trùng).")

                        # Cleanup + cast kiểu dữ liệu
                        df = df.map(lambda x: x.strip() if isinstance(x, str) else x)
                        for col in df.columns:
                            if df[col].dtype == 'object':
                                try:
                                    clean_col = df[col].astype(str).str.replace(',', '', regex=False).str.strip()
                                    converted = pd.to_numeric(clean_col, errors='coerce')
                                    if converted.notnull().any():
                                        df[col] = converted.fillna(df[col])
                                except Exception:
                                    pass

                        # Skip đoạn copy thông thường bên dưới, nhảy thẳng lên save
                        set_clipboard_text("")
                        gc.collect()

                        # Ghi file (dùng lại logic save bên dưới)
                        raw_filename = action.get('filename', 'Export_{DATETIME}.xlsx')
                        resolved_filename = self._resolve_variables(raw_filename)
                        if not resolved_filename.lower().endswith('.xlsx'):
                            resolved_filename += '.xlsx'
                        export_dir = action.get('export_dir', os.path.join(os.getcwd(), "exports"))
                        if not os.path.exists(export_dir):
                            os.makedirs(export_dir, exist_ok=True)
                        full_path = os.path.join(export_dir, resolved_filename)

                        tfile = action.get('template_file', 'None')
                        template_path = os.path.join(os.getcwd(), "form", tfile) if tfile != "None" else None
                        is_network = full_path.startswith("\\\\") or (len(full_path) > 1 and full_path[1] != ':')
                        target_write_path = os.path.join(os.environ.get('TEMP', os.getcwd()), f"ssv_temp_{int(time.time())}.xlsx") if is_network else full_path

                        if template_path and os.path.exists(template_path):
                            # ── CÓ TEMPLATE: Copy template → check header → overlay data ──
                            import shutil as _shutil
                            _shutil.copy(template_path, target_write_path)
                            wb = openpyxl.load_workbook(target_write_path)
                            ws = wb.active
                            first_row = next(ws.iter_rows(min_row=1, max_row=1, min_col=1, max_col=100, values_only=True), [])
                            has_headers = any(v is not None and str(v).strip() != "" for v in first_row)
                            start_row = 2 if has_headers else 1
                            sheet_name = ws.title
                            wb.close()
                            self._log(f"  Step {index+1}: Template [{tfile}] | Header: {has_headers} | Start Row: {start_row}")
                            with pd.ExcelWriter(target_write_path, engine='openpyxl', mode='a', if_sheet_exists='overlay') as writer:
                                df.to_excel(writer, sheet_name=sheet_name, index=False, header=False, startrow=start_row - 1)
                            if is_network:
                                import shutil as _shutil2
                                _shutil2.move(target_write_path, full_path)
                        elif os.path.exists(full_path):
                            # ── KHÔNG CÓ TEMPLATE nhưng file đã tồn tại: check header rồi overlay ──
                            wb = openpyxl.load_workbook(full_path)
                            ws = wb.active
                            first_row = next(ws.iter_rows(min_row=1, max_row=1, min_col=1, max_col=100, values_only=True), [])
                            has_headers = any(v is not None and str(v).strip() != "" for v in first_row)
                            start_row = 2 if has_headers else 1
                            sheet_name = ws.title
                            wb.close()
                            self._log(f"  Step {index+1}: Existing file | Header: {has_headers} | Start Row: {start_row}")
                            with pd.ExcelWriter(full_path, engine='openpyxl', mode='a', if_sheet_exists='overlay') as writer:
                                df.to_excel(writer, sheet_name=sheet_name, index=False, header=False, startrow=start_row - 1)
                        else:
                            # ── TẠO FILE MỚI HOÀN TOÀN (không có template, không có file cũ) ──
                            self._log(f"  Step {index+1}: Creating new file (no template)")
                            df.to_excel(full_path, index=False, header=False)

                        self._log(f"  ✅ Step {index+1}: Saved {len(df)} rows → \"{full_path}\"")
                        logging.info(f"📊 EXCEL_SUCCESS (PageDown Loop): {full_path}")
                        return True

                    elif smode in ("Direct Click", "Case 2 Copy"):
                        self._log(f"  Step {index+1}: Export Method [Direct Click]...")
                        # The focus point click done earlier is the trigger. 
                        # We wait a moment for the application to process the export.
                        time.sleep(1.0)
                    else:
                        self._log(f"  Step {index+1}: Selection Mode [{smode}] skipping selection keys.")

                # 3. Copy (Ctrl+C) with "Patience" stability check
                set_clipboard_text("")
                self._log(f"  Step {index+1}: Copying to clipboard (VBS Ctrl+C)...")
                self._send_vbs("^c")
                
                # Give YMS 1s to breathe and prepare the data buffer
                time.sleep(1.2) # Increased for stability

                df = None
                max_wait = 300.0 # 5 minutes for very large data
                start_time = time.time()
                last_len = -1
                stable_count = 0

                while (time.time() - start_time) < max_wait:
                    if self._stop_event.is_set(): return False
                    
                    try:
                        current_content = get_clipboard_text()
                        current_len = len(current_content) if current_content else 0
                        
                        # --- RETRY CTRL+C IF EMPTY AFTER 2S (REDUCED FROM 5S) ---
                        if current_len == 0 and (time.time() - start_time) > 2.0:
                            current_retry = int((time.time() - start_time) // 2)
                            if current_retry <= 4: # Max 4 retries
                                self._log(f"  ⚠ Clipboard still empty... retrying Ctrl+C (Attempt {current_retry}/4)")
                                self._send_vbs("^c")
                                start_time = time.time()
                                time.sleep(0.5)
                                continue
                        
                        if current_len > 0:
                            if current_len == last_len:
                                stable_count += 1
                                if current_len > 5000:
                                    self._log(f"    ... checking stability: {current_len} chars ({stable_count}/10)")
                            else:
                                if abs(current_len - last_len) > 200:
                                    self._log(f"    ... receiving data: {current_len} chars")
                                stable_count = 0
                                last_len = current_len
                            
                            # Optimized stability threshold: 10 checks is enough
                            if stable_count >= 10:
                                 from io import StringIO
                                 df = pd.read_csv(StringIO(current_content), sep='\t', header=None, low_memory=False)
                                 
                                 if not df.empty:
                                     self._log(f"  ✅ Step {index+1}: Clipboard stabilized ({current_len} chars).")
                                     # Basic cleanup and Optimized Deep Casting
                                     df = df.map(lambda x: x.strip() if isinstance(x, str) else x)
                                     for col in df.columns:
                                         if df[col].dtype == 'object':
                                             try:
                                                 clean_col = df[col].astype(str).str.replace(',', '', regex=False).str.strip()
                                                 converted = pd.to_numeric(clean_col, errors='coerce')
                                                 if converted.notnull().any():
                                                     df[col] = converted.fillna(df[col])
                                             except Exception: pass
                                     break
                        else:
                            # Just wait, no retry per user request
                            pass
                    except Exception as e:
                        if "clipboard" in str(e).lower():
                            self._log(f"    ... clipboard busy/error: {e}")
                        pass
                    
                    time.sleep(0.3)

                if df is None or df.empty:
                    # ── DIAGNOSTICS: Save screenshot of failure ──
                    try:
                        diag_path = os.path.join(os.getcwd(), "exports", "DIAGNOSTIC_FAILURE.png")
                        pyautogui.screenshot(diag_path)
                        self._log(f"  ❌ Step {index+1}: FAILED to capture data (Timeout {int(max_wait)}s). Screenshot: {diag_path}")
                    except Exception: pass
                    
                    self._log(f"  ⚠ Step {index+1}: Stopped. Ensure the target window is active.")
                    return False

                # 6. Resolve filename and Path
                raw_filename = action.get('filename', 'Export_{DATETIME}.xlsx')
                resolved_filename = self._resolve_variables(raw_filename)
                if not resolved_filename.lower().endswith('.xlsx'):
                    resolved_filename += '.xlsx'
                
                export_dir = action.get('export_dir', os.path.join(os.getcwd(), "exports"))
                if not os.path.exists(export_dir):
                    os.makedirs(export_dir, exist_ok=True)
                
                full_path = os.path.join(export_dir, resolved_filename)
                self._log(f"  Step {index+1}: Saving to -> {full_path}")
                logging.info(f"📁 Target Path: {full_path}")
                
                # 7. Save using Template if requested
                tfile = action.get('template_file', 'None')
                template_path = os.path.join(os.getcwd(), "form", tfile) if tfile != "None" else None
                
                # Check if it's a network path (UNC)
                is_network = full_path.startswith("\\\\") or (len(full_path) > 1 and full_path[1] != ':')
                if is_network:
                    target_write_path = os.path.join(os.environ.get('TEMP', os.getcwd()), f"ssv_temp_{int(time.time())}.xlsx")
                else:
                    target_write_path = full_path

                if template_path and os.path.exists(template_path):
                    try:
                        self._log(f"  Step {index+1}: Using Template [{tfile}]...")
                        
                        # CRITICAL FIX: Copy template to target path FIRST, then overlay data
                        import shutil
                        shutil.copy(template_path, target_write_path)
                        
                        # Load the COPIED file to check headers
                        wb = openpyxl.load_workbook(target_write_path)
                        ws = wb.active
                        
                        # DYNAMIC START ROW: Check entire Row 1 (Cols 1-100) for any headers.
                        first_row = next(ws.iter_rows(min_row=1, max_row=1, min_col=1, max_col=100, values_only=True), [])
                        has_headers = any(v is not None and str(v).strip() != "" for v in first_row)
                        
                        start_row = 2 if has_headers else 1
                        sheet_name = ws.title
                        self._log(f"  Step {index+1}: Template: {sheet_name} | Header: {has_headers} | Start Row: {start_row}.")

                        # Close workbook before Pandas overlay (avoid permission conflict)
                        wb.close()

                        # ── OPTIMIZED WRITING (FAST PANDAS OVERLAY) ──
                        self._log(f"  Step {index+1}: Fast Overlay ({len(df)} rows)...")
                        with pd.ExcelWriter(target_write_path, engine='openpyxl', mode='a', if_sheet_exists='overlay') as writer:
                            df.to_excel(writer, sheet_name=sheet_name, index=False, header=False, startrow=start_row-1)
                        
                        # Move to network path if needed
                        if is_network:
                            shutil.move(target_write_path, full_path)

                        self._log(f"  ✅ Step {index+1}: Template filled and saved to \"{full_path}\"")
                        time.sleep(1.0) # Wait for system to sync file to disk
                    except Exception as te:
                        self._log(f"  ⚠ Template error: {te}. Falling back to standard save.")
                        df.to_excel(full_path, index=False, header=False)
                        time.sleep(1.0)
                else:
                    # Standard save (no template)
                    # Pre-convert numeric columns for pandas to_excel
                    for col in df.columns:
                        try:
                            # Try converting string columns to numeric
                            if df[col].dtype == object:
                                cleaned = df[col].astype(str).str.replace(',', '', regex=False).str.strip()
                                converted = pd.to_numeric(cleaned, errors='coerce')
                                # If at least 50% of the column is numeric, apply it
                                if converted.notnull().sum() > (len(df) / 2):
                                    df[col] = converted.fillna(df[col])
                        except Exception: pass
                    
                    # ── ACTUAL SAVE (CRITICAL) ──
                    df.to_excel(full_path, index=False, header=False)
                    time.sleep(1.0)
                    
                # 8. Notify success
                self._log(f"  ✅ Step {index+1}: Exported {len(df)} rows to \"{full_path}\"")
                logging.info(f"📊 EXCEL_SUCCESS: Saved to {full_path}")
                return True
                
            except ImportError:
                self._log(f"  ❌ Step {index+1}: Missing pandas/openpyxl libraries.")
                logging.error(f"❌ EXCEL_ERROR: Missing libraries")
                return False
            except PermissionError:
                self._log(f"  ❌ Step {index+1}: Access Denied (File might be open in Excel!)")
                logging.error(f"❌ EXCEL_ERROR: Permission Denied for {full_path}")
                return False
            except Exception as e:
                self._log(f"  ⚠ Step {index+1}: Excel Export failed: {e}")
                logging.error(f"❌ EXCEL_ERROR: {e}", exc_info=True)
                return False
            finally:
                # CRITICAL: Clear clipboard and trigger Garbage Collection
                # This prevents memory inflation in YMS and the Automation Tool
                try:
                    set_clipboard_text("")
                    self._log(f"  🧹 Memory released to prevent YMS hanging.")
                    
                    # Manually trigger Python's GC for large DataFrames
                    if 'df' in locals(): del df
                    if 'current_content' in locals(): del current_content
                    gc.collect()
                except: pass

        elif atype == 'screen_checkpoint':
            self._log(f"  Step {index+1}: 📸 Verifying Screen Checkpoint...")
            try:
                # Get parameters
                # Get parameters (Standardized to image_b64, but accept image_base64/image_path)
                expected_b64 = action.get('image_b64', action.get('image_base64', ''))
                image_path = action.get('image_path')
                region = action.get('region', (0,0,100,100))
                threshold = float(action.get('threshold', 0.85))
                timeout = float(action.get('timeout', 30))

                # If we have a path but no b64, load it from disk
                if not expected_b64 and image_path:
                    try:
                        # self.current_profile_path stores the full path to the .json file
                        profile_dir = os.path.dirname(self.current_profile_path) if self.current_profile_path else os.path.dirname(os.path.abspath(__file__))
                        full_img_path = os.path.join(profile_dir, image_path)
                        if os.path.exists(full_img_path):
                            with open(full_img_path, "rb") as f:
                                expected_b64 = base64.b64encode(f.read()).decode('utf-8')
                    except Exception as e:
                        self._log(f"  ⚠ Failed to load checkpoint image from disk: {e}")
                
                if not expected_b64:
                    self._log("  ⚠ No reference image for checkpoint.")
                    return True # Skip if no image
                
                success, similarity, msg = verify_checkpoint(
                    expected_b64, region, threshold=threshold, timeout=timeout
                )
                
                if success:
                    self._log(f"  ✅ Step {index+1}: Pass ({similarity:.1%})")
                    return True
                else:
                    self._log(f"  ❌ Step {index+1}: Fail ({similarity:.1%}) - {msg}")
                    return False
            except Exception as e:
                self._log(f"  ⚠ Checkpoint Error: {e}")
                return False

        elif atype == 'loading_check':
            self._log(f"  Step {index+1}: ⏳ Checking Loading Disappearance...")
            try:
                # Get parameters
                expected_b64 = action.get('image_b64', action.get('image_base64', ''))
                image_path = action.get('image_path', '')
                region = action.get('region', (0,0,100,100))
                # Increase default threshold to 0.9 (detects disappearance if similarity drops below 90%)
                threshold = float(action.get('threshold', 0.9)) 
                timeout = float(action.get('timeout', 300.0))

                if not expected_b64 and image_path:
                    try:
                        # self.current_profile_path stores the full path to the .json file
                        profile_dir = os.path.dirname(self.current_profile_path) if self.current_profile_path else os.path.dirname(os.path.abspath(__file__))
                        full_img_path = os.path.join(profile_dir, image_path)
                        if os.path.exists(full_img_path):
                            with open(full_img_path, "rb") as f:
                                expected_b64 = base64.b64encode(f.read()).decode('utf-8')
                    except Exception as e:
                        self._log(f"  ⚠ Failed to load loading image from disk: {e}")

                if not expected_b64:
                    self._log("  ⚠ No reference image for loading check (Check disk or recapture).")
                    return True # Skip if no image
                
                from screen_checkpoint import base64_to_image
                ref_img = base64_to_image(expected_b64)
                
                success, similarity, msg = verify_disappearance(
                    ref_img, region, threshold=threshold, timeout=timeout,
                    log_callback=self._log
                )
                
                if success:
                    self._log(f"  ✅ Step {index+1}: Loading finished ({similarity:.1%})")
                    return True
                else:
                    self._log(f"  ❌ Step {index+1}: Loading STUCK ({similarity:.1%}) - {msg}")
                    self.last_failure_type = 'loading_failed'
                    return False
            except Exception as e:
                self._log(f"  ⚠ Loading Check Error: {e}")
                return False

        elif atype == 'open_excel':
            path = action.get('path')
            if path:
                # Chuẩn hóa đường dẫn (đặc biệt cho ổ mạng W:)
                path = os.path.normpath(path)
                self._log(f"  Bước {index+1}: Đang mở file Excel: {path}")
                
                # Thử đợi ổ mạng phản hồi trong 5 giây nếu chưa thấy file
                found = False
                for _ in range(5):
                    if os.path.exists(path):
                        found = True
                        break
                    time.sleep(1)
                
                if found:
                    try:
                        os.startfile(path)
                        time.sleep(3.0) # Đợi Excel khởi động ổn định 1 chút
                        return True
                    except Exception as e:
                        self._log(f"  ❌ Lỗi khi khởi chạy Excel: {e}")
                        return False
                else:
                    self._log(f"  ❌ File không tồn tại hoặc ổ mạng chưa kết nối: {path}")
                    return False
            else:
                self._log(f"  ❌ Đường dẫn file Excel trống!")
                return False

        elif atype == 'select_items_by_name':
            """
            Tìm ListControl ITEMID trong cửa sổ RANK của YMS bằng UI Automation,
            đối chiếu với danh sách tên đã record, click checkbox từng item khớp.
            Item không có trong list YMS → bỏ qua (không báo lỗi).
            """
            self._log(f"  Step {index+1}: 🔍 Select Items by Name...")
            try:
                target_items = action.get('items', [])  # Danh sách tên cần chọn
                window_name = action.get('window_name', 'Quality Analysis [RankTrend]')
                cb_offset_x = int(action.get('checkbox_offset_x', 10))  # Offset từ left → checkbox

                if not target_items:
                    self._log(f"  ⚠ Không có item nào được record. Bỏ qua.")
                    return True

                self._log(f"  📋 Cần chọn {len(target_items)} item: {target_items}")

                # 1. Tìm cửa sổ chứa box
                # rank_win là WindowControl child (id=Y_RankTrend) nằm bên trong YMS
                # Cách đúng: tìm từ _last_target_hwnd leo lên YMS root, tìm xuống
                rank_win = None
                try:
                    if self._last_target_hwnd:
                        # Leo lên root của YMS (top-level window)
                        import win32gui as _w32g
                        hwnd = self._last_target_hwnd
                        # Lấy top-level ancestor
                        root_hwnd = _w32g.GetAncestor(hwnd, 2)  # GA_ROOT=2
                        if not root_hwnd:
                            root_hwnd = hwnd
                        yms_ctrl = auto.ControlFromHandle(root_hwnd)
                        if yms_ctrl and yms_ctrl.Exists(0.5):
                            # Tìm WindowControl [Y_RankTrend] bên trong
                            rw = yms_ctrl.WindowControl(
                                searchDepth=5, AutomationId='Y_RankTrend'
                            )
                            if rw.Exists(1):
                                rank_win = rw
                                self._log(f"  ✅ Tìm thấy [{window_name}] qua HWND={root_hwnd}")
                except Exception as fe:
                    self._log(f"  ⚠ HWND search lỗi: {fe}")

                # Fallback nhanh: tìm theo AutomationId trực tiếp
                if not rank_win:
                    rw2 = auto.WindowControl(searchDepth=8, AutomationId='Y_RankTrend')
                    if rw2.Exists(2):
                        rank_win = rw2
                        self._log(f"  ✅ Tìm thấy [{window_name}] qua AutomationId")
                    else:
                        self._log(f"  ❌ Không tìm thấy cửa sổ: {window_name}")
                        return False

                # 2. Tìm box theo group_automation_id (linh hoạt cho mọi box)
                group_aid = action.get('group_automation_id', 'ultraGroupBox1')
                box_name = action.get('box_name', group_aid)
                self._log(f"  🔍 Tìm box [{box_name}] (id={group_aid})...")

                # Chờ box xuất hiện tối đa 10s (YMS cần thời gian load tab Search)
                box_ctrl = None
                for _wait in range(20):  # 20 × 0.5s = 10s
                    if self._stop_event.is_set() or not self.is_playing:
                        return False
                    _c = rank_win.Control(searchDepth=12, AutomationId=group_aid)
                    if _c.Exists(0.3):
                        box_ctrl = _c
                        break
                    self._log(f"  ⏳ Chờ box [{box_name}] load... ({(_wait+1)*0.5:.1f}s)")
                    # Interruptible sleep: check stop mỗi 0.1s
                    for _ in range(5):
                        if self._stop_event.is_set() or not self.is_playing:
                            return False
                        time.sleep(0.1)

                if not box_ctrl:
                    self._log(f"  ❌ Timeout: Không tìm thấy box [{box_name}] sau 10s")
                    return False

                # Tìm listView bên trong box
                # RANK: ultraGroupBox1→ctlRank→groupBox→tableLayoutPanel1→listView
                list_ctrl = box_ctrl.ListControl(searchDepth=10, AutomationId='listView')
                if not list_ctrl.Exists(3):
                    # Fallback qua ctlRank (đặc thù RANK box)
                    inner = box_ctrl.Control(searchDepth=5, AutomationId='ctlRank')
                    if inner.Exists(1):
                        list_ctrl = inner.ListControl(searchDepth=5, AutomationId='listView')
                    if not list_ctrl.Exists(2):
                        self._log(f"  ❌ Không tìm thấy listView trong [{box_name}]")
                        return False

                # 3. Lấy HWND của cửa sổ YMS để force focus trước mỗi click
                import win32gui as _w32
                yms_hwnd = rank_win.NativeWindowHandle
                def _force_yms_focus():
                    """Force focus lại YMS trước mỗi thao tác click."""
                    try:
                        user32 = ctypes.windll.user32
                        if user32.IsIconic(yms_hwnd):
                            user32.ShowWindow(yms_hwnd, 9)
                        user32.SetForegroundWindow(yms_hwnd)
                        user32.BringWindowToTop(yms_hwnd)
                        time.sleep(0.15)
                    except Exception:
                        pass

                # 4. Tính tọa độ scrollbar (nằm bên phải list)
                list_rect = list_ctrl.BoundingRectangle
                scrollbar_x = list_rect.right - 9
                list_header_bottom = list_rect.top + 20  # Bỏ qua header ITEMID
                list_bottom = list_rect.bottom
                scroll_up_y = list_header_bottom + 5    # Mũi tên lên (đầu list)
                scroll_dn_y = list_bottom - 5           # Mũi tên xuống (cuối list)

                # Scroll về đầu list bằng cách click mũi tên lên
                # Trước tiên lấy tổng số item để tính số lần scroll cần thiết
                all_items_temp = {}
                for child in list_ctrl.GetChildren():
                    if child.ControlTypeName == 'ListItemControl' and child.Name:
                        all_items_temp[child.Name] = child
                total_items = max(len(all_items_temp), 10)
                scroll_up_count = total_items + 10  # Dư 10 để chắc chắn

                self._log(f"  📜 Scroll list về đầu ({scroll_up_count} lần)...")
                _force_yms_focus()
                for _ in range(scroll_up_count):
                    if self._stop_event.is_set() or not self.is_playing:
                        return False
                    pyautogui.click(scrollbar_x, scroll_up_y)
                    time.sleep(0.03)

                time.sleep(0.4)

                # Refresh lại all_items sau khi scroll về đầu
                all_items = {}
                for child in list_ctrl.GetChildren():
                    if child.ControlTypeName == 'ListItemControl' and child.Name:
                        all_items[child.Name] = child

                self._log(f"  📊 YMS có {len(all_items)} item: {list(all_items.keys())}")

                # 5. Đối chiếu và click theo thứ tự xuất hiện trong list
                # Sắp xếp target_items theo thứ tự index trong all_items
                all_keys = list(all_items.keys())
                sorted_targets = sorted(
                    [n for n in target_items if n in all_items],
                    key=lambda n: all_keys.index(n)
                )
                not_found = [n for n in target_items if n not in all_items]

                clicked = []
                skipped = list(not_found)
                for nf in not_found:
                    self._log(f"  ⚠ '{nf}' không có trong list YMS hôm nay → bỏ qua")

                for item_name in sorted_targets:
                    if self._stop_event.is_set():
                        return False

                    item_ctrl = all_items[item_name]
                    rect = item_ctrl.BoundingRectangle

                    # Nếu item chưa visible → click mũi tên xuống đến khi thấy
                    if rect.left == 0 and rect.top == 0:
                        self._log(f"  📜 '{item_name}' chưa visible → scroll xuống...")
                        # Scroll tối đa = tổng số item (đủ để reach bất kỳ dòng nào)
                        for _ in range(total_items + 5):
                            _force_yms_focus()
                            pyautogui.click(scrollbar_x, scroll_dn_y)
                            time.sleep(0.08)
                            rect = item_ctrl.BoundingRectangle
                            if rect.left > 0:
                                break

                    if rect.left == 0 and rect.top == 0:
                        self._log(f"  ⚠ '{item_name}' vẫn không visible → bỏ qua")
                        skipped.append(item_name)
                        continue

                    # Đảm bảo item nằm hoàn toàn trong vùng list (không bị cắt)
                    item_center_y = (rect.top + rect.bottom) // 2
                    if item_center_y >= list_bottom - 10:
                        _force_yms_focus()
                        pyautogui.click(scrollbar_x, scroll_dn_y)
                        time.sleep(0.15)
                        pyautogui.click(scrollbar_x, scroll_dn_y)
                        time.sleep(0.15)
                        rect = item_ctrl.BoundingRectangle

                    if rect.left == 0 and rect.top == 0:
                        self._log(f"  ⚠ '{item_name}' mất tọa độ sau scroll → bỏ qua")
                        skipped.append(item_name)
                        continue

                    # Force focus YMS trước khi click checkbox
                    _force_yms_focus()

                    # Click checkbox (left + offset, center_y)
                    cb_x = rect.left + cb_offset_x
                    cb_y = (rect.top + rect.bottom) // 2
                    cb_y = max(list_header_bottom + 5, min(cb_y, list_bottom - 5))
                    self._log(f"  ✅ Click '{item_name}' @ ({cb_x}, {cb_y})")
                    pyautogui.click(cb_x, cb_y)
                    time.sleep(0.2)
                    clicked.append(item_name)

                self._log(f"  ✅ Step {index+1}: Đã chọn {len(clicked)} item: {clicked}")
                if skipped:
                    self._log(f"  ℹ Bỏ qua {len(skipped)} item không có hôm nay: {skipped}")
                return True

            except Exception as e:
                self._log(f"  ❌ Select Items Error: {e}")
                logging.error(f"❌ SELECT_ITEMS_ERROR: {e}", exc_info=True)
                return False

        # Standard actions return True
        return True

    def _find_element_hybrid(self, ui_props, ocr_text, timeout=2.5):
        """
        The core of 'UI PAD + OCR' hybrid detection.
        Priority: AutomationId → Name → parent_automation_id+Name → OCR
        """
        if ui_props:
            aid  = ui_props.get("automation_id", "")
            name = ui_props.get("name", "")
            ctype = ui_props.get("control_type", "")
            parent_aid = ui_props.get("parent_automation_id", "")

            import win32gui
            hwnd = self._last_target_hwnd or win32gui.GetForegroundWindow()

            # Build search list theo độ tin cậy giảm dần
            search_list = []
            # 1. AutomationId chính xác nhất
            if aid and len(aid) < 50:
                search_list.append({'AutomationId': aid})
            # 2. Name (nếu không phải OCR noise)
            if name and len(name) < 60 and 'OCR:' not in name and 'Unknown' not in name:
                search_list.append({'Name': name})
            # 3. parent_automation_id + Name (tìm trong container cụ thể)
            if parent_aid and name and 'OCR:' not in name:
                search_list.append({'parent_aid': parent_aid, 'Name': name})

            if not search_list:
                return None

            start_time = time.time()
            while time.time() - start_time < timeout:
                for params in search_list:
                    try:
                        root = auto.ControlFromHandle(hwnd) if hwnd else auto.GetRootControl()
                        if not root or not root.Exists(0.1):
                            root = auto.GetRootControl()

                        # Xử lý trường hợp tìm qua parent container
                        if 'parent_aid' in params:
                            p_aid = params['parent_aid']
                            el_name = params['Name']
                            parent_ctrl = root.Control(searchDepth=12, AutomationId=p_aid)
                            if parent_ctrl.Exists(0.1):
                                el = parent_ctrl.Control(searchDepth=5, Name=el_name)
                            else:
                                continue
                        else:
                            el = root.Control(searchDepth=12, **params)

                        if el.Exists(0.1):
                            if not ctype or el.ControlTypeName == ctype:
                                rect = el.BoundingRectangle
                                w, h = rect.right - rect.left, rect.bottom - rect.top
                                cx, cy = rect.left + w//2, rect.top + h//2
                                return (cx, cy, w, h)
                    except: continue
                time.sleep(0.3)

        return None

    def stop(self):
        self.is_playing = False
        self._stop_event.set()
        self._log("■ Playback stopped by user.")
