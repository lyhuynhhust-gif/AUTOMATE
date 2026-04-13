import time
import logging
import ctypes
import ctypes.wintypes
from pynput import mouse, keyboard
import io
import base64
import threading
import queue

try:
    import pywinauto
    HAS_PYWINAUTO = True
except ImportError:
    HAS_PYWINAUTO = False

try:
    import uiautomation as auto
    HAS_UIAUTOMATION = True
except ImportError:
    HAS_UIAUTOMATION = False

try:
    from PIL import ImageGrab, ImageDraw, Image, ImageOps, ImageEnhance
    import numpy as np
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    import win32gui
    import win32con
    HAS_WIN32 = True
except ImportError:
    HAS_WIN32 = False

logging.basicConfig(level=logging.INFO)

import os
import shutil
import pytesseract

TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

def init_tesseract():
    """Lazy initialization of Tesseract to avoid startup lag."""
    global TESSERACT_PATH
    if os.path.exists(TESSERACT_PATH):
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH
        logging.info(f"✅ Tesseract OCR configured from: {TESSERACT_PATH}")
        return True
    elif shutil.which("tesseract"):
        logging.info("✅ Tesseract OCR found in system PATH")
        return True
    else:
        logging.warning("⚠️ Tesseract OCR NOT FOUND! Object name detection via OCR will be disabled.")
        return False

# Run check in background thread to avoid blocking main UI startup
threading.Thread(target=init_tesseract, daemon=True).start()


# ══════════════════════════════════════════════════════════
#  ELEMENT DETECTION STRATEGIES
# ══════════════════════════════════════════════════════════

def _strategy_pywinauto_uia(x, y, desktop):
    """Strategy 1: pywinauto UIA backend."""
    if not desktop:
        return None
    try:
        element = desktop.from_point(x, y)
        info = element.element_info

        name = (element.window_text() or "").strip()
        ctrl_type = info.control_type or ""
        auto_id = (getattr(info, 'automation_id', '') or "").strip()

        # Good name found directly
        if name and len(name) < 80:
            return f"{name} ({ctrl_type})"

        # automation_id
        if auto_id and len(auto_id) < 80:
            return f"{auto_id} ({ctrl_type})"

        # Check children for text
        try:
            children = element.children()
            texts = []
            for child in children[:10]:
                child_name = (child.window_text() or "").strip()
                if child_name and len(child_name) < 100:
                    texts.append(child_name)
            
            if texts:
                # If it's a list item, combine first few texts
                if ctrl_type in ("ListItem", "DataItem"):
                    combined = " | ".join(texts[:3])
                    return f"{combined} ({ctrl_type})"
                return f"{texts[0]} ({ctrl_type})"
        except Exception:
            pass

        # Walk up parents but SKIP top-level windows
        current = element
        for depth in range(3):
            try:
                parent = current.parent()
                if not parent:
                    break
                parent_name = (parent.window_text() or "").strip()
                parent_type = parent.element_info.control_type or ""
                
                # If parent has a name, it's often a label or group
                if parent_name and len(parent_name) < 80 and parent_type not in ("Window", "Pane", "Custom", ""):
                    return f"{parent_name} > {ctrl_type}"
                
                current = parent
            except Exception:
                break

        # Fallback to class name if nothing else
        class_name = info.class_name or ""
        if class_name:
            return f"{class_name} [{ctrl_type}]"

        return None
    except Exception:
        return None


def is_generic_name(name):
    """Checks if the detected name is a generic/uninformative string."""
    if not name:
        return True
    name_str = str(name).strip()
    if not name_str:
        return True
        
    name_lower = name_str.lower()
    generics = {
        "tkchild", "pane", "window", "custom", "dataitem", "listitem", 
        "unknown", "element", "container", "group", "text", "label",
        "chrome_renderwidgethostviewwin", "intermediate d3d window"
    }
    
    # Check if it's just a generic term or contains generic bracketed info only
    clean_name = name_lower.split('[')[0].strip()
    clean_name = clean_name.split('(')[0].strip()
    
    if clean_name in generics or not clean_name:
        return True
    
    # If it's something like "WindowsForms10.Window.8.app.0.2bf8098_r7_ad1", it's generic
    if "windowsforms10" in name_lower and ("window" in name_lower or "app" in name_lower):
        return True
        
    return False


