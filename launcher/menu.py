"""Entry in the application menu of a Linux desktop, only on request: many file managers open scripts in an editor instead of starting them."""
import os

from . import NAME
from .paths import ROOT


def change(h, add, root=ROOT):
    if h.windows:
        return 'On Windows: right-click SimMEIOU.bat, "Send to", "Desktop (create shortcut)".'
    path = h.join(h.env.get('XDG_DATA_HOME') or h.join(h.home, '.local/share'), 'applications', 'simmeiou-2000.desktop')
    if not add:
        if os.path.exists(path):
            os.unlink(path)
        return f'{NAME} is no longer in the application menu.'
    quoted = '"' + ''.join('\\' * 2 + c if c in '"`$\\' else '%%' if c == '%' else c for c in str(root / 'simmeiou.sh')) + '"'
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(f'[Desktop Entry]\nType=Application\nName={NAME}\nComment=Runs the start simulation of MEIOU and Taxes outside the game\n'
                f'Exec={quoted}\nIcon={root}/launcher/assets/icon-256.png\nCategories=Game;StrategyGame;\nStartupWMClass=SimMEIOU-2000\n')
    return f'{NAME} is in the application menu now ({path}). Run this again after moving the folder.'
