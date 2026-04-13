"""
Recording Overlay — Flashing red border + floating control bar during recording.
"""
import tkinter as tk
import customtkinter as ctk


class RecordingOverlay(tk.Toplevel):
    """Full-screen transparent overlay with flashing red border."""

    def __init__(self):
        super().__init__()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-transparentcolor", "white")
        self.config(bg="white")

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{sw}x{sh}+0+0")

        self.canvas = tk.Canvas(self, width=sw, height=sh, bg="white", highlightthickness=0)
        self.canvas.pack()

        self.border_width = 10
        self.rect = self.canvas.create_rectangle(
            self.border_width / 2, self.border_width / 2,
            sw - self.border_width / 2, sh - self.border_width / 2,
            outline="red", width=self.border_width
        )
        self.is_visible = True
        self.flash_id = None
        self.text_after_id = None
        self.flash()

    def flash(self):
        if hasattr(self, "canvas") and self.canvas.winfo_exists():
            self.is_visible = not self.is_visible
            color = "red" if self.is_visible else "white"
            self.canvas.itemconfig(self.rect, outline=color)
            self.flash_id = self.after(500, self.flash)

    def stop_flash(self):
        """Stop the flashing border mechanism and clear existing scheduled actions."""
        if hasattr(self, 'flash_id') and self.flash_id is not None:
            self.after_cancel(self.flash_id)
            self.flash_id = None
        if hasattr(self, 'text_after_id') and self.text_after_id is not None:
            self.after_cancel(self.text_after_id)
            self.text_after_id = None
        self.is_visible = False
        if hasattr(self, "canvas") and self.canvas.winfo_exists():
            self.canvas.itemconfig(self.rect, outline="white")

    def show_action(self, action):
        """Show action feedback text on the overlay."""
        if not hasattr(self, "canvas") or not self.canvas.winfo_exists(): return
        
        # Remove old text
        if hasattr(self, "action_text_id"):
            self.canvas.delete(self.action_text_id)
            
        if self.text_after_id:
            self.after_cancel(self.text_after_id)
            self.text_after_id = None
            
        atype = action.get('type', '').upper()
        name = action.get('object_name', '')
        if not name and 'element' in action:
            name = action['element']
            
        txt = f"{atype}: {name}"
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        
        self.action_text_id = self.canvas.create_text(
            sw//2, sh - 100, text=txt,
            fill="red", font=("Helvetica", 24, "bold"),
            anchor="center"
        )
        self.text_after_id = self.after(1500, lambda: self.canvas.delete(self.action_text_id) if hasattr(self, "canvas") and self.canvas.winfo_exists() else None)

    def set_paused(self, is_paused):
        if is_paused:
            self.canvas.itemconfig(self.rect, outline="yellow")
            self.is_visible = False
        else:
            self.is_visible = True
            self.flash()