def _strategy_neighbor_labels(x, y, desktop):
    """Strategy 1.5: Look for nearby labels/text elements if the target is anonymous."""
    if not desktop:
        return None
    try:
        element = desktop.from_point(x, y)
        if element.window_text():
            return None # Already has a name
            
        # Look at siblings (previous is usually the label)
        try:
            parent = element.parent()
            if parent:
                children = parent.children()
                idx = -1
                for i, child in enumerate(children):
                    if child.handle == element.handle:
                        idx = i
                        break
                
                # Check 2 siblings before
                for i in range(max(0, idx-2), idx):
                    name = children[i].window_text()
                    if name and len(name) < 50:
                        return f"{name} > {element.element_info.control_type}"
        except: pass
        return None
    except: return None


def _strategy_uiautomation(x, y):
    """Strategy 1: UI Automation - Direct element metadata identification."""
    if not HAS_UIAUTOMATION:
        return None
    try:
        # Get element from point using uiautomation (auto is already imported)
        element = auto.ControlFromPoint(x, y)
        if element:
            name = element.Name.strip()
            ctype = element.ControlTypeName
            
            # Filter generic or noisy names
            if name and not is_generic_name(name):
                # Clean up name if it has garbage (just in case)
                garbage = ['|', '~', '*', '°', '_', '«', '»']
                for char in garbage:
                    name = name.replace(char, ' ')
                name = ' '.join(name.split()).strip()
                
                if name:
                    return f"[{ctype}] {name}"
            
            # If no name but has AutoId or ClassName, use that for precision
            aid = element.AutomationId
            if aid and len(aid) < 40 and not is_generic_name(aid):
                return f"[{ctype}] ID:{aid}"
                
            cls = element.ClassName
            if cls and len(cls) < 40 and not is_generic_name(cls):
                return f"[{ctype}] Class:{cls}"
                
            # Fallback to ControlType only if it's meaningful
            if ctype not in ("PaneControl", "WindowControl", "GroupControl"):
                return f"[{ctype}]"
    except Exception:
        pass
    return None


def _strategy_win32_accessible(x, y):
    """Strategy 2: Win32 MSAA AccessibleObjectFromPoint.
    Works much better for Java/web-based apps like YMS."""
    try:
        import comtypes
        import comtypes.client
        from comtypes.automation import VARIANT, VT_I4

        # Define POINT structure
        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        oleacc = ctypes.oledll.oleacc

        # IAccessible interface GUID
        IAccessible = comtypes.GUID('{618736E0-3C3D-11CF-810C-00AA00389B71}')

        p_acc = ctypes.POINTER(comtypes.IUnknown)()
        var_child = VARIANT()
        var_child.vt = VT_I4
        var_child.value = 0

        pt = POINT(x, y)
        hr = oleacc.AccessibleObjectFromPoint(pt, ctypes.byref(p_acc), ctypes.byref(var_child))

        if hr == 0 and p_acc:
            try:
                acc = p_acc.QueryInterface(comtypes.automation.IDispatch)
                # Use var_child instead of hardcoded 0 (CRITICAL FIX)
                name = acc.accName(var_child)
                if name and str(name).strip():
                    n_str = str(name).strip()
                    # If it's a generic WinForms prefix, try to find something better in children or value
                    if "WindowsForms10" not in n_str and len(n_str) < 100:
                        return n_str
                
                # Try accValue
                value = acc.accValue(var_child)
                if value and str(value).strip() and len(str(value)) < 100:
                    v_str = str(value).strip()
                    if not is_generic_name(v_str):
                        return v_str
                
                # Try accDescription
                try:
                    desc = acc.accDescription(var_child)
                    if desc and str(desc).strip() and len(str(desc)) < 100:
                        d_str = str(desc).strip()
                        if not is_generic_name(d_str):
                            return d_str
                except Exception: pass

                # Fallback to name if it's not generic
                if name and str(name).strip() and len(str(name)) < 100:
                    n_str = str(name).strip()
                    if not is_generic_name(n_str):
                        return n_str
            except Exception:
                pass
    except Exception:
        pass

    return None


