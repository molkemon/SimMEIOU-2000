"""Downloads of a finished run: CSV, a patch of the changed numbers, POP_Init files."""
import csv, io, re, zipfile

from .errors import Fail
from .plugins import tool


def csv_text(ids, names, keys, values):
    """the file as bytes. values = [key, row]"""
    out = io.TextIOWrapper(raw := io.BytesIO(), encoding='utf-8-sig', newline='')
    w = csv.writer(out, lineterminator='\r\n')
    w.writerow(['id', *(['name'] if names else []), *map(guard, keys)])
    for n, i in enumerate(ids):
        w.writerow([guard(i), *([guard(names[n])] if names else []), *map(number, values[:, n].tolist())])
    out.flush()
    return raw.getvalue()


def number(x):
    return '' if x != x else f'{x:.3f}'.rstrip('0').rstrip('.')


def guard(x):
    """a spreadsheet must not take a name for a formula"""
    s = str(x)
    return "'" + s if s[:1] in ('=', '+', '-', '@', '\t', '\r') else s


def patch(files, context=3):
    """unified diff (bytes) of files whose lines changed, but not their number: {file: (old bytes, new bytes)}. `git apply` takes it at the
    top of the mod's repository"""
    out = []
    for file in sorted(files):
        if not re.fullmatch(r'[^"\\\x00-\x1f\x7f]+', file):
            raise Fail(422, 'a file name of this source cannot be written into a patch')
        a, b = map(lines, files[file])
        name = f'MEIOUandTaxes1/src/{file}'.encode('utf-8', 'surrogateescape')
        tab = b'\t' if b' ' in name else b''
        out.append(b'diff --git a/%s b/%s\n--- a/%s%s\n+++ b/%s%s\n' % (name, name, name, tab, name, tab))
        changed = [n for n in range(len(a)) if a[n] != b[n]]
        n = 0
        while n < len(changed):
            m = n
            while m + 1 < len(changed) and changed[m + 1] - changed[m] <= 2 * context:
                m += 1
            lo, hi = max(0, changed[n] - context), min(len(a), changed[m] + context + 1)
            out.append(b'@@ -%d,%d +%d,%d @@\n' % (lo + 1, hi - lo, lo + 1, hi - lo))
            i = lo
            while i < hi:
                j = i
                while j < hi and a[j] != b[j]:
                    j += 1
                out += [mark(b'-', x) for x in a[i:j]] + [mark(b'+', x) for x in b[i:j]]
                if j == i:
                    out.append(mark(b' ', a[i]))
                    j += 1
                i = j
            n = m + 1
    return b''.join(out)


def lines(data):
    """lines with their ends, cut at \\n only"""
    return re.findall(rb'[^\n]*\n|[^\n]+\Z', data)


def mark(sign, line):
    return sign + line + (b'' if line.endswith(b'\n') else b'\n\\ No newline at end of file\n')


def popinit(tools, run_dir, src):
    """{file name: bytes} of the POP_Init event files"""
    own = tool(tools, 'popinit_export', 'export')
    if not own:
        raise Fail(501, 'the POP_Init writer is not installed')
    return own.export(str(run_dir), str(src))


def zipped(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()
