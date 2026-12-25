"""The launcher's window (Tk). One window whose page changes: question, progress, running."""
import contextlib, os, queue, threading, tkinter as tk, webbrowser
from tkinter import filedialog, ttk

from .. import NAME, net
from ..paths import ROOT
from . import Ask, Ui, theme, tools

WIDTH = 540                             # of the page, at 96 dpi


@contextlib.contextmanager
def quiet_stderr():
    """the font library of the private Python prints warnings about configuration files newer than itself"""
    if os.name == 'nt':
        yield
        return
    keep, null = os.dup(2), os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(null, 2)
        yield
    finally:
        os.dup2(keep, 2)
        os.close(keep)
        os.close(null)


class TkUi(Ui):
    name = 'tk'

    def __init__(self, host):
        super().__init__(host)
        if host.windows:
            import ctypes
            with contextlib.suppress(OSError, AttributeError):
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            with contextlib.suppress(OSError, AttributeError):
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('SimMEIOU.2000')
        self.dark = theme.is_dark(host)
        self.c = theme.DARK if self.dark else theme.LIGHT
        with quiet_stderr():
            self.root = r = tk.Tk(className='SimMEIOU-2000')
            r.withdraw()
            r.title(NAME)
            self.scale = min(4, max(1, float(r.tk.call('tk', 'scaling')) * 72 / 96))
            self.family = 'Segoe UI' if host.windows else 'sans-serif'
            self.mono = 'Consolas' if host.windows else 'monospace'
            self.icons = [tk.PhotoImage(file=str(ROOT / 'launcher' / 'assets' / f'icon-{n}.png')) for n in (256, 48, 32, 16)]
            r.iconphoto(True, *self.icons)
            self.style()
            self.frame()
            r.update_idletasks()
        self.closing = None                 # what a click on the window's X does on this page
        self.ended = False                  # told to end by a signal
        r.protocol('WM_DELETE_WINDOW', lambda: self.closing and self.closing())
        self.log = None

    # ---- look
    def px(self, n):
        return round(n * self.scale)

    def font(self, size, weight='normal', mono=False):
        return (self.mono if mono else self.family, -self.px(size), weight)

    def style(self):
        c, s = self.c, ttk.Style(self.root)
        s.theme_use('clam')
        self.root.configure(bg=c['bg'])
        s.configure('.', background=c['bg'], foreground=c['text'], font=self.font(14), bordercolor=c['line'], focuscolor=c['accent'])
        pad = (self.px(14), self.px(7))
        for name, bg, fg, over in (('TButton', c['button'], c['text'], c['button_hover']), ('Main.TButton', c['accent'], c['on_accent'], c['hover'])):
            s.configure(name, background=bg, foreground=fg, padding=pad, relief='flat', borderwidth=1, bordercolor=bg, lightcolor=bg, darkcolor=bg,
                        font=self.font(14, 'bold' if name[0] == 'M' else 'normal'))
            s.map(name, background=[('pressed', bg), ('active', over)], bordercolor=[('focus', c['text']), ('active', over)],
                  lightcolor=[('active', over)], darkcolor=[('active', over)], foreground=[('disabled', c['soft'])])
        s.configure('TCheckbutton', indicatorbackground=c['panel'], indicatorforeground=c['accent'], foreground=c['soft'], indicatorsize=self.px(14),
                    indicatormargin=(0, 0, self.px(8), 0))
        s.map('TCheckbutton', background=[('active', c['bg'])], indicatorbackground=[('selected', c['panel'])])
        s.configure('TProgressbar', background=c['accent'], troughcolor=c['panel'], bordercolor=c['line'], lightcolor=c['accent'], darkcolor=c['accent'],
                    thickness=self.px(8))
        s.configure('TScrollbar', background=c['button'], troughcolor=c['panel'], bordercolor=c['line'], arrowcolor=c['soft'], lightcolor=c['button'],
                    darkcolor=c['button'], arrowsize=self.px(13))
        s.map('TScrollbar', background=[('active', c['button_hover']), ('disabled', c['panel'])])

    def frame(self):
        c, r = self.c, self.root
        head = tk.Frame(r, bg=c['panel'])
        head.pack(fill='x')
        self.logo = tk.PhotoImage(file=str(ROOT / 'launcher' / 'assets' / f'icon-{min((32, 48, 64, 96, 128), key=lambda n: abs(n - self.px(32)))}.png'))
        tk.Label(head, image=self.logo, bg=c['panel']).pack(side='left', padx=(self.px(24), self.px(12)), pady=self.px(12))
        tk.Label(head, text=NAME, bg=c['panel'], fg=c['text'], font=self.font(17, 'bold')).pack(side='left')
        tk.Frame(r, bg=c['line'], height=1).pack(fill='x')
        self.body = None

    def page(self, headline, icon='', closing=None):
        """an empty page; the window appears with the first one"""
        if self.body:
            self.body.destroy()
        self.closing = closing
        self.body = b = tk.Frame(self.root, bg=self.c['bg'])
        b.pack(fill='both', expand=True, padx=self.px(24), pady=self.px(20))
        tk.Frame(b, bg=self.c['bg'], width=self.px(WIDTH), height=0).pack()             # keeps the width the same on every page
        top = tk.Frame(b, bg=self.c['bg'])
        top.pack(fill='x', anchor='w')
        if icon in ('warn', 'error', 'ok'):
            n = self.px(24)
            mark = tk.Canvas(top, width=n, height=n, bg=self.c['bg'], highlightthickness=0)
            if icon == 'ok':
                mark.create_oval(n * .25, n * .25, n * .75, n * .75, fill=self.c['ok'], width=0)
            else:
                mark.create_oval(1, 1, n - 2, n - 2, fill=self.c[icon], width=0)
                mark.create_rectangle(n * .45, n * .22, n * .55, n * .58, fill=self.c['bg'], width=0)
                mark.create_rectangle(n * .45, n * .68, n * .55, n * .78, fill=self.c['bg'], width=0)
            mark.pack(side='left', anchor='n', padx=(0, self.px(10)), pady=(self.px(2), 0))
        self.text(top, headline, size=20, weight='bold', width=WIDTH - 40).pack(side='left', anchor='w')
        return b

    def text(self, parent, text, size=14, weight='normal', soft=False, width=WIDTH):
        return tk.Label(parent, text=text, bg=self.c['bg'], fg=self.c['soft' if soft else 'text'], font=self.font(size, weight), justify='left',
                        anchor='w', wraplength=self.px(width))

    def link(self, parent, text, command):
        w = self.text(parent, text)
        w.configure(fg=self.c['accent'], cursor='hand2', font=(self.family, -self.px(14), 'underline'))
        w.bind('<Button-1>', lambda e: command())
        return w

    def buttons(self, parent, items):
        """a row on the right; the first one is the suggested one and gets the focus"""
        row = tk.Frame(parent, bg=self.c['bg'])
        row.pack(fill='x', side='bottom', pady=(self.px(22), 0))
        out = []
        for n, (label, command) in enumerate(reversed(items)):
            first = n == len(items) - 1
            b = ttk.Button(row, text=label, command=command, style='Main.TButton' if first else 'TButton')
            b.pack(side='right', padx=(self.px(8) if not first else 0, 0))
            b.bind('<Return>', lambda e, b=b: b.invoke())
            out.append(b)
        for b in reversed(out):             # the tab key goes from left to right
            b.lift()
        out[-1].focus_set()
        return row

    def box(self, parent, text, height=None, expand=False):
        """monospaced text that can be selected and copied"""
        c = self.c
        f = tk.Frame(parent, bg=c['line'], padx=1, pady=1)
        lines = text.splitlines() or ['']
        long = sum(1 + len(s) // 66 for s in lines)
        height = height or min(12, long)
        t = tk.Text(f, height=height, width=10, wrap='char' if long < 8 else 'none', bg=c['panel'], fg=c['text'], font=self.font(12, mono=True), relief='flat',
                    highlightthickness=0, padx=self.px(10), pady=self.px(8), selectbackground=c['accent'], selectforeground=c['on_accent'],
                    insertwidth=0)
        if long > height or expand:
            bar = ttk.Scrollbar(f, command=t.yview)
            bar.pack(side='right', fill='y')
            t.configure(yscrollcommand=bar.set)
        t.pack(fill='both', expand=True)
        self.fill(t, text)
        return f, t

    def fill(self, t, text):
        t.configure(state='normal')
        t.delete('1.0', 'end')
        t.insert('1.0', text)
        t.see('end' if text.count('\n') > 10 else '1.0')
        t.configure(state='disabled')

    def show(self):
        r = self.root
        r.update_idletasks()
        w, h = r.winfo_reqwidth(), r.winfo_reqheight()
        if r.state() == 'withdrawn':
            r.geometry(f'{w}x{h}+{(r.winfo_screenwidth() - w) // 2}+{(r.winfo_screenheight() - h) * 2 // 5}')
            r.resizable(False, False)
            r.deiconify()
            r.lift()
            r.focus_force()
            self.dark_title()
        else:
            r.geometry(f'{w}x{h}')

    def dark_title(self):
        if self.h.windows and self.dark:
            import ctypes
            self.root.update_idletasks()
            on = ctypes.c_int(1)
            with contextlib.suppress(OSError, AttributeError):
                ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(ctypes.windll.user32.GetParent(self.root.winfo_id())), 20, ctypes.byref(on), 4)

    # ---- waiting
    def wait(self, done, every=60):
        """keeps the window alive until done() is true"""
        go = tk.BooleanVar(self.root)

        def tick():
            if self.ended or done():
                go.set(True)
            else:
                self.root.after(every, tick)
        tick()
        if not go.get():
            self.root.wait_variable(go)
        if self.ended:
            raise KeyboardInterrupt

    def signal(self, *_):
        self.ended = True

    def copy(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

    # ---- questions
    def ask(self, q, watch=None):
        answer = []
        last = q.buttons[-1][0]
        b = self.page(q.headline, q.icon, lambda: answer.append(last))
        items = [(label, lambda a=a: answer.append(a)) for a, label in q.buttons]
        row = self.buttons(b, items)
        if q.copy:
            details = f'{NAME}\n{q.headline}\n{q.text}\n\n{q.detail}\n'
            ttk.Button(row, text='Copy details', command=lambda: self.copy(details)).pack(side='left')
        checked = tk.BooleanVar(self.root)
        if q.check:
            ttk.Checkbutton(b, text=q.check, variable=checked).pack(side='bottom', anchor='w', pady=(self.px(16), 0))
        self.text(b, q.text).pack(anchor='w', pady=(self.px(10), 0))
        if q.detail:
            self.box(b, q.detail)[0].pack(fill='both', expand=True, pady=(self.px(10), 0))
        self.root.bind('<Escape>', lambda e: answer.append(last))
        self.show()
        try:
            self.wait(lambda: answer or watch and not watch())
        finally:
            self.root.unbind('<Escape>')
        return (answer[0] if answer else ''), checked.get()

    def pick(self, title, kind, start=''):
        exe = None if self.h.windows else tools.tool(self.h)            # the desktop's own dialog instead of Tk's old one
        if exe:
            return self.background(lambda: self.h.run(tools.pick_command(exe, title, kind, start)), lambda r: r[1].strip().splitlines()[-1] if r[0] == 0 and r[1].strip() else '')
        if kind == 'folder':
            p = filedialog.askdirectory(parent=self.root, title=title, initialdir=start or None, mustexist=True)
        else:
            types = [('Europa Universalis IV', 'eu4.exe' if self.h.windows else 'eu4 eu4.exe'), ('All files', '*')]
            p = filedialog.askopenfilename(parent=self.root, title=title, initialdir=start or None, filetypes=types)
        return os.path.normpath(p) if p else ''

    # ---- work
    def background(self, job, then=lambda r: r):
        out = queue.Queue()

        def run():
            try:
                out.put((job(), None))
            except BaseException as e:
                out.put((None, e))
        threading.Thread(target=run, daemon=True).start()
        self.wait(lambda: not out.empty())
        result, error = out.get()
        if error:
            raise error
        return then(result)

    def work(self, headline, job, cancel=True):
        stop, news = threading.Event(), {'text': '', 'part': None}
        b = self.page(headline, closing=stop.set if cancel else None)
        bar = ttk.Progressbar(b, mode='indeterminate')
        line = self.text(b, ' ', soft=True)
        if cancel:
            self.buttons(b, [('Cancel', stop.set)])
        bar.pack(fill='x', pady=(self.px(20), self.px(8)))
        line.pack(anchor='w')
        bar.start(15)
        self.show()

        def report(text, part=None):
            if stop.is_set():
                raise net.Cancelled
            news.update(text=text or news['text'], part=part)

        def tick():
            if not bar.winfo_exists():
                return
            if line['text'] != news['text']:
                line['text'] = news['text']
            if news['part'] is None:
                if str(bar['mode']) != 'indeterminate':
                    bar.configure(mode='indeterminate')
                    bar.start(15)
            else:
                if str(bar['mode']) != 'determinate':
                    bar.stop()
                    bar.configure(mode='determinate')
                bar['value'] = news['part'] * 100
            self.root.after(80, tick)
        tick()
        return self.background(lambda: job(report))

    # ---- running
    def run(self, app):
        while True:
            a = self.running(app)
            if a == 'dead':
                if not app.crashed():
                    return 1
            elif app.may_quit():
                return 0

    def running(self, app):
        answer, state = [], {'busy': None}
        b = self.page(f'{NAME} is running', 'ok', lambda: answer.append('quit'))
        self.buttons(b, [('Open', lambda: app.show(app.service.url)), ('Show log', lambda: self.show_log(app)), ('Quit', lambda: answer.append('quit'))])
        self.link(b, app.service.url, lambda: app.show(app.service.url)).pack(anchor='w', pady=(self.px(10), 0))
        line = self.text(b, 'No simulations at the moment.')
        line.pack(anchor='w', pady=(self.px(10), 0))
        self.text(b, 'This window keeps it running. You can minimise it; closing it ends the program.', soft=True).pack(anchor='w', pady=(self.px(6), 0))
        news = tk.Frame(b, bg=self.c['bg'])
        news.pack(fill='x')
        self.show()

        def poll():
            while not answer and app.service.alive():
                state['busy'] = app.service.busy()
                threading.Event().wait(2)
        threading.Thread(target=poll, daemon=True).start()

        def done():
            n, m = state['busy'] or (0, 0)
            text = f'{n} running, {m} waiting' if n + m else 'No simulations at the moment.'
            if line['text'] != text:
                line['text'] = text
            if app.news and not news.winfo_children():
                self.text(news, f'Version {app.news[0]} is available.').pack(side='left', pady=(self.px(14), 0))
                self.link(news, 'Open its page', lambda: webbrowser.open(app.news[1])).pack(side='left', padx=self.px(8), pady=(self.px(14), 0))
                self.show()
            return answer or not app.service.alive()
        self.wait(done, 250)
        return answer[0] if answer else 'dead'

    def show_log(self, app):
        if self.log and self.log.winfo_exists():
            return self.log.lift()
        self.log = w = tk.Toplevel(self.root, bg=self.c['bg'])
        w.title(f'{NAME}: log')
        w.geometry(f'{self.px(860)}x{self.px(480)}')
        row = tk.Frame(w, bg=self.c['bg'])
        row.pack(side='bottom', fill='x', padx=self.px(16), pady=self.px(12))
        ttk.Button(row, text='Close', command=w.destroy).pack(side='right')
        ttk.Button(row, text='Copy', command=lambda: self.copy(app.service.tail())).pack(side='left')
        self.text(row, str(app.service.log), size=12, soft=True, width=560).pack(side='left', padx=self.px(12))
        f, t = self.box(w, '', 10, True)
        f.pack(fill='both', expand=True, padx=self.px(16), pady=(self.px(16), 0))
        seen = ['']

        def tick():
            if w.winfo_exists():
                text = app.service.tail()
                if text != seen[0] and not t.tag_ranges('sel'):
                    seen[0] = text
                    self.fill(t, text)
                    t.see('end')
                w.after(1000, tick)
        tick()

    def close(self):
        with contextlib.suppress(tk.TclError):
            self.root.destroy()


make = TkUi
