"""
Smart Player — Enhanced ActionPlayer with auto-login and intelligent retry.
"""
import time
import os
import logging
import threading
import subprocess
import json
try:
    import pythoncom
except ImportError:
    pythoncom = None
try:
    import psutil
except ImportError:
    psutil = None
try:
    import win32gui
    import win32con
    import win32process
except ImportError:
    win32gui = None
    win32con = None
    win32process = None
import uiautomation as auto
import ctypes
from player import ActionPlayer
from screen_checkpoint import verify_checkpoint

class PlaybackTimeoutError(Exception):
    """Raised when a profile takes too long to complete."""
    pass

class SmartPlayer(ActionPlayer):
    def __init__(self, status_callback=None, step_callback=None):
        super().__init__(status_callback, step_callback)
        self.stop_event = self._stop_event # Alias for consistency
        self.program_process = None # Track the specific process object launched by this tool
        self._last_captured_family = set() # Backup PIDs for launcher-style apps
        self._global_login_config = None # Store login config from play()
        self.setup_apps = []             # Apps config passed from UI
        self._ignored_pids = set()       # PIDs to ignore (existing before profile start)

    def kill_program(self):
        """Forcefully terminate ONLY the specific window/process launched by this tool."""
        if self.program_process:
            try:
                pid = getattr(self.program_process, 'pid', None)
                if pid:
                    self._log(f"🧹 Closing tool-managed program (PID: {pid})...")
                    if psutil:
                        try:
                            parent = psutil.Process(pid)
                            for child in parent.children(recursive=True):
                                try: child.kill()
                                except: pass
                            parent.kill()
                        except:
                            os.system(f"taskkill /F /PID {pid} >nul 2>&1")
                    else:
                        os.system(f"taskkill /F /PID {pid} >nul 2>&1")
            except Exception as e:
                self._log(f"⚠ Kill Error: {e}")
            
            self.program_process = None
            time.sleep(0.5)

    def _get_process_family(self, root_pid, exe_path=None, strict_mode=True):
        """Returns a set of PIDs belonging to the same process tree/family."""
        family = {root_pid}
        if not psutil: return family
        
        try:
            # 1. Traditional Tree Search
            if psutil.pid_exists(root_pid):
                parent = psutil.Process(root_pid)
                for child in parent.children(recursive=True):
                    family.add(child.pid)
            
            # 2. Merge with last captured family (In case launcher exited)
            family.update(self._last_captured_family)
        except Exception: pass
            
        # 0. Cleanup: Remove dead PIDs from our tracking
        alive_family = set()
        if psutil:
            for pid in family:
                if psutil.pid_exists(pid) and pid not in self._ignored_pids:
                    alive_family.add(pid)
        family = alive_family
        self._last_captured_family = family.copy()

        # 1. Broad EXE Name Search (Only used if NOT in Strict Mode)
        if not strict_mode and exe_path and psutil:
            exe_name = os.path.basename(exe_path).lower()
            for proc in psutil.process_iter(['pid', 'name']):
                try:
                    p_pid = proc.info['pid']
                    if p_pid in self._ignored_pids: continue
                    if proc.info['name'].lower() == exe_name:
                        family.add(p_pid)
                except: continue
        
        if family:
            self._log(f"✅ Active PIDs in family: {list(family)}")
        return family

    def _launch_program(self, config):
        """Generalized Program Launch with strict isolation and idempotency."""
        path = config.get("path")
        if not path or not os.path.exists(path):
            self._log(f"❌ Program Path invalid: {path}")
            return False

        target_exe = os.path.basename(path).lower()
        currently_running = False
        target_main_titles = config.get("target_main_titles", ["System", "Main", "Client"])
        
        # 0. MERGE GLOBAL LOGIN CONFIG if applicable
        if self._global_login_config:
            g_path = self._global_login_config.get("path", "")
            g_enabled = self._global_login_config.get("enabled", False)
            
            # Robust comparison: normalize and lowercase
            is_match = False
            if g_path and path:
                if os.path.normpath(g_path).lower() == os.path.normpath(path).lower():
                    is_match = True
                elif os.path.basename(g_path).lower() == os.path.basename(path).lower():
                    is_match = True
            
            if is_match:
                self._log(f"✅ Global Config Match! (UI Enabled={g_enabled})")
                if g_enabled:
                    # FORCE override local config if Global UI has it enabled
                    config["auto_login"] = True
                    config["id"] = self._global_login_config.get("id") or config.get("id")
                    config["pw"] = self._global_login_config.get("pw") or config.get("pw")
                    config["lang"] = self._global_login_config.get("lang") or config.get("lang")
            else:
                self._log(f"ℹ No Global Match for '{target_exe}' (Search: '{os.path.basename(g_path) if g_path else 'None'}')")

        # --- ABSORPTION CHECK (Support reusing an existing instance whenever possible) ---
        # If we already have an active process or a valid main window handle, try to absorb it.
        has_proc = self.program_process is not None
        has_win = self._last_target_hwnd is not None
        self._log(f"🔍 Checking Absorption: Process={has_proc}, Window={has_win}")
        
        if (has_proc or has_win):
            is_same_app = False
            try:
                # Case 1: The original process is still running
                # Note: self.program_process is a subprocess.Popen object, not psutil.Process
                if has_proc:
                    try:
                        # poll() returns None if process is still running
                        running = (self.program_process.poll() is None)
                        if running and os.path.basename(path).lower() == target_exe:
                            self._log(f"  -> Case 1: Original process still running. Name match: {target_exe}")
                            is_same_app = True
                    except Exception as pe:
                        self._log(f"  -> Debug Proc check: {pe}")
                
                # Case 2: The original process exited (common for launchers), but we found a main window
                if not is_same_app and has_win:
                    if win32gui and win32gui.IsWindow(self._last_target_hwnd):
                        self._log(f"  -> Case 2: Detected Window Handle {self._last_target_hwnd} still exists.")
                        # Verify if this window likely belongs to our targeted app
                        try:
                            _, win_pid = win32process.GetWindowThreadProcessId(self._last_target_hwnd)
                            if win_pid in self._last_captured_family:
                                self._log(f"  -> Window belongs to saved PID family ({win_pid}).")
                                is_same_app = True
                            elif psutil:
                                # Fallback: check process name of the window
                                p_curr = psutil.Process(win_pid)
                                p_name = p_curr.name().lower()
                                self._log(f"  -> Checking Process Name of Window: {p_name} vs {target_exe}")
                                if p_name == target_exe:
                                    is_same_app = True
                        except Exception as we:
                            self._log(f"  -> Debug Window check: {we}")
            except Exception as e:
                self._log(f"⚠ Fatal error during absorption check: {e}")
            
            if is_same_app:
                self._log(f"✅ [SUCCESS] Found instance '{target_exe}' currently open -> Reusing instance.")
                return self._wait_for_main_window(config)
            else:
                self._log("  -> No matching instance found. Opening new.")
        # ----------------------------------------------------------------------------------------

        # 1. DYNAMIC ISOLATION (Snapshot existing instances just before launching new one)
        if psutil:
            self._log(f"🛡️ Dynamic Isolation: Identifying existing '{target_exe}' instances to ignore...")
            for proc in psutil.process_iter(['pid', 'name']):
                try:
                    if proc.info['name'].lower() == target_exe:
                        self._ignored_pids.add(proc.info['pid'])
                except: continue
        
        # 2. ALWAYS LAUNCH FRESH (Discard idempotency within profile to support multiple windows)
        self._log(f"🚀 Launching FRESH instance of: {target_exe}")
        self.program_process = None
        self._last_captured_family = set()
        self._last_target_hwnd = None
        
        try:
            if os.path.exists(path):
                # Using CREATE_NEW_CONSOLE or similar is not needed for GUI apps, 
                # but we ensure it's a separate process tree
                self.program_process = subprocess.Popen([path])
                self._log(f"🆕 NEW Process: {self.program_process.pid}. Capturing children...")
                time.sleep(3) # Wait for potential launcher to spawn children
                self._get_process_family(self.program_process.pid, path)
            else:
                self._log(f"❌ Error: {path} not found.")
                return False
        except Exception as e:
            self._log(f"❌ Launch Failed: {e}")
            return False

        # 3. AUTO-LOGIN check
        auto_login = config.get("auto_login", False)
        if auto_login:
            self._log("📋 Starting Auto-Login flow...")
            return self._handle_auto_login(config)
        else:
            self._log(f"ℹ Skipping Auto-Login for '{target_exe}' (Flag is FALSE).")

        # 4. WINDOW FOCUS & ADOPTION (Strict Isolation)
        # Adjusted Threshold: If Auto-Login is OFF, we accept Login Window (Score ~100) or any matching PID
        # If Auto-Login was ON, this part is usually reached AFTER _handle_auto_login succeeds.
        return self._wait_for_main_window(config)

    def _wait_for_main_window(self, config):
        """Standard wait for window with strict PID isolation."""
        path = config.get("path")
        target_main_titles = config.get("target_main_titles", ["System", "Main", "Client"])
        self._log(f"⏳ Waiting for application window (Isolation Mode: ON)...")
        start_t = time.time()
        
        while time.time() - start_t < 60:
            if self.stop_event.is_set(): return False
            
            local_process = self.program_process
            root_pid = local_process.pid if local_process else None
            family_pids = self._get_process_family(root_pid, path, strict_mode=True) if root_pid else self._last_captured_family
            
            best_hwnd = None
            best_score = -1
            
            for win in auto.GetRootControl().GetChildren():
                if win.ControlTypeName == "WindowControl":
                    wname = win.Name or ""
                    try:
                        _, win_pid = win32process.GetWindowThreadProcessId(win.NativeWindowHandle)
                        
                        score = 0
                        if win_pid in family_pids:
                            score += 100
                        elif any(t.lower() in wname.lower() for t in target_main_titles):
                            score += 20
                        
                        # Size is a huge hint for Main Window vs Launcher/Splash
                        rect = win.BoundingRectangle
                        width = rect.right - rect.left
                        height = rect.bottom - rect.top
                        if width > 800 and height > 600:
                            score += 50
                        elif width < 300: # Splash/Launcher
                            score -= 60
                        
                        if win_pid in family_pids and score >= 140:
                            # PERFECT MATCH: PID in family AND Large window
                            best_score = score
                            best_hwnd = win.NativeWindowHandle
                        elif win_pid in family_pids and score >= 100:
                            # Might be Login or Splash, but we keep looking for something better
                            # ONLY accept if we haven't found anything yet
                            if best_score < 100:
                                best_score = score
                                best_hwnd = win.NativeWindowHandle
                        elif score > best_score and score >= 40:
                            best_score = score
                            best_hwnd = win.NativeWindowHandle

                        if best_hwnd == win.NativeWindowHandle:
                            msg = f"🔍 candidate: '{wname}' (Score: {score})"
                            if not hasattr(self, '_last_score_msg') or self._last_score_msg != msg:
                                self._log(msg)
                                self._last_score_msg = msg
                    except: continue
            
            # FINAL CHECK: 
            # If Auto-Login is OFF, we accept any window from the family (Score >= 100)
            # If Auto-Login is ON, we only return True if we hit the Main UI threshold (140)
            threshold = 140 if config.get("auto_login") else 100
            
            if best_hwnd and best_score >= threshold:
                self._last_target_hwnd = best_hwnd
                self._log(f"🎯 Attached to Window (Score: {best_score}, Threshold: {threshold}).")
                try:
                    if win32gui:
                        win32gui.ShowWindow(best_hwnd, win32con.SW_RESTORE)
                        win32gui.ShowWindow(best_hwnd, win32con.SW_MAXIMIZE)
                        win32gui.SetForegroundWindow(best_hwnd)
                except: pass
                return True
            time.sleep(2)

        self._log("⚠ Timeout waiting for main window.")
        return True

    def _handle_auto_login(self, config):
        """Specialized Auto-Login Logic for applications."""

        # Logic started...
        username = config.get("id")
        password = config.get("pw")
        self._log("⏳ Waiting for Login Window...")
        start_t = time.time()
        login_win = None
        target_titles = ["Log in", "Login", "StandardWindow", "Main", "Welcome", "SVC"]
        
        while time.time() - start_t < 60:
            if self.stop_event.is_set(): return False
            
            local_process = self.program_process
            root_pid = local_process.pid if local_process else None
            family_pids = self._get_process_family(root_pid, config.get("path")) if root_pid else self._last_captured_family
            
            # Smart Check: If MAIN window is already open, skip login!
            for win in auto.GetRootControl().GetChildren():
                try:
                    _, win_pid = win32process.GetWindowThreadProcessId(win.NativeWindowHandle)
                    if win_pid in family_pids:
                        wname = win.Name or ""
                        if any(t.lower() in wname.lower() for t in ["client", "system", "main"]):
                            # It looks like we are already in the main app
                            rect = win.BoundingRectangle
                            if (rect.right - rect.left) > 600:
                                self._log("✨ Main window already detected. Skipping Login phase.")
                                self._last_target_hwnd = win.NativeWindowHandle
                                return True
                except: continue

            # Normal Login window search
            for win in auto.GetRootControl().GetChildren():
                if win.ControlTypeName == "WindowControl":
                    try:
                        _, win_pid = win32process.GetWindowThreadProcessId(win.NativeWindowHandle)
                        if win_pid in family_pids:
                            wname = win.Name or ""
                            if any(t.lower() in wname.lower() for t in target_titles):
                                login_win = win
                                break
                    except: continue
                if login_win: break
            
            if not login_win:
                # Fallback to ClassName search
                for win in auto.GetRootControl().GetChildren():
                    if win.ControlTypeName == "WindowControl" and win.ClassName == "StandardWindow":
                        try:
                            _, win_pid = win32process.GetWindowThreadProcessId(win.NativeWindowHandle)
                            if win_pid in family_pids:
                                login_win = win
                                break
                        except: pass
            
            if login_win and login_win.Exists(0):
                break
            time.sleep(2)

        if not login_win:
            self._log("❌ Login Window not found or belongs to another instance.")
            return False

        self._log(f"🪟 Attached to: '{login_win.Name}'")
        login_win.SetFocus()
        time.sleep(1)

        self._log("📋 Phase 2: Targeted Login...")
        try:
            for title in ["Error", "Information", "Notice", "Message"]:
                dlg = auto.WindowControl(searchDepth=1, Name=title)
                if dlg.Exists(0):
                    btn_close = dlg.ButtonControl(Name="OK")
                    if not btn_close.Exists(0): btn_close = dlg.ButtonControl(Name="O K")
                    if btn_close.Exists(0): btn_close.Click(simulateMove=False)
                    time.sleep(0.5)

            login_win.SetFocus()
            auto.SetForegroundWindow(login_win.NativeWindowHandle)
            time.sleep(1.0)

            auto.SendKeys(username, waitTime=0.1)
            time.sleep(0.5)
            auto.SendKeys("{TAB}", waitTime=0.1)
            time.sleep(0.5)
            auto.SendKeys(password, waitTime=0.1)
            time.sleep(0.5)
            auto.SendKeys("{TAB}", waitTime=0.1)
            time.sleep(0.5)
            lang_key = config.get("lang", "English")[0]
            auto.SendKeys(lang_key, waitTime=0.2)
            time.sleep(0.8)
            
            btn_ok = login_win.Control(searchDepth=2, AutomationId='lblOK')
            if not btn_ok.Exists(0):
                for name in ["O K", "OK", "Login"]:
                    btn = login_win.ButtonControl(searchDepth=2, Name=name)
                    if btn.Exists(0): btn_ok = btn; break

            if btn_ok and btn_ok.Exists(0):
                try:
                    btn_ok.SetFocus()
                    time.sleep(0.2)
                    x, y = btn_ok.GetClickablePoint()
                    auto.Click(x, y)
                except:
                    btn_ok.Click(simulateMove=False)
            else:
                auto.SendKeys("{ENTER}")
            
            # 4. Final Verification: Wait for Main UI and LOCK it
            self._log(f"⏳ Waiting for main window after login (PID Isolation: ON)...")
            return self._wait_for_main_window(config)
        except Exception as e:
            self._log(f"⚠ Login Error: {e}")
        return False

    def _execute_action(self, action, index):
        if action['type'] == 'open_app':
            app_name = action.get('app_name')
            self._log(f"🚀 Bước {index+1}: Yêu cầu mở ứng dụng: '{app_name}'")
            try:
                # Ưu tiên lấy cấu hình từ bộ nhớ (đã sync từ giao diện)
                app_cfg = None
                if self.setup_apps:
                    app_cfg = next((a for a in self.setup_apps if a.get("name") == app_name), None)
                
                if app_cfg:
                    self._log(f"✅ Đã tìm thấy cấu hình cho '{app_name}' trong bộ nhớ.")
                    self._last_launched_config = app_cfg # Ghi nhớ để khôi phục nếu lỗi
                    return self._launch_program(app_cfg)
                
                # Nếu không có trong bộ nhớ, thử đọc từ file setup_config.json
                base_dir = os.path.dirname(os.path.abspath(__file__))
                config_path = os.path.join(base_dir, "setup", "setup_config.json")
                if os.path.exists(config_path):
                    with open(config_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        apps = data.get("apps", [])
                        app_cfg = next((a for a in apps if a["name"] == app_name), None)
                        if app_cfg:
                            self._log(f"📂 Đã tải cấu hình cho '{app_name}' từ đĩa.")
                            self._last_launched_config = app_cfg # Ghi nhớ để khôi phục nếu lỗi
                            return self._launch_program(app_cfg)
                
                self._log(f"❌ Không tìm thấy cấu hình cho ứng dụng '{app_name}'.")
                return False
            except Exception as e:
                self._log(f"❌ Lỗi khi mở ứng dụng: {e}")
                return False
        return super()._execute_action(action, index)

    def play(self, actions, loop_count=1, login_config=None):
        if pythoncom: pythoncom.CoInitialize()
        self._global_login_config = login_config # Save for global awareness
        
        # Reset ephemeral state for a new session
        self._last_target_hwnd = None
        self._last_captured_family = set()
        self.program_process = None
        self._ignored_pids = set()

        try:
            # Note: Removed immediate global launch at start (fixes unwanted opening).
            # The 'open_app' step in properties will trigger it with the login_config if needed.
            if login_config and login_config.get("enabled"):
                self._log("🏁 Playback started (Main App will open ONLY if profile requests it).")

            if hasattr(self, '_last_target_hwnd') and self._last_target_hwnd:
                try:
                    if ctypes:
                        user32 = ctypes.windll.user32
                        if user32.IsIconic(self._last_target_hwnd):
                            user32.ShowWindow(self._last_target_hwnd, 9)
                        else:
                            user32.ShowWindow(self._last_target_hwnd, 5)
                        user32.SetForegroundWindow(self._last_target_hwnd)
                        time.sleep(1)
                except Exception: pass

            max_retries = 3
            retry_count = 0
            while retry_count <= max_retries:
                success = super().play(actions, loop_count=loop_count)
                if success: return True
                
                # Retry for any failure (including step errors)
                # EXCEPT when manual stop requested
                if not success:
                    if self._stop_event.is_set():
                        self._log("Stopping by user request.")
                        return False
                    
                    retry_count += 1
                    if retry_count <= max_retries:
                        fail_type = getattr(self, 'last_failure_type', 'unknown error')
                        self._log(f"⚠ Execution error ({fail_type}). Retrying... attempt {retry_count}/{max_retries}")
                        self.kill_program()
                        time.sleep(5)
                        
                        # Khôi phục đúng ứng dụng vừa được mở ở trên
                        rec_config = getattr(self, '_last_launched_config', login_config)
                        if rec_config and rec_config.get("enabled", rec_config.get("auto_login")):
                            self._log(f"⚙️ Tự động khôi phục ứng dụng: {os.path.basename(rec_config.get('path', 'App'))}")
                            self._launch_program(rec_config)
                        continue
                return False
        except Exception as e:
            self._log(f"❌ SmartPlay Error: {e}")
            return False
        finally:
            if self.stop_event.is_set(): self.kill_program()
