"""Windows desktop prototype. Start paused; capture is always opt-in."""
import sys
if sys.platform != 'win32':
    raise SystemExit('This prototype requires Windows 10/11.')
import ctypes as C
from ctypes import wintypes as W
import queue, threading, time, json, os
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox

U = C.windll.user32
try:
    U.SetProcessDpiAwarenessContext(C.c_void_p(-4))
except AttributeError:
    C.windll.shcore.SetProcessDpiAwareness(2)
U.GetAncestor.argtypes = [W.HWND, W.UINT]
U.GetAncestor.restype = W.HWND
U.GetWindowLongW.argtypes = [W.HWND, C.c_int]
U.GetWindowLongW.restype = C.c_long
U.SetWindowLongW.argtypes = [W.HWND, C.c_int, C.c_long]
U.SetWindowLongW.restype = C.c_long
U.SetWindowPos.argtypes = [W.HWND, W.HWND, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT]
U.GetCursorPos.argtypes = [C.POINTER(W.POINT)]
U.RegisterHotKey.argtypes = [W.HWND, C.c_int, W.UINT, W.UINT]
U.PeekMessageW.argtypes = [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT]

BG = '#f8f8f6'
INK = '#202124'
KEY = '#fe01fe'
COLORS = {'spelling': '#e53942', 'grammar': '#3478f6'}
CONFIG = Path(os.getenv('LOCALAPPDATA', str(Path.home()))) / 'SpellChecker' / 'settings.json'


def hotkeys(events, stop):
    # Ctrl+Alt+S: scan, P: pause/live, O: panel. No keyboard hook or keystroke logging.
    registered = []
    for ident, key, action in [(1, 'S', 'scan'), (2, 'P', 'toggle'), (3, 'O', 'panel')]:
        if U.RegisterHotKey(None, ident, 0x4003, ord(key)):
            registered.append(ident)
        else:
            events.put(('warning', 'Could not register Ctrl+Alt+' + key))
    msg = W.MSG()
    try:
        while not stop.is_set():
            while U.PeekMessageW(C.byref(msg), None, 0x312, 0x312, 1):
                action = {1:'scan', 2:'toggle', 3:'panel'}.get(msg.wParam)
                if action:
                    events.put((action, None))
            stop.wait(.04)
    finally:
        for ident in registered:
            U.UnregisterHotKey(None, ident)


def worker(jobs, events):
    engine = None
    try:
        while True:
            job = jobs.get()
            if job is None:
                return
            try:
                if engine is None:
                    from engine import Engine
                    engine = Engine()
                ident, cursor, ignored, force, region = job
                data = engine.scan(cursor, ignored, force, region)
                events.put(('result', (ident, data)))
            except Exception as e:
                events.put(('error', (job[0], str(e))))
    finally:
        if engine:
            engine.close()