def _strategy_win32_text(x, y):
    """Strategy 3: Simple Win32 GetWindowText / ChildWindowFromPoint."""
    if not HAS_WIN32:
        return None
    try:
        hwnd = win32gui.WindowFromPoint((x, y))
        if not hwnd:
            return None

        # Try ChildWindowFromPointEx for more precise child detection
        rect = win32gui.GetWindowRect(hwnd)
        client_x = x - rect[0]
        client_y = y - rect[1]

        try:
            child = win32gui.ChildWindowFromPoint(hwnd, (client_x, client_y))
            if child and child != hwnd:
                child_text = win32gui.GetWindowText(child)
                child_class = win32gui.GetClassName(child)
                if child_text and child_text.strip() and len(child_text) < 80:
                    return f"{child_text.strip()} [{child_class}]"
        except Exception:
            pass

        # Enumerate child windows to find closest match
        children_found = []
        def enum_callback(child_hwnd, extra):
            try:
                r = win32gui.GetWindowRect(child_hwnd)
                if r[0] <= x <= r[2] and r[1] <= y <= r[3]:
                    text = win32gui.GetWindowText(child_hwnd)
                    cls = win32gui.GetClassName(child_hwnd)
                    if text and text.strip():
                        area = (r[2] - r[0]) * (r[3] - r[1])
                        children_found.append((area, text.strip(), cls))
            except Exception:
                pass
            return True

        try:
            win32gui.EnumChildWindows(hwnd, enum_callback, None)
        except Exception:
            pass

        if children_found:
            children_found.sort(key=lambda c: c[0])
            text, cls = children_found[0][1], children_found[0][2]
            if len(text) < 80:
                return f"{text} [{cls}]"

        win_text = win32gui.GetWindowText(hwnd)
        win_class = win32gui.GetClassName(hwnd)
        if win_text and win_text.strip() and len(win_text) < 50:
            return f"{win_text.strip()} [{win_class}]"

    except Exception:
        pass

    return None


