"""One version number for everything: the file VERSION."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_one_version():
    version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
    lock = json.loads((ROOT / 'web' / 'package-lock.json').read_text(encoding='utf-8'))
    said = {'web/package.json': json.loads((ROOT / 'web' / 'package.json').read_text(encoding='utf-8'))['version'], 'web/package-lock.json': lock['version'],
            'web/package-lock.json, packages': lock['packages']['']['version']}
    assert set(said.values()) == {version}, f'VERSION is {version}: {said}'
    assert '/../VERSION' in (ROOT / 'engine' / 'CMakeLists.txt').read_text(encoding='utf-8')       # engine/tests/test_job.py asks the program
