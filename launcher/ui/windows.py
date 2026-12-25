"""Dialogs of Windows itself, through ctypes, for a git clone whose Python was installed without tkinter."""
import ctypes
from ctypes import wintypes as w

from . import Ui

HRESULT, LONG_PTR = ctypes.c_long, ctypes.c_ssize_t
CALLBACK = ctypes.WINFUNCTYPE(HRESULT, w.HWND, w.UINT, ctypes.c_size_t, LONG_PTR, LONG_PTR)
ICONS = {'warn': 0xFFFF, 'error': 0xFFFE, 'info': 0xFFFD}
USE_LINKS, CALLBACK_TIMER, CANCELLABLE, SIZE_TO_CONTENT = 0x10, 0x800, 0x8, 0x1000000
TDM_CLICK_BUTTON, TDN_TIMER = 0x400 + 102, 4
FIRST = 100


class Button(ctypes.Structure):
    _pack_ = 1
    _fields_ = [('id', ctypes.c_int), ('text', w.LPCWSTR)]


class Config(ctypes.Structure):
    _pack_ = 1
    _fields_ = [('size', w.UINT), ('parent', w.HWND), ('instance', w.HINSTANCE), ('flags', w.UINT), ('common', w.UINT), ('title', w.LPCWSTR),
                ('icon', ctypes.c_void_p), ('headline', w.LPCWSTR), ('content', w.LPCWSTR), ('n_buttons', w.UINT), ('buttons', ctypes.POINTER(Button)),
                ('default', ctypes.c_int), ('n_radio', w.UINT), ('radio', ctypes.c_void_p), ('default_radio', ctypes.c_int),
                ('check', w.LPCWSTR), ('expanded', w.LPCWSTR), ('expanded_label', w.LPCWSTR), ('collapsed_label', w.LPCWSTR),
                ('footer_icon', ctypes.c_void_p), ('footer', w.LPCWSTR), ('callback', CALLBACK), ('data', LONG_PTR), ('width', w.UINT)]


class OpenFile(ctypes.Structure):
    _fields_ = [('size', w.DWORD), ('owner', w.HWND), ('instance', w.HINSTANCE), ('filter', ctypes.c_void_p), ('custom', w.LPWSTR), ('n_custom', w.DWORD),
                ('index', w.DWORD), ('file', w.LPWSTR), ('n_file', w.DWORD), ('name', w.LPWSTR), ('n_name', w.DWORD), ('folder', w.LPCWSTR),
                ('title', w.LPCWSTR), ('flags', w.DWORD), ('offset', w.WORD), ('extension', w.WORD), ('default', w.LPCWSTR), ('data', LONG_PTR),
                ('hook', ctypes.c_void_p), ('template', w.LPCWSTR), ('reserved', ctypes.c_void_p), ('reserved2', w.DWORD), ('flags2', w.DWORD)]


class Browse(ctypes.Structure):
    _fields_ = [('owner', w.HWND), ('root', ctypes.c_void_p), ('name', w.LPWSTR), ('title', w.LPCWSTR), ('flags', w.UINT), ('callback', ctypes.c_void_p),
                ('data', LONG_PTR), ('image', ctypes.c_int)]


class WindowsUi(Ui):
    name = 'windows'

    def __init__(self, host):
        super().__init__(host)
        ctypes.OleDLL('ole32').CoInitialize(None)
        self.task_dialog = ctypes.OleDLL('comctl32').TaskDialogIndirect         # AttributeError without version 6: plain text then
        self.task_dialog.argtypes = [ctypes.POINTER(Config), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(w.BOOL)]
        self.send = ctypes.WinDLL('user32').SendMessageW
        self.send.argtypes = [w.HWND, w.UINT, ctypes.c_size_t, LONG_PTR]

    def ask(self, q, watch=None):
        from .. import NAME
        buttons = (Button * len(q.buttons))(*[Button(FIRST + n, label) for n, (_, label) in enumerate(q.buttons)])

        @CALLBACK
        def tick(hwnd, note, *_):
            if note == TDN_TIMER and watch and not watch():
                self.send(hwnd, TDM_CLICK_BUTTON, 2, 0)
            return 0
        c = Config(size=ctypes.sizeof(Config), flags=USE_LINKS | CANCELLABLE | SIZE_TO_CONTENT | CALLBACK_TIMER, title=NAME, icon=ICONS[q.icon],
                   headline=q.headline, content=q.text + (f'\n\n{q.detail[-3000:]}' if q.detail else ''), n_buttons=len(buttons), buttons=buttons,
                   default=FIRST, check=q.check or None, callback=tick)
        pressed, checked = ctypes.c_int(), w.BOOL()
        self.task_dialog(ctypes.byref(c), ctypes.byref(pressed), None, ctypes.byref(checked))
        if watch and not watch():
            return '', False
        n = pressed.value - FIRST
        return q.buttons[n if 0 <= n < len(q.buttons) else -1][0], bool(checked.value)

    def pick(self, title, kind, start=''):
        buf = ctypes.create_unicode_buffer(32768)
        if kind == 'folder':
            shell = ctypes.WinDLL('shell32')
            shell.SHBrowseForFolderW.restype = ctypes.c_void_p
            shell.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, w.LPWSTR]
            item = shell.SHBrowseForFolderW(ctypes.byref(Browse(name=ctypes.cast(ctypes.create_unicode_buffer(260), w.LPWSTR), title=title, flags=0x51)))
            if not item:
                return ''
            shell.SHGetPathFromIDListW(item, buf)
            ctypes.WinDLL('ole32').CoTaskMemFree(ctypes.c_void_p(item))
            return buf.value
        names = ctypes.create_unicode_buffer('Europa Universalis IV (eu4.exe)\0eu4.exe\0All files\0*.*\0\0')
        o = OpenFile(size=ctypes.sizeof(OpenFile), filter=ctypes.cast(names, ctypes.c_void_p), file=ctypes.cast(buf, w.LPWSTR), n_file=len(buf),
                     title=title, folder=start or None, flags=0x1000 | 0x800 | 0x80000 | 0x8)
        return buf.value if ctypes.WinDLL('comdlg32').GetOpenFileNameW(ctypes.byref(o)) else ''


def message(title, text):
    """the simplest dialog of all, for errors before anything else works"""
    ctypes.WinDLL('user32').MessageBoxW(None, text, title, 0x10)


make = WindowsUi