def _strategy_ocr(x, y, width=400, height=30):
    """
    Strategy 4: Radar OCR - Standardized for high accuracy. 
    Uses advanced preprocessing to eliminate extraneous characters.
    """
    if not HAS_PIL:
        return None
    try:
        import pytesseract
        from PIL import ImageOps, ImageEnhance, ImageFilter
        
        # Priority regions
        scan_regions = [
            (x + 12, y - height // 2, width, height), # Right
            (x - width - 5, y - height // 2, width, height) # Left
        ]
        
        for sx, sy, sw, sh in scan_regions:
            left, top, right, bottom = sx, sy, sx + sw, sy + sh
            img = ImageGrab.grab(bbox=(max(0, left), max(0, top), right, bottom))
            
            # --- 1. Grayscale & Scale ---
            img = img.convert('L')
            img = img.resize((img.width * 2, img.height * 2), Image.Resampling.LANCZOS)
            
            # --- 2. Auto-Invert (Crucial for Dark Themes) ---
            # If the image is mostly dark, Tesseract struggles. Invert it to be black on white.
            stat = np.array(img)
            avg_brightness = np.mean(stat)
            if avg_brightness < 100: # Dark background detected
                img = ImageOps.invert(img)
            
            # --- 3. Contrast & Denoise ---
            img = ImageEnhance.Contrast(img).enhance(2.0)
            img = img.filter(ImageFilter.MedianFilter(size=3)) # Remove pepper noise
            
            # --- 4. Adaptive Thresholding (Otsu-like via manual logic) ---
            # Calculate mean of min and max for a local adaptive threshold
            stat = np.array(img)
            min_p, max_p = np.min(stat), np.max(stat)
            if max_p - min_p > 40: # Only threshold if there's enough contrast
                threshold = (int(min_p) + int(max_p)) // 2
                img = img.point(lambda p: 255 if p > threshold else 0)
            
            # --- 5. Tesseract Execution ---
            # PSM 7: Single line, PSM 6: Uniform block (sometimes better for UI)
            config = '--psm 7 --oem 3'
            try:
                text = pytesseract.image_to_string(img, config=config, lang='vie+eng').strip()
            except:
                text = pytesseract.image_to_string(img, config=config, lang='eng').strip()
            
            # --- 6. Intelligent Cleaning ---
            import re
            
            # Remove all characters except word characters (letters/numbers/VN chars), spaces, dashes, slashes, and ampersands
            text = re.sub(r'[^\w\s\-\/&]', '', text)
            
            # Context-specific prefix cleaning (common Tesseract UI noise)
            bad_prefixes = ['sf ', 'sf', 'wnscam', 'wnscam)', 'wns']
            text_lower = text.lower()
            for bp in bad_prefixes:
                if text_lower.startswith(bp):
                    text = text[len(bp):]
            
            text = ' '.join(text.split()).strip()
            
            if text and len(text) >= 2 and any(c.isalnum() for c in text):
                # Final check: generic filter check
                if not is_generic_name(text):
                    return text
    except Exception as e:
        logging.debug(f"OCR Radar failure: {e}")
    return None

# ── Action Enrichment Worker ───────────────────────────────────

class ActionEnricher(threading.Thread):
    """
    Worker thread that handles expensive operations outside the listener thread.
    """
    def __init__(self, recorder):
        super().__init__(name="ActionEnricher", daemon=True)
        self.recorder = recorder
        self.queue = queue.Queue()
        self.alive = True
    
    def run(self):
        logging.info("💎 Diamond Shield Enricher worker started.")
        while self.alive:
            try:
                action = self.queue.get(timeout=1.0)
                if action is None: break
                
                x, y = action.get('x', action.get('x1')), action.get('y', action.get('y1'))
                if x is not None and y is not None:
                    props = self.recorder.get_element_props(x, y)
                    action['ui_props'] = props
                    action['element'] = self.recorder.get_element_at(x, y)
                    action['object_name'] = action['element']
                    action['ocr_text'] = props['ocr_text']
                    # Lưu parent_automation_id để player tìm đúng container
                    if props.get('parent_automation_id'):
                        action['parent_automation_id'] = props['parent_automation_id']
                
                if HAS_PIL and action['type'] in ('click', 'drag'):
                    try:
                        size = 60
                        ix, iy = int(x), int(y)
                        bbox = (ix - size, iy - size, ix + size, iy + size)
                        img = ImageGrab.grab(bbox=bbox)
                        draw = ImageDraw.Draw(img)
                        draw.line((size-10, size, size+10, size), fill="red", width=2)
                        draw.line((size, size-10, size, size+10), fill="red", width=2)
                        buf = io.BytesIO()
                        img.save(buf, format="PNG")
                        thumb_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
                        action['thumbnail_base64'] = thumb_b64
                    except Exception: pass

                if self.recorder.callback:
                    self.recorder.callback(action)
                
                self.queue.task_done()
            except queue.Empty: continue
            except Exception as e:
                logging.error(f"Enricher error: {e}")

    def stop(self):
        self.alive = False
        self.queue.put(None)


# ══════════════════════════════════════════════════════════
#  RECORDER CLASS
# ══════════════════════════════════════════════════════════

class ActionRecorder:
    def __init__(self, callback=None):
        self.actions = []
        self.start_time = 0.0
        self.last_action_time = 0.0
        self.mouse_listener = None
        self.keyboard_listener = None
        self.currently_pressed = set()
        self.is_recording = False
        self.is_paused = False
        self.callback = callback
        self.drag_start_pos = None
        
        # 🛡️ DIAMOND SHIELD Synchronization
        self._lock = threading.Lock()
        self._enricher = None # Created on start()
        
        self.text_buffer = ""
        self.buffer_start_time = 0.0
        
        self._last_click_info = None
        self._last_release_time = 0.0
        self._last_record_time = 0.0
        self._ignore_sequence = False
        self._click_count = 0
        self._instance_id = hex(id(self))
        logging.debug(f"🚀 Recorder Instance Created: {self._instance_id}")

        if HAS_PYWINAUTO:
            try: self.desktop = pywinauto.Desktop(backend="uia")
            except: self.desktop = None
        else: self.desktop = None

        self.modifiers = {'ctrl', 'ctrl_l', 'ctrl_r', 'alt', 'alt_l', 'alt_r', 'shift', 'shift_l', 'shift_r', 'cmd', 'win'}

    def get_element_props(self, x, y):
        """
        Returns a dictionary of UI properties at (x, y).
        Priority: uiautomation → pywinauto → MSAA → OCR
        uiautomation được ưu tiên vì đã proven hoạt động tốt với YMS Infragistics.
        """
        props = {
            "name": "",
            "automation_id": "",
            "class_name": "",
            "control_type": "",
            "full_path": "",
            "ocr_text": ""
        }

        # ── Strategy 0: uiautomation (ưu tiên cao nhất cho YMS) ──
        if HAS_UIAUTOMATION:
            try:
                el = auto.ControlFromPoint(x, y)
                if el:
                    name = (el.Name or "").strip()
                    aid = (el.AutomationId or "").strip()
                    ctype = el.ControlTypeName or ""
                    cls = (el.ClassName or "").strip()

                    if name and not is_generic_name(name):
                        props["name"] = name
                    if aid and not is_generic_name(aid):
                        props["automation_id"] = aid
                    props["control_type"] = ctype
                    props["class_name"] = cls

                    # Leo lên parent để lấy context (VD: "RANK > ListItem")
                    try:
                        parent = el.GetParentControl()
                        if parent:
                            p_name = (parent.Name or "").strip()
                            p_aid = (parent.AutomationId or "").strip()
                            p_type = parent.ControlTypeName or ""
                            # Lưu parent info để player có thể tìm đúng container
                            if p_aid and not is_generic_name(p_aid):
                                props["parent_automation_id"] = p_aid
                            if p_name and p_type not in ("WindowControl", "PaneControl"):
                                props["full_path"] = f"{p_name} > {ctype}"
                    except: pass
            except: pass

        # ── Strategy 1: pywinauto UIA (bổ sung nếu uiautomation thiếu) ──
        if HAS_PYWINAUTO and self.desktop and not props["name"]:
            try:
                element = self.desktop.from_point(x, y)
                info = element.element_info
                name = (element.window_text() or "").strip()
                aid = (getattr(info, 'automation_id', '') or "").strip()

                if name and not is_generic_name(name):
                    props["name"] = name
                if aid and not props["automation_id"]:
                    props["automation_id"] = aid
                if not props["control_type"]:
                    props["control_type"] = info.control_type or ""
                if not props["class_name"]:
                    props["class_name"] = info.class_name or ""

                if not props["full_path"]:
                    try:
                        parent = element.parent()
                        if parent:
                            p_name = (parent.window_text() or "").strip()
                            p_type = parent.element_info.control_type or ""
                            if p_name and p_type not in ("Window", "Pane"):
                                props["full_path"] = f"{p_name} > {props['control_type']}"
                    except: pass
            except: pass

        # ── Strategy 2: Win32 MSAA (fallback cho app không support UIA) ──
        if not props["name"]:
            msaa_result = _strategy_win32_accessible(x, y)
            if msaa_result:
                props["name"] = msaa_result

        # ── Strategy 3: OCR (last resort) ──
        ocr_text = _strategy_ocr(x, y)
        if ocr_text:
            props["ocr_text"] = ocr_text

        return props

    def get_element_at(self, x, y):
        """Logic to produce a descriptive 'Power Automate' style name."""
        p = self.get_element_props(x, y)
        
        display_name = ""

        # Priority 1: Full path + Name (Most descriptive)
        if p.get("full_path") and p["name"]:
            display_name = f"[{p['control_type']}] {p['full_path']}: {p['name']}"
        # Priority 2: Name + ControlType
        elif p["name"]:
            display_name = f"[{p['control_type'] or 'Element'}] {p['name']}"
        # Priority 3: OCR nếu UI không có tên
        elif p["ocr_text"]:
            display_name = f"[{p['control_type'] or 'Text'}] OCR: {p['ocr_text']}"
        # Priority 4: AutomationId
        elif p["automation_id"]:
            display_name = f"[{p['control_type'] or 'Control'}] ID:{p['automation_id']}"
        else:
            display_name = "Unknown Element"

        # Append AutomationId nếu chưa có trong tên (ngắn thôi)
        if p["automation_id"] and p["automation_id"].lower() not in display_name.lower():
            if len(display_name) < 40:
                display_name += f" ({p['automation_id']})"

        return display_name

    def get_elapsed_delay(self):
        now = time.time()
        delay = now - self.last_action_time
        self.last_action_time = now
        return round(delay, 2)

    def _flush_buffer(self):
        if not self.text_buffer: return
        delay = round(self.buffer_start_time - self.last_action_time, 2)
        if delay < 0: delay = 0
        action = {
            "type": "type_text", "text": self.text_buffer, "element": "",
            "object_name": f"Type: {self.text_buffer}", "delay": delay
        }
        self.actions.append(action)
        self.last_action_time = time.time()
        self.text_buffer = ""
        if self.callback: self.callback(action)

    def on_click(self, x, y, button, pressed):
        if not self.is_recording or self.is_paused: return

        # Ignore clicks on our own application UI (Main app, Overlay, Dialogs)
        try:
            import win32gui
            import win32process
            import os
            hwnd = win32gui.WindowFromPoint((int(x), int(y)))
            root_hwnd = win32gui.GetAncestor(hwnd, 2) # GA_ROOT
            _, pid = win32process.GetWindowThreadProcessId(root_hwnd)
            if pid == os.getpid():
                return
        except: pass

        if pressed:
            now = time.time()
            if now - self._last_release_time < 0.3:
                logging.warning(f"🛡️ [{self._instance_id}] TITANIUM Passive: Ignoring PRESS (diff: {now - self._last_release_time:.3f}s)")
                self._ignore_sequence = True
                return
            if now - self._last_record_time < 0.4:
                logging.warning(f"🛡️ [{self._instance_id}] TITANIUM Cooldown: Ignoring PRESS (cooldown: {now - self._last_record_time:.3f}s)")
                self._ignore_sequence = True
                return
            self._ignore_sequence = False
            self._flush_buffer()
            self.drag_start_pos = (x, y, now)
            logging.info(f"🖱️ [{self._instance_id}] Mouse Down @({int(x)}, {int(y)})")
        else:
            self._last_release_time = time.time()
            if self._ignore_sequence: return
            with self._lock:
                if not self.drag_start_pos: return
                start_x, start_y, start_time = self.drag_start_pos
                self.drag_start_pos = None
                now = time.time()
                if now - self._last_record_time < 0.25:
                     logging.warning(f"🛡️ [{self._instance_id}] DIAMOND Active: BLOCKED rapid-fire (diff: {now - self._last_record_time:.3f}s)")
                     return
                dist = ((x - start_x)**2 + (y - start_y)**2)**0.5
                delay = round(start_time - self.last_action_time, 2)
                if delay < 0: delay = 0

                # Increase drag threshold to 35px to prevent shaky hands dragging
                if dist > 35:
                    action = {
                        "type": "drag", "x1": start_x, "y1": start_y, "x2": x, "y2": y,
                        "button": str(button).split('.')[-1], "element": "Detecting...",
                        "object_name": "Detecting...", "delay": delay
                    }
                else:
                    action = {
                        "type": "click", "x": start_x, "y": start_y,
                        "button": str(button).split('.')[-1], "element": "Detecting...",
                        "object_name": "Detecting...", "delay": delay
                        # smart_wait_timeout: để trống, user tự thêm cho step cần thiết
                    }
                if self._last_click_info:
                    lx, ly, lt, ltype = self._last_click_info
                    dist_last = ((start_x - lx)**2 + (start_y - ly)**2)**0.5
                    time_diff = now - lt
                    # DIAMOND Proxy: Lọc các cú click nhiễu/ma (jitter)
                    # Ngưỡng 0.4s cho phép double-click tự nhiên (~0.5s)
                    if dist_last < 50 and time_diff < 0.4:
                         logging.warning(f"🛡️ [{self._instance_id}] DIAMOND Proxy: Blocked jitter/ghost (dist: {dist_last:.1f}px, time: {time_diff:.3f}s)")
                         return
                self._last_click_info = (start_x, start_y, now, action['type'])
                self._last_record_time = now
                self._click_count += 1
                self.actions.append(action)
                self.last_action_time = now
                logging.info(f"📍 [{self._instance_id}] Recorded Action #{self._click_count}: {action['type']} @({int(start_x)},{int(start_y)})")
                
                # Immediate callback for UI feedback
                if self.callback:
                    self.callback(action)
                    
                if self._enricher: self._enricher.queue.put(action)

    def on_scroll(self, x, y, dx, dy):
        if self.is_recording and not self.is_paused:
            self._flush_buffer()
            delay = self.get_elapsed_delay()
            name = self.get_element_at(x, y)
            action = {
                "type": "scroll", "x": x, "y": y, "dx": dx, "dy": dy,
                "element": name, "object_name": name, "delay": delay
            }
            self.actions.append(action)
            if self.callback: self.callback(action)

    def on_press(self, key):
        if not self.is_recording or self.is_paused: return
        try: k = key.char if hasattr(key, 'char') and key.char else str(key).replace('Key.', '')
        except: k = str(key).replace('Key.', '')
        if k and k != 'None': self.currently_pressed.add(k.lower())

    def on_release(self, key):
        if not self.is_recording or self.is_paused: return
        is_char = False
        char_val = ""
        try:
            if hasattr(key, 'char') and key.char:
                is_char = True
                char_val = key.char
            elif key == keyboard.Key.space:
                is_char = True
                char_val = " "
        except: pass
        try: k = char_val if is_char else str(key).replace('Key.', '')
        except: k = str(key).replace('Key.', '')
        k_lower = k.lower()
        if not k or k_lower == 'none': return
        if len(self.currently_pressed) > 1:
            self._flush_buffer()
            current_keys = sorted(list(self.currently_pressed))
            norm_keys = []
            for kp in current_keys:
                nk = kp.lower()
                if nk.startswith('alt_'): nk = 'alt'
                if nk.startswith('ctrl_'): nk = 'ctrl'
                if nk.startswith('shift_'): nk = 'shift'
                norm_keys.append(nk)
            hotkey_str = "+".join(sorted(list(set(norm_keys))))
            if hotkey_str in ["alt+r", "alt+f5", "alt+h", "alt+s", "alt+c", "alt+p"]:
                logging.info(f"Ignored control hotkey: {hotkey_str}")
                return
            if not (self.actions and self.actions[-1]['type'] == 'hotkey' and sorted(self.actions[-1].get('keys', [])) == current_keys):
                delay = self.get_elapsed_delay()
                action = {
                    "type": "hotkey", "keys": current_keys, "element": "",
                    "object_name": f"Hotkey: {'+'.join(current_keys)}", "delay": delay
                }
                self.actions.append(action)
                if self.callback: self.callback(action)
        elif k_lower == 'esc':
            self._flush_buffer()
            logging.info("Ignored Esc key during recording.")
        elif k_lower not in self.modifiers:
            if is_char:
                if not self.text_buffer: self.buffer_start_time = time.time()
                self.text_buffer += char_val
            else:
                self._flush_buffer()
                delay = self.get_elapsed_delay()
                action = {
                    "type": "key",
                    "key": k,
                    "element": "",
                    "object_name": f"Key: {k}",
                    "delay": delay
                }
                self.actions.append(action)
                if self.callback: self.callback(action)
        if k_lower in self.currently_pressed:
            self.currently_pressed.remove(k_lower)

    # ── Control ────────────────────────────────────────────────
    def start(self, initial_actions=None):
        # Force stop any existing listeners to prevent duplication
        try: self.stop()
        except: pass

        self.actions = list(initial_actions) if initial_actions else []
        self._click_count = len(self.actions)
        self._last_record_time = time.time() # Start cooldown immediately
        self.currently_pressed = set()
        self.start_time = time.time()
        self.last_action_time = self.start_time
        self.is_recording = True
        self.is_paused = False
        self._last_click_info = None

        self.mouse_listener = mouse.Listener(
            on_click=self.on_click,
            on_scroll=self.on_scroll
        )
        self.keyboard_listener = keyboard.Listener(
            on_press=self.on_press,
            on_release=self.on_release
        )
        
        # Start enricher worker
        self._enricher = ActionEnricher(self)
        self._enricher.start()
        
        self.mouse_listener.start()
        self.keyboard_listener.start()
        logging.info("Recording started.")

    def pause(self):
        if self.is_recording:
            self.is_paused = True
            logging.info("Recording paused.")

    def resume(self):
        if self.is_recording:
            self.is_paused = False
            self.last_action_time = time.time()
            logging.info("Recording resumed.")

    def stop(self):
        self._flush_buffer()
        self.is_recording = False
        self.is_paused = False
        if self.mouse_listener:
            self.mouse_listener.stop()
        if self.keyboard_listener:
            self.keyboard_listener.stop()
        
        # Stop enricher
        if hasattr(self, '_enricher') and self._enricher:
            self._enricher.stop()

        # Clean up modifier-only keys
        cleaned = []
        for a in self.actions:
            if a['type'] == 'key' and (a.get('key') == 'none' or a.get('key') in self.modifiers):
                continue
            cleaned.append(a)
        self.actions = cleaned

        logging.info(f"Recording stopped. {len(self.actions)} actions captured.")
        return self.actions

    # (Object discovery worker removed)