class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title('Spell Checker · Controls')
        self.root.geometry('540x580')
        self.root.minsize(500, 535)
        self.root.configure(bg=BG)
        self.root.protocol('WM_DELETE_WINDOW', self.quit)
        self.events, self.jobs = queue.Queue(), queue.Queue()
        self.stop = threading.Event()
        self.live, self.busy, self.panel = False, False, True
        self.next_at = 0
        self.generation = 0
        self.latest = []
        self.scan_completed = False
        self.region = None
        self.picker = None
        self.copied_until = 0
        self.scope = tk.StringVar(value='Whole monitor')
        self.warning = ''
        self.ignored = []
        self.interval = tk.StringVar(value='3')
        self.status = tk.StringVar(value='Paused · nothing is being captured')
        self.count = tk.StringVar(value='No scan yet')
        self.labels = tk.BooleanVar(value=True)
        try:
            settings = json.loads(CONFIG.read_text(encoding='utf8'))
            self.ignored = [str(x) for x in settings.get('ignored', [])]
            self.interval.set(str(settings.get('interval', 3)))
        except (OSError, ValueError, TypeError):
            pass
        self.build_panel()
        self.build_widget()
        self.hide_panel()
        self.overlay = tk.Toplevel(self.root)
        self.overlay.withdraw()
        self.overlay.overrideredirect(True)
        self.overlay.configure(bg=KEY)
        self.overlay.attributes('-topmost', True)
        self.overlay.attributes('-transparentcolor', KEY)
        self.canvas = tk.Canvas(self.overlay, bg=KEY, highlightthickness=0, borderwidth=0)
        self.canvas.pack(fill='both', expand=True)
        # Only the opaque pixels on this second window receive mouse events.
        # The outlines stay on the original, entirely click-through window.
        self.chips = tk.Toplevel(self.root)
        self.chips.withdraw()
        self.chips.overrideredirect(True)
        self.chips.attributes('-topmost', True, '-transparentcolor', KEY)
        self.chip_canvas = tk.Canvas(self.chips, bg=KEY, highlightthickness=0, borderwidth=0, cursor='hand2')
        self.chip_canvas.pack(fill='both', expand=True)
        threading.Thread(target=worker, args=(self.jobs, self.events), daemon=True).start()
        threading.Thread(target=hotkeys, args=(self.events, self.stop), daemon=True).start()
        self.root.after(60, self.poll)

    def build_widget(self):
        self.widget = tk.Toplevel(self.root)
        self.widget.overrideredirect(True)
        self.widget.attributes('-topmost', True)
        self.widget.configure(bg=KEY)
        self.widget.attributes('-transparentcolor', KEY)
        width, height = 286, 40
        self.widget.geometry(f'{width}x{height}+{max(0,(self.root.winfo_screenwidth()-width)//2)}+{max(0,self.root.winfo_screenheight()-96)}')
        c = tk.Canvas(self.widget, bg=KEY, highlightthickness=0, width=width, height=height)
        c.pack(fill='both', expand=True)
        surface = '#211f27'
        def capsule(left, top, right, bottom, fill, tag):
            radius = (bottom - top) / 2
            c.create_line(left+radius, (top+bottom)/2, right-radius, (top+bottom)/2,
                          width=2*radius, capstyle='round', fill=fill, tags=tag)
        capsule(0, 0, width, height, '#524d5d', 'drag')
        capsule(1, 1, width-1, height-1, surface, 'drag')
        self.dot = c.create_oval(13, 16, 21, 24, fill='#aaa4b2', outline='', tags='drag')
        font = ('Segoe UI', -13, 'bold')
        self.pill_text = c.create_text(30,20,text='Paused',fill='#f7f4fa',anchor='w',font=font,tags='drag')
        capsule(109, 5, 168, 35, '#dac7ff', 'toggle')
        self.toggle_text = c.create_text(138,20,text='Start',fill='#22192c',font=font,tags='toggle')
        c.create_rectangle(171,4,209,36,fill=surface,outline='',tags='scan')
        c.create_text(190,20,text='Scan',fill='#efeaf5',font=font,tags='scan')
        c.create_line(211,12,211,28,fill='#504b58')
        c.create_rectangle(213,4,254,36,fill=surface,outline='',tags='area')
        c.create_text(233,20,text='Area',fill='#efeaf5',font=font,tags='area')
        c.create_rectangle(255,7,281,33,fill=surface,outline='',tags='settings')
        for x in (261, 266, 271):
            c.create_oval(x-1,19,x+1,21,fill='#e8e2ee',outline='',tags='settings')
        for tag, action in [('toggle', self.toggle), ('scan', lambda: self.scan(True)), ('area', self.select_area), ('settings', self.show_panel)]:
            c.tag_bind(tag,'<Button-1>',lambda event,fn=action: fn())
            c.tag_bind(tag,'<Enter>',lambda event: c.configure(cursor='hand2'))
            c.tag_bind(tag,'<Leave>',lambda event: c.configure(cursor=''))
        def down(e): self.drag=(e.x_root-self.widget.winfo_x(),e.y_root-self.widget.winfo_y())
        def move(e):
            if hasattr(self,'drag'):
                x,y=e.x_root-self.drag[0],e.y_root-self.drag[1]
                self.widget.geometry(f'+{max(0,x)}+{max(0,y)}')
        c.tag_bind('drag','<ButtonPress-1>',down)
        c.tag_bind('drag','<B1-Motion>',move)
        self.pill_canvas=c
        self.widget.update_idletasks()
        try:
            U.SetWindowDisplayAffinity.argtypes = [W.HWND, W.DWORD]
            self.widget_excluded = bool(U.SetWindowDisplayAffinity(U.GetAncestor(self.widget.winfo_id(),2),0x11))
        except (AttributeError,OSError):
            self.widget_excluded = False
        self.widget.protocol('WM_DELETE_WINDOW',self.quit)
        self.root.after(100,self.update_widget)

    def toggle(self):
        if self.live or self.busy or self.overlay.state() != 'withdrawn': self.pause()
        else: self.start()

    def update_widget(self):
        marked = self.overlay.state() != 'withdrawn'
        label = 'Live' if self.live else 'Paused'
        if self.scan_completed and not self.latest:
            label = 'No issues'
        elif marked:
            count = len(self.latest)
            label = f'{count} issue' if count == 1 else f'{count} issues'
        if self.busy:
            label = 'Scanning'
        if time.monotonic() < self.copied_until:
            label = 'Copied'
        action = 'Pause' if self.live or self.busy else ('Clear' if marked else 'Start')
        self.pill_canvas.itemconfigure(self.pill_text,text=label)
        self.pill_canvas.itemconfigure(self.toggle_text,text=action)
        self.pill_canvas.itemconfigure(self.dot,fill='#baedcb' if self.live or self.busy else '#aaa4b2')
        self.root.after(150,self.update_widget)

    def build_panel(self):
        f = ttk.Frame(self.root, padding=20)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text='Spell Checker', font=('Segoe UI', 24, 'bold')).pack(anchor='w')
        ttk.Label(f, textvariable=self.status, wraplength=430).pack(anchor='w',pady=(2,6))
        row = ttk.Frame(f); row.pack(fill='x', pady=12)
        ttk.Button(row, text='Scan now', command=lambda: self.scan(True)).pack(side='left', padx=(0, 6))
        ttk.Button(row, text='Start live', command=self.start).pack(side='left', padx=6)
        ttk.Button(row, text='Pause / clear', command=self.pause).pack(side='left', padx=6)
        area = ttk.Frame(f); area.pack(fill='x', pady=(0,8))
        ttk.Label(area, textvariable=self.scope).pack(side='left', padx=(0,8))
        ttk.Button(area, text='Select area', command=self.select_area).pack(side='left')
        ttk.Button(area, text='Use whole monitor', command=self.reset_area).pack(side='left', padx=6)
        opts = ttk.Frame(f); opts.pack(fill='x')
        ttk.Label(opts, text='Scan interval (seconds)').pack(side='left')
        ttk.Combobox(opts, textvariable=self.interval, values=('1','2','3','5','10'), state='readonly', width=4).pack(side='left', padx=8)
        ttk.Checkbutton(opts, text='Show suggestions', variable=self.labels).pack(side='left')
        ttk.Label(f, text='Ctrl+Alt+S  Scan   ·   Ctrl+Alt+P  Pause/live\nCtrl+Alt+O  Open controls / clear marks', wraplength=430).pack(anchor='w', pady=10)
        ttk.Label(f, textvariable=self.count, font=('Segoe UI', 10, 'bold')).pack(anchor='w')
        self.listbox = tk.Listbox(f, height=7, font=('Segoe UI', 10), selectmode='browse',
                                  background='#faf8fd',foreground=INK,selectbackground='#dac7ff',
                                  selectforeground=INK,relief='flat',highlightthickness=1,highlightbackground='#cbc5d2')
        self.listbox.pack(fill='both', expand=True, pady=(4, 4))
        actions = ttk.Frame(f); actions.pack(fill='x')
        ttk.Button(actions, text='Copy suggestion', command=self.copy_selected).pack(side='left')
        ttk.Button(actions, text='Ignore selected spelling / brand name', command=self.ignore).pack(side='left', padx=6)
        ttk.Label(f, text='Personal dictionary · names and words (comma separated):').pack(anchor='w', pady=(8, 0))
        self.words = tk.StringVar(value=', '.join(self.ignored))
        ttk.Entry(f, textvariable=self.words).pack(fill='x')
        row = ttk.Frame(f); row.pack(fill='x', pady=(8,0))
        ttk.Button(row, text='Save dictionary', command=self.save).pack(side='left')
        ttk.Button(row, text='Quit', command=self.quit).pack(side='right')

    def save(self):
        self.ignored = list(dict.fromkeys(s.strip() for s in self.words.get().split(',') if s.strip()))
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            CONFIG.write_text(json.dumps({'ignored': self.ignored, 'interval': self.interval.get()}, indent=2), encoding='utf8')
        except OSError as e:
            messagebox.showerror('Settings', str(e))

    def ignore(self):
        selected = self.listbox.curselection()
        if selected and self.latest[selected[0]].kind == 'spelling':
            word = self.latest[selected[0]].text
            self.words.set(', '.join([self.words.get(), word]).strip(', '))
            self.save()

    def copy_suggestion(self, issue):
        if not issue.suggestion or issue.suggestion == '(remove)':
            self.status.set('This issue has no replacement text to copy.')
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(issue.suggestion)
        except tk.TclError:
            self.status.set('Clipboard busy. Try copying again.')
            return
        self.copied_until = time.monotonic() + 1.4
        self.status.set('Suggestion copied')

    def copy_selected(self):
        selected = self.listbox.curselection()
        if selected:
            self.copy_suggestion(self.latest[selected[0]])

    def reset_area(self):
        self.pause()
        self.region = None
        self.scope.set('Whole monitor')

    def select_area(self):
        if self.picker is not None:
            return
        was_panel = self.panel
        self.pause()
        self.hide_panel()
        self.widget.withdraw()
        left, top, width, height = (U.GetSystemMetrics(i) for i in (76,77,78,79))
        picker = self.picker = tk.Toplevel(self.root)
        picker.overrideredirect(True)
        picker.attributes('-topmost', True, '-alpha', .38)
        canvas = tk.Canvas(picker, bg='#14121a', cursor='crosshair', highlightthickness=0)
        canvas.pack(fill='both', expand=True)
        picker.geometry(f'{width}x{height}+0+0')
        picker.update_idletasks()
        U.SetWindowPos(U.GetAncestor(picker.winfo_id(), 2), C.c_void_p(-1), left, top, width, height, 0x0040)
        p = W.POINT(); U.GetCursorPos(C.byref(p))
        canvas.create_text(max(5,min(width-280,p.x-left)),max(5,p.y-top-40),
                           text='Drag around your text  ·  Esc to cancel',anchor='nw',fill='white',font=('Segoe UI',12,'bold'))
        start = []
        box = canvas.create_rectangle(0,0,0,0, outline='#ffffff', width=3)
        def press(event):
            start[:] = [event.x, event.y]
            canvas.coords(box, *start, *start)
        def move(event):
            if start:
                canvas.coords(box, *start, event.x, event.y)
        def finish(event=None):
            picker.destroy()
            self.picker = None
            self.widget.deiconify()
            if event is not None and start:
                x1, x2 = sorted((start[0], max(0,min(width,event.x))))
                y1, y2 = sorted((start[1], max(0,min(height,event.y))))
                if x2-x1 >= 12 and y2-y1 >= 12:
                    self.region = (left+x1, top+y1, x2-x1, y2-y1)
                    self.scope.set(f'Area: {x2-x1} × {y2-y1}')
                    # A previous scan may still be finishing after pause.
                    ident = self.generation
                    def scan_when_ready():
                        if ident != self.generation:
                            return
                        if self.busy:
                            self.root.after(60, scan_when_ready)
                        else:
                            self.scan(True)
                    scan_when_ready()
                    return
            if was_panel:
                self.show_panel()
        canvas.bind('<ButtonPress-1>', press)
        canvas.bind('<B1-Motion>', move)
        canvas.bind('<ButtonRelease-1>', finish)
        picker.bind('<Escape>', lambda event: finish())
        picker.protocol('WM_DELETE_WINDOW', finish)
        picker.grab_set()
        picker.focus_force()

    def hide_panel(self):
        self.panel = False
        self.root.withdraw()

    def show_panel(self):
        self.pause()
        self.panel = True
        self.root.deiconify()
        self.root.lift()

    def pause(self):
        self.live = False
        self.scan_completed = False
        self.generation += 1  # discard results from scans already running
        self.overlay.withdraw()
        self.chips.withdraw()
        self.status.set('Paused · no new captures')
        self.widget.deiconify()

    def start(self):
        self.save()
        self.live = True
        self.hide_panel()
        self.status.set('Live · ' + self.scope.get())
        self.next_at = 0

    def scan(self, force=False):
        if self.busy or self.picker is not None:
            return
        if self.panel:
            self.save()
            self.hide_panel()
        p = W.POINT(); U.GetCursorPos(C.byref(p))
        self.busy = True
        self.generation += 1
        ident = self.generation
        self.overlay.withdraw()
        self.chips.withdraw()
        if not self.widget_excluded: self.widget.withdraw()
        self.root.update_idletasks()
        # Give the compositor time to remove our overlay before capturing.
        def submit():
            if ident != self.generation:
                self.busy = False
                if self.picker is None: self.widget.deiconify()
                return
            try:
                C.windll.dwmapi.DwmFlush()
            except OSError:
                pass
            self.jobs.put((ident, (p.x, p.y), tuple(self.ignored), force, self.region))
        self.root.after(70, submit)

    def draw(self, monitor, issues):
        self.canvas.delete('all')
        chips = self.chip_canvas
        chips.delete('all')
        self.chips.withdraw()
        if not issues:
            self.overlay.withdraw()
            return
        w, h = monitor['width'], monitor['height']
        self.overlay.geometry(f'{w}x{h}+0+0')
        self.overlay.deiconify()
        self.overlay.update_idletasks()
        hwnd = U.GetAncestor(self.overlay.winfo_id(), 2)
        style = U.GetWindowLongW(hwnd, -20)
        U.SetWindowLongW(hwnd, -20, style | 0x20 | 0x08000000 | 0x80 | 0x80000)
        U.SetWindowPos(hwnd, C.c_void_p(-1), monitor['left'], monitor['top'], w, h, 0x0010 | 0x0040 | 0x0020)
        occupied = []
        for issue in issues:
            color = COLORS[issue.kind]
            for x, y, bw, bh in issue.boxes:
                self.canvas.create_rectangle(x-2, y-2, x+bw+2, y+bh+2, outline=color, width=2)
                self.canvas.create_line(x, y+bh+2, x+bw, y+bh+2, fill=color, width=2)
            if not self.labels.get() or not issue.suggestion or issue.suggestion == '(remove)':
                continue
            x,y,bw,bh = issue.boxes[-1]
            label = issue.suggestion.replace('\n',' ')[:75]
            lx, ly = max(0, min(x, w-170)), y+bh+8
            if ly+25 > h: ly = max(0,y-25)
            tag = f'copy{len(occupied)}'
            t = chips.create_text(lx+5, ly+3, anchor='nw', text=label, fill='white', font=('Segoe UI', 9, 'bold'), width=min(300, max(20,w-lx-10)), tags=tag)
            x1,y1,x2,y2 = chips.bbox(t)
            rect = (x1-5,y1-3,x2+5,y2+3)
            if any(rect[0]<b[2] and rect[2]>b[0] and rect[1]<b[3] and rect[3]>b[1] for b in occupied):
                chips.delete(t)
                continue
            occupied.append(rect)
            bg = chips.create_rectangle(*rect, fill=color, outline=color, tags=tag)
            chips.tag_lower(bg,t)
            chips.tag_bind(tag, '<Button-1>', lambda event, item=issue: self.copy_suggestion(item))
        if occupied:
            self.chips.geometry(f'{w}x{h}+0+0')
            self.chips.update_idletasks()
            hwnd = U.GetAncestor(self.chips.winfo_id(), 2)
            U.SetWindowLongW(hwnd, -20, (U.GetWindowLongW(hwnd, -20) | 0x08000000 | 0x80) & ~0x20)
            self.chips.deiconify()
            self.chips.update_idletasks()
            U.SetWindowPos(hwnd, C.c_void_p(-1), monitor['left'], monitor['top'], w, h, 0x0010 | 0x0040)

    def poll(self):
        try:
            while True:
                event, data = self.events.get_nowait()
                if self.picker is not None and event in ('scan','toggle','panel'):
                    continue
                if event == 'scan': self.scan(True)
                elif event == 'toggle':
                    if self.live or self.busy or self.overlay.state() != 'withdrawn': self.pause()
                    else: self.start()
                elif event == 'panel': self.show_panel()
                elif event == 'warning':
                    self.warning = data
                    self.status.set(data)
                elif event == 'error':
                    self.busy = False
                    if self.picker is None: self.widget.deiconify()
                    ident, error = data
                    if ident == self.generation:
                        self.show_panel()
                        self.status.set('Scan failed: ' + error)
                elif event == 'result':
                    self.busy = False
                    if self.picker is None: self.widget.deiconify()
                    ident, (monitor, issues, cached) = data
                    if ident != self.generation or self.panel:
                        continue
                    self.latest = issues
                    self.scan_completed = True
                    self.listbox.delete(0, 'end')
                    for issue in issues:
                        self.listbox.insert('end', f'{issue.kind.upper()}: {issue.text} → {issue.suggestion or issue.message}')
                    self.count.set(f'{len(issues)} possible issues · last scan' + (' (unchanged)' if cached else ''))
                    self.status.set('Live' if self.live else 'Manual scan complete · no further captures')
                    self.draw(monitor, issues)
                    self.widget.lift()
                    self.next_at = time.monotonic() + float(self.interval.get())
        except queue.Empty:
            pass
        if self.live and not self.panel and not self.busy and time.monotonic() >= self.next_at:
            self.scan()
        self.root.after(60, self.poll)

    def quit(self):
        self.stop.set()
        self.jobs.put(None)
        self.root.destroy()

if __name__ == '__main__':
    # Both launch folders share the desktop and hotkeys. A second scanner
    # would see the first one's correction labels as part of the design.
    kernel = C.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [C.c_void_p, W.BOOL, W.LPCWSTR]
    kernel.CreateMutexW.restype = W.HANDLE
    kernel.CloseHandle.argtypes = [W.HANDLE]
    instance = kernel.CreateMutexW(None, False, r'Local\SpellChecker.VisualProofreader')
    if not instance:
        raise C.WinError(C.get_last_error())
    already_running = C.get_last_error() == 183  # ERROR_ALREADY_EXISTS
    try:
        if already_running:
            messagebox.showinfo('Spell Checker', 'Spell Checker is already running. Use the floating widget.')
        else:
            App().root.mainloop()
    finally:
        kernel.CloseHandle(instance)
