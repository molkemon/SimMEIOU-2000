"""MEIOU Sim Lab: the web server around the simulation engine."""
import json
from pathlib import Path


def _version():
    """of this checkout (VERSION) or of the unpacked release (release.json)"""
    root = Path(__file__).resolve().parents[2]
    try:
        return (root / 'VERSION').read_text(encoding='utf-8').strip()
    except OSError:
        pass
    try:
        return str(json.loads((root / 'release.json').read_text(encoding='utf-8'))['version'])
    except (OSError, ValueError, KeyError):
        return '0'


__version__ = _version()
