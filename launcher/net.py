"""Ports, recognising our own server, and downloads that are checked against a hash."""
import hashlib, json, os, socket, ssl, urllib.error, urllib.request

from . import NAME

BUNDLES = ('/etc/ssl/certs/ca-certificates.crt', '/etc/pki/tls/certs/ca-bundle.crt', '/etc/ssl/ca-bundle.pem', '/etc/ssl/cert.pem',
           '/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem')
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))         # never ask a proxy for this machine


class Cancelled(Exception):
    pass


def free(port):
    """can the server listen on 127.0.0.1:port?"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if os.name == 'nt':
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(('127.0.0.1', port))
        except OSError:                             # taken, or reserved by Windows
            return False
    return True


def ask(port, path='/api/status', timeout=1.5):
    """JSON answer of a server on this machine, None when there is none"""
    try:
        with LOCAL.open(f'http://127.0.0.1:{port}{path}', timeout=timeout) as r:
            return json.loads(r.read(4 << 20))
    except (OSError, ValueError):                   # URLError is an OSError
        return None


def post(port, path, body, timeout=30):
    """(status, JSON) of a POST to our server"""
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    try:
        with LOCAL.open(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except ValueError:
            return e.code, {}


def ours(port, ask=ask):
    """does SimMEIOU 2000 answer on this port?"""
    a = ask(port)
    return isinstance(a, dict) and a.get('product') == NAME


def choose_port(want, known=(), avoid=(), free=free, ours=ours):
    """('open', port) when our server is running already (on the wanted port or one it was seen on), ('start', port) with the first
    usable port otherwise"""
    for p in dict.fromkeys([*known, want]):
        if p and ours(p):
            return 'open', p
    for p in range(want, min(want + 200, 65536)):
        if p not in avoid and free(p):
            return 'start', p
    raise OSError(f'no free port between {want} and {want + 199}')


def ca_bundle(env=os.environ, exists=os.path.exists):
    """certificate file of the system for a private Python that does not know where this distribution keeps it; '' = not needed"""
    if os.name == 'nt' or env.get('SSL_CERT_FILE') or env.get('SSL_CERT_DIR'):
        return ''
    v = ssl.get_default_verify_paths()
    return '' if v.cafile else next((p for p in BUNDLES if exists(p)), '')


def context():
    return ssl.create_default_context(cafile=ca_bundle() or None)


class HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith('https://'):
            raise urllib.error.URLError('the download was redirected to an unsafe address')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def opener():
    return urllib.request.build_opener(HttpsOnly, urllib.request.HTTPSHandler(context=context()))


def request(url, accept='*/*'):
    if not url.startswith('https://'):
        raise ValueError('only https downloads')
    return urllib.request.Request(url, headers={'User-Agent': 'SimMEIOU-2000', 'Accept': accept})


def get(url, limit=8 << 20, timeout=15, via=None):
    with (via or opener()).open(request(url), timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError('answer too large')
    return data


def download(url, dest, sha256, report=lambda text, part=None: None, limit=1 << 30, via=None):
    """stores `url` as `dest`, but only when its SHA-256 is right; `report` may raise Cancelled"""
    part, digest, done = f'{dest}.part', hashlib.sha256(), 0
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    try:
        with (via or opener()).open(request(url), timeout=30) as r, open(part, 'wb') as f:
            total = int(r.headers.get('Content-Length') or 0)
            while block := r.read(1 << 17):
                f.write(block)
                digest.update(block)
                done += len(block)
                if done > limit:
                    raise ValueError('the file is larger than expected')
                report(f'{done >> 20} of {total >> 20} MB' if total else f'{done >> 20} MB', done / total if total else None)
        if digest.hexdigest() != sha256.lower():
            raise ValueError(f'the file is not the expected one (SHA-256 {digest.hexdigest()} instead of {sha256.lower()}). It was not used.')
        os.replace(part, dest)
    finally:
        if os.path.exists(part):
            os.unlink(part)
    return dest
