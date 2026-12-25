"""Colours of the web app for the launcher window, and whether this desktop is dark."""
import re

DARK = {'bg': '#0f181c', 'panel': '#142025', 'line': '#2a3a40', 'text': '#ebe6da', 'soft': '#9db0b4', 'accent': '#d6b06a', 'on_accent': '#1a1408',
        'hover': '#e4c48a', 'button': '#1e2d33', 'button_hover': '#294047', 'warn': '#e0a458', 'error': '#e0776a', 'info': '#7fb7a6', 'ok': '#7fb77e'}
LIGHT = {'bg': '#f5f2ea', 'panel': '#ffffff', 'line': '#d8d1c0', 'text': '#1c2a2e', 'soft': '#5c6b6e', 'accent': '#8a6420', 'on_accent': '#ffffff',
         'hover': '#a3782c', 'button': '#e9e3d5', 'button_hover': '#ddd5c2', 'warn': '#a8640f', 'error': '#b23b2e', 'info': '#2d7564', 'ok': '#3c7d3b'}


def is_dark(h):
    if h.windows:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:
                return winreg.QueryValueEx(k, 'AppsUseLightTheme')[0] == 0
        except OSError:
            return False
    if 'KDE' in h.env.get('XDG_CURRENT_DESKTOP', '').upper():
        text = h.read(h.join(h.env.get('XDG_CONFIG_HOME') or h.join(h.home, '.config'), 'kdeglobals')) or ''
        m = re.search(r'\[Colors:Window\][^\[]*?^BackgroundNormal=(\d+),(\d+),(\d+)', text, re.M | re.S)
        return bool(m) and sum(map(int, m.groups())) < 384
    if exe := h.which('gsettings'):
        return 'dark' in h.run([exe, 'get', 'org.gnome.desktop.interface', 'color-scheme'], timeout=2)[1]
    return False
