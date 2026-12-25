"""Collects the licences of everything the web app bundles into web/dist/licenses.txt. Run after `npm run build`."""
import json, sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'


def main():
    lock = json.loads((WEB / 'package-lock.json').read_text(encoding='utf-8'))['packages']
    out, missing = ['The web app of SimMEIOU 2000 contains these packages.\n'], []
    for path, p in sorted(lock.items()):
        if not path or p.get('dev') or p.get('devOptional') or p.get('optional') or p.get('peer'):
            continue
        name = path.rsplit('node_modules/', 1)[1]
        folder = WEB / path
        files = sorted(f for f in folder.iterdir() if f.name.upper().startswith(('LICEN', 'COPYING', 'OFL', 'NOTICE'))) if folder.is_dir() else []
        if not files:
            missing.append(name)
        out.append(f"{'=' * 100}\n{name} {p['version']} ({p.get('license', 'see below')})\n{'=' * 100}\n"
                   + '\n'.join(f.read_text(encoding='utf-8', errors='replace').strip() for f in files) + '\n')
    if missing:
        sys.exit(f'no licence file found for: {", ".join(missing)}')
    (WEB / 'dist' / 'licenses.txt').write_text('\n'.join(out), encoding='utf-8')
    print(f'{len(out) - 1} packages')


if __name__ == '__main__':
    main()