class ControlBar(tk.Toplevel):
    """Floating control bar during recording with keyboard shortcuts."""

    def __init__(self, on_stop, on_pause, on_resume, on_cancel, on_checkpoint=None, on_loading_check=None, on_excel=None, on_date=None, on_copy=None, on_paste=None):
        super().__init__()
        self.on_stop = on_stop
        self.on_pause = on_pause
        self.on_resume = on_resume
        self.on_cancel = on_cancel
        self.on_checkpoint = on_checkpoint
        self.on_loading_check = on_loading_check
        self.on_excel = on_excel
        self.on_date = on_date
        self.on_copy = on_copy
        self.on_paste = on_paste

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.92)

        # Position: center-right
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w, h = 92, 530
        # Check if coordinates are safe
        geom = f"{w}x{h}+{sw - w - 10}+{sh // 2 - h // 2}"
        self.geometry(geom)

        self.frame = ctk.CTkFrame(self, corner_radius=10, border_width=1, border_color="#e74c3c")
        self.frame.pack(fill="both", expand=True)

        # ── Drag handle ──
        self.drag_handle = ctk.CTkFrame(self.frame, height=15, fg_color="#34495e", corner_radius=0)
        self.drag_handle.pack(fill="x", side="top")
        self.drag_handle.bind("<Button-1>", self._start_move)
        self.drag_handle.bind("<B1-Motion>", self._do_move)

        self.label = ctk.CTkLabel(self.frame, text="● REC", text_color="#e74c3c",
                                  font=ctk.CTkFont(size=11, weight="bold"))
        self.label.pack(pady=(1, 2))

        # Helper to add buttons with shortcuts
        def add_btn(text, color, h_color, cmd, shortcut):
            btn = ctk.CTkButton(self.frame, text=text, width=82, height=26,
                               fg_color=color, hover_color=h_color,
                               font=ctk.CTkFont(size=10), command=cmd)
            btn.pack(pady=(1, 0))
            if shortcut:
                ctk.CTkLabel(self.frame, text=f"Alt+{shortcut}",
                               font=ctk.CTkFont(size=7), text_color="gray").pack(pady=(0, 1))
            else:
                ctk.CTkLabel(self.frame, text="", height=2).pack()
            return btn

        self.btn_pause = add_btn("⏸ Pause", "#f39c12", "#e67e22", self._toggle_pause, "H")
        self.btn_stop = add_btn("⏹ Stop", "#c0392b", "#e74c3c", self.on_stop, "S")
        self.btn_copy = add_btn("📂 Copy", "#3498db", "#2980b9", self._do_copy, None)
        self.btn_paste = add_btn("📋 Paste", "#2ecc71", "#27ae60", self._do_paste, None)
        self.btn_cancel = add_btn("✕ Cancel", "#7f8c8d", "#95a5a6", self.on_cancel, "C")
        self.btn_checkpoint = add_btn("📸 Check", "#9b59b6", "#8e44ad", self._do_checkpoint, "P")
        self.btn_loading = add_btn("⏳ Load", "#34495e", "#2c3e50", self._do_loading_check, "L")
        self.btn_excel = add_btn("📊 Excel", "#1e8449", "#196f3d", self._do_excel, "X")
        self.btn_date = add_btn("📅 Date", "#d35400", "#e67e22", self._do_date, "D")

        self.is_paused = False

    def set_paused(self, paused):
        self.is_paused = paused
        if paused:
            self.label.configure(text="⏸ PAUSED", text_color="#f39c12")
            self.btn_pause.configure(text="▶ Resume", fg_color="#27ae60", hover_color="#2ecc71")
        else:
            self.label.configure(text="● REC", text_color="#e74c3c")
            self.btn_pause.configure(text="⏸ Pause", fg_color="#f39c12", hover_color="#e67e22")

        # ── Global Keyboard Shortcuts ──
        from pynput import keyboard as kb
        self._alt_held = False
        self._kb_listener = kb.Listener(on_press=self._on_key_press, on_release=self._on_key_release)
        self._kb_listener.daemon = True
        self._kb_listener.start()

    def destroy(self):
        if hasattr(self, '_kb_listener') and self._kb_listener:
            try:
                self._kb_listener.stop()
            except Exception:
                pass
        super().destroy()

    def _on_key_press(self, key):
        from pynput import keyboard as kb
        if key in (kb.Key.alt_l, kb.Key.alt_r):
            self._alt_held = True

    def _on_key_release(self, key):
        from pynput import keyboard as kb
        if key in (kb.Key.alt_l, kb.Key.alt_r):
            self._alt_held = False
            return

        try:
            k = key.char.lower() if hasattr(key, 'char') and key.char else None
        except Exception:
            k = None

        if self._alt_held and k:
            if k == 'h':
                self.after(0, self._toggle_pause)
            elif k == 's':
                self.after(0, self.on_stop)
            elif k == 'c':
                self.after(0, self.on_cancel)
            elif k == 'p':
                self.after(0, self._do_checkpoint)
            elif k == 'l':
                self.after(0, self._do_loading_check)
            elif k == 'x':
                self.after(0, self._do_excel)

    def _start_move(self, event):
        self.x = event.x
        self.y = event.y

    def _do_move(self, event):
        deltax = event.x - self.x
        deltay = event.y - self.y
        x = self.winfo_x() + deltax
        y = self.winfo_y() + deltay
        self.geometry(f"+{x}+{y}")

    def _do_checkpoint(self):
        if self.on_checkpoint:
            self.on_checkpoint()

    def _do_loading_check(self):
        if self.on_loading_check:
            self.on_loading_check()

    def _do_excel(self):
        if self.on_excel:
            self.on_excel()

    def _do_date(self):
        if self.on_date:
            self.on_date()

    def _do_copy(self):
        if self.on_copy:
            self.on_copy()

    def _do_paste(self):
        if self.on_paste:
            self.on_paste()

    def _toggle_pause(self):
        if not self.is_paused:
            self.is_paused = True
            self.btn_pause.configure(text="▶ Resume", fg_color="#2ecc71", hover_color="#27ae60")
            self.label.configure(text="⏸ PAUSED", text_color="#f39c12")
            self.frame.configure(border_color="#f39c12")
            self.on_pause()
        else:
            self.is_paused = False
            self.btn_pause.configure(text="⏸ Pause", fg_color="#f39c12", hover_color="#e67e22")
            self.label.configure(text="● REC", text_color="#e74c3c")
            self.frame.configure(border_color="#e74c3c")
            self.on_resume()


class PointPicker(tk.Toplevel):
    """Transparent overlay that returns coordinates of a single click."""
    def __init__(self, callback):
        super().__init__()
        self.callback = callback
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.3)
        self.config(bg="black", cursor="crosshair")
        
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{sw}x{sh}+0+0")
        
        self.canvas = tk.Canvas(self, bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        
        # Guide text
        self.canvas.create_text(sw//2, sh//2, text="Click ANYWHERE to pick coordinates\n(Esc to Cancel)", 
                                 fill="white", font=("Helvetica", 20, "bold"), justify="center")
        
        self.canvas.bind("<Button-1>", self._on_click)
        self.bind("<Escape>", lambda e: self.destroy())

    def _on_click(self, event):
        # use root coordinates for absolute screen position
        self.callback(event.x_root, event.y_root)
        self.destroy()


class VisualHighlighter(tk.Toplevel):
    """
    'Hào Quang Robot' - Glows a box over the target element. 
    Non-blocking, self-destructs after a short duration.
    """
    def __init__(self, x, y, w, h, color="#2ecc71", duration_ms=600):
        super().__init__()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-transparentcolor", "white")
        self.config(bg="white")
        
        # Buffer around the element
        pad = 4
        self.geometry(f"{w+pad*2}x{h+pad*2}+{x-pad}+{y-pad}")
        
        self.canvas = tk.Canvas(self, width=w+pad*2, height=h+pad*2, 
                                bg="white", highlightthickness=0)
        self.canvas.pack()
        
        # Draw the glow rectangle
        self.rect = self.canvas.create_rectangle(
            2, 2, w+pad, h+pad, 
            outline=color, width=4
        )
        
        self._fade_count = 0
        self._animate_glow(color, duration_ms)

    def _animate_glow(self, color, remaining):
        if remaining <= 0:
            self.destroy()
            return
            
        self._fade_count += 1
        # Pulsing effect
        w = 4 + (2 if self._fade_count % 2 == 0 else -1)
        self.canvas.itemconfig(self.rect, width=w)
        
        self.after(100, lambda: self._animate_glow(color, remaining - 100))
