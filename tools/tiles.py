#!/usr/bin/env python3
"""The streamed files of the page: web/public/detail/*.glb, web/public/water/*.glb and their catalogs detail.json and
water.json (AGENTS.md section 2x). The GLBs are not in git and not in the Pages site: web/tiles.json names each file with the
first 16 digits of the SHA-256 of its content and its size, and the host serves them as
<host>/files/d_<i>_<j>.<hash>.glb. A file on the host never changes, so an older page always finds its own files.

  tiles.py index            hashes the files here into web/tiles.json (pack_detail.sh and pack_water.sh call it) and
                            keeps a copy of each in the store of this machine
  tiles.py pull             gets the files of web/tiles.json that are not here, from the store or from the host;
                            --sync replaces the files of another index too (after a git switch or merge)
  tiles.py push             sends what the host does not have, records the release there, then checks over https:
                            each new file by content, each other file by size. --dry-run only counts
  tiles.py verify [--all]   the check alone (--all: every file by content)
  tiles.py clean [--delete] the files on the host that no release needs (remote-files.sh of the server repository
                            has the rules); the live index comes from the live site, from the game on Godot (repository Kalkune) and from origin/main
  tiles.py resolve          after a merge with a conflict in web/tiles.json: joins both sides file by file
  tiles.py status

K16_HOST the ssh alias of the host (vult), K16_ROOT its directory (/opt/k16), K16_TILES the address of the files instead
of the one in web/tiles.json, K16_LIVE the index of the live site, K16_STORE the store of this machine (~/.cache/k16-tiles).
"""
import argparse
import concurrent.futures as cf
import datetime
import gzip
import hashlib
import http.client
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(os.environ.get('K16_TREE') or pathlib.Path(__file__).resolve().parent.parent)
PUB, INDEX = ROOT / 'web' / 'public', ROOT / 'web' / 'tiles.json'
STORE = pathlib.Path(os.environ.get('K16_STORE') or pathlib.Path.home() / '.cache' / 'k16-tiles')
HOST, BASE = os.environ.get('K16_HOST', 'vult'), os.environ.get('K16_ROOT', '/opt/k16')
LIVE = os.environ.get('K16_LIVE', 'https://edgarmeinart.github.io/kalkune-16/tiles.json')
PORT = 'https://raw.githubusercontent.com/edgarMeinart/Kalkune/main/web/tiles.json'      # the game of the players asks for these files
BATCH = 64 << 20                 # bytes of files in one upload
STORE_DAYS = 60


class Fault(Exception):
    pass


def digest(data):
    return hashlib.sha256(data).hexdigest()[:16]


def remote(name, mark):
    """The name on the host: detail/d_9_4.glb with the hash h -> d_9_4.h.glb."""
    stem, ext = name.rsplit('/', 1)[-1].rsplit('.', 1)
    return f'{stem}.{mark.split()[0]}.{ext}'


def read_index(text=None):
    if text is None:
        text = INDEX.read_text(encoding='utf-8') if INDEX.exists() else '{"host": "", "files": {}}'
    return json.loads(text)


def write_index(doc):
    """One line for each file, so that git joins the changes of two branches."""
    rows = ',\n'.join(f'    {json.dumps(k)}: {json.dumps(v)}' for k, v in sorted(doc['files'].items()))
    new = INDEX.with_suffix('.new')
    new.write_text(f'{{\n  "host": {json.dumps(doc["host"])},\n  "files": {{\n{rows}\n  }}\n}}\n', encoding='utf-8')
    new.replace(INDEX)


def catalog_files():
    """The files that detail.json and water.json name."""
    out = []
    for name, of in (('detail.json', lambda d: [f'detail/d_{k.replace(",", "_")}.glb' for k in d['tiles']] + [f'detail/{k}.glb' for k in d['chunks']]),
                     ('water.json', lambda d: [f'water/w_{k.replace(",", "_")}.glb' for k in d['tiles']])):
        path = PUB / name
        if path.exists():
            out += [name, *of(json.loads(path.read_text(encoding='utf-8')))]
    return out


def put_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(f'{path.name}.{os.getpid()}.{threading.get_ident()}.new')
    new.write_bytes(data)
    new.replace(path)


def index():
    doc, files, new = read_index(), {}, 0
    for name in catalog_files():
        path, old = PUB / name, doc['files'].get(name)
        if not path.exists():
            if not old:
                raise Fault(f'{name} is in its catalog, but not here and not in web/tiles.json')
            files[name] = old
            continue
        data = path.read_bytes()
        files[name] = mark = f'{digest(data)} {len(data)}'
        kept = STORE / remote(name, mark)
        if not kept.exists():
            put_file(kept, data)
        else:
            os.utime(kept)
        new += mark != old
    used, limit = {remote(n, m) for n, m in files.items()}, time.time() - STORE_DAYS * 86400
    for p in STORE.iterdir():
        if p.name not in used and p.stat().st_mtime < limit:
            p.unlink()
    gone = len(set(doc['files']) - set(files))
    if files != doc['files']:
        write_index({'host': doc['host'], 'files': files})
    print(f'tiles.py: {len(files)} files, {sum(size(m) for m in files.values()) >> 20} MB; {new} new, {gone} gone')


def size(mark):
    return int(mark.split()[1])


def base():
    return (os.environ.get('K16_TILES') or f'{read_index()["host"]}/files').rstrip('/')


_local = threading.local()


def ask(method, name, headers=None, tries=4):
    """The answer of the host to one request: (headers, body). A connection stays open for the next file of its thread."""
    u = urllib.parse.urlsplit(f'{base()}/{name}')
    for i in range(tries):
        try:
            c = getattr(_local, 'c', None)
            if c is None:
                c = _local.c = (http.client.HTTPSConnection if u.scheme == 'https' else http.client.HTTPConnection)(u.netloc, timeout=60)
            c.request(method, u.path, headers=headers or {})
            r = c.getresponse()
            body = r.read()
            if r.status == 200:
                return r.headers, body
            raise Fault(f'{name}: HTTP {r.status}')
        except (OSError, http.client.HTTPException, Fault) as e:
            if getattr(_local, 'c', None):
                _local.c.close()
            _local.c = None
            if i == tries - 1 or 'HTTP 404' in str(e):
                raise Fault(f'{base()}/{name}: {e}') from e
            time.sleep(1.5 ** i)


def download(name, mark):
    head, body = ask('GET', remote(name, mark), {'Accept-Encoding': 'gzip'})
    data = gzip.decompress(body) if head.get('Content-Encoding') == 'gzip' else body
    if f'{digest(data)} {len(data)}' != mark:
        raise Fault(f'{base()}/{remote(name, mark)}: another content')
    return head, data


def pull(sync):
    files, todo, other = read_index()['files'], [], []
    for name, mark in files.items():
        path = PUB / name
        if not path.exists():
            todo.append((name, mark))
        elif sync and (path.stat().st_size != size(mark) or digest(path.read_bytes()) != mark.split()[0]):
            data = path.read_bytes()
            # a file that no index had is work of somebody: it stays
            if not name.endswith('.json') and not (STORE / remote(name, f'{digest(data)} 0')).exists():
                other.append(name)
            else:
                todo.append((name, mark))
    if other:
        raise Fault(f'{len(other)} files are newer than web/tiles.json (first {other[0]}): run `tiles.py index`, or delete them')

    def one(row):
        name, mark = row
        kept = STORE / remote(name, mark)
        here = kept.exists()
        data = kept.read_bytes() if here else None
        if here and digest(data) != mark.split()[0]:
            here = False
        if not here:
            data = download(name, mark)[1]
            put_file(kept, data)
        put_file(PUB / name, data)
        return here
    with cf.ThreadPoolExecutor(8) as pool:
        got = list(pool.map(one, todo))
    extra = 0
    if sync:
        for d in ('detail', 'water'):
            for p in (PUB / d).glob('*.glb'):
                if f'{d}/{p.name}' not in files:
                    p.unlink()
                    extra += 1
    print(f'tiles.py: {sum(got)} files from the store, {len(got) - sum(got)} from the host, {extra} removed, {len(files) - len(got)} were here')


def ssh(*args, stdin=b'', tries=4):
    """One command of remote-files.sh. The firewall of the host refuses the 6th new connection in 30 s: all commands go through one."""
    share = f'{os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir())}/k16-tiles-%C'
    for i in range(tries):
        r = subprocess.run(['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=20', '-o', 'ControlMaster=auto', '-o', f'ControlPath={share}', '-o', 'ControlPersist=60',
                            HOST, f'{BASE}/remote-files.sh', '--root', BASE, *args], input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if r.returncode != 255 or i == tries - 1:          # 255: the connection, not the command; each command can run twice
            break
        time.sleep(35)
    if r.returncode:
        raise Fault(f'the host: {r.stderr.decode().strip()[-400:] or r.returncode}')
    if r.stderr:
        print(r.stderr.decode().strip(), file=sys.stderr)
    return r.stdout.decode()


def lines(items):
    return ('\n'.join(items) + '\n').encode()


def content(name, mark):
    for path in (PUB / name, STORE / remote(name, mark)):
        if path.exists() and path.stat().st_size == size(mark):
            data = path.read_bytes()
            if digest(data) == mark.split()[0]:
                return data
    raise Fault(f'{name} with the hash {mark.split()[0]} is neither in web/public nor in the store: run `tiles.py index` after a build')


def push(dry):
    files = read_index()['files']
    names = {remote(n, m): (n, m) for n, m in files.items()}
    for name in catalog_files():
        if name not in files:
            raise Fault(f'{name} is not in web/tiles.json: run `tiles.py index`')
    if (stale := [n for n in files if n.endswith('.json') and digest((PUB / n).read_bytes()) != files[n].split()[0]]):
        raise Fault(f'{", ".join(stale)}: not the file of web/tiles.json: run `tiles.py index`')
    missing = [n for n in ssh('have', stdin=lines(names)).split('\n') if n]
    raw = sum(size(names[n][1]) for n in missing)
    print(f'tiles.py: {len(files)} files, {len(missing)} new for the host ({raw / 1e6:.1f} MB)')
    if dry:
        return
    left, sent, t0 = 2 * raw, 0, time.time()             # at most the file and a .gz of the same size
    batch = []

    def send():
        nonlocal left, sent
        with cf.ThreadPoolExecutor(8) as pool:
            packed = list(pool.map(lambda n: gzip.compress(content(*names[n]), 9, mtime=0), batch))
        tar = io.BytesIO()
        with tarfile.open(fileobj=tar, mode='w', format=tarfile.USTAR_FORMAT) as t:
            for n, data in zip(batch, packed):
                info = tarfile.TarInfo(f'{n}.gz')
                info.size, info.mode = len(data), 0o644
                t.addfile(info, io.BytesIO(data))
        answer = ssh('put', str(left), stdin=tar.getvalue()).strip()
        left -= 2 * sum(size(names[n][1]) for n in batch)
        sent += tar.tell()
        print(f'tiles.py: {answer}')
        batch.clear()
    for n in missing:
        batch.append(n)
        if sum(size(names[q][1]) for q in batch) >= BATCH:
            send()
    if batch:
        send()
    rid = f'{datetime.datetime.now(datetime.timezone.utc):%Y%m%dT%H%M%S}-{digest(lines(sorted(names)))}'
    print('tiles.py:', ssh('release', rid, stdin=lines(names)).strip(), f'({sent / 1e6:.1f} MB sent in {time.time() - t0:.0f} s)')
    verify(set(missing))


def verify(new=frozenset(), everything=False):
    files, t0 = read_index()['files'], time.time()

    def one(row):
        name, mark = row
        n = remote(name, mark)
        try:
            if everything or n in new:
                head = download(name, mark)[0]
            else:
                head = ask('HEAD', n, {'Accept-Encoding': 'identity'})[0]
                if int(head.get('Content-Length', -1)) != size(mark):
                    return f'{n}: {head.get("Content-Length")} bytes, not {size(mark)}'
            if 'immutable' not in head.get('Cache-Control', '') or head.get('Access-Control-Allow-Origin') != '*':
                return f'{n}: no long cache or no CORS'
        except Fault as e:
            return str(e)
        return None
    faults = []
    with cf.ThreadPoolExecutor(8) as pool:
        for f in pool.map(one, files.items()):
            faults += [f] if f else []
            if len(faults) == 10:                      # the host is away, or it is another host
                pool.shutdown(wait=False, cancel_futures=True)
                break
    if faults:
        raise Fault(f'{len(faults)}{" or more" if len(faults) == 10 else ""} of {len(files)} files are not right at {base()}:\n  ' + '\n  '.join(faults))
    whole = len(files) if everything else len(new)
    print(f'tiles.py: {base()}: {whole} files right by content, {len(files) - whole} by size ({time.time() - t0:.0f} s)')


def live_names(source):
    if source:
        docs = [pathlib.Path(source).read_text(encoding='utf-8')]
    else:
        subprocess.run(['git', 'fetch', '-q', 'origin', 'main'], cwd=ROOT, check=True)
        docs = [*(urllib.request.urlopen(f'{u}?t={time.time():.0f}', timeout=30).read().decode() for u in (LIVE, PORT)),
                subprocess.run(['git', 'show', 'origin/main:web/tiles.json'], cwd=ROOT, check=True, capture_output=True, text=True).stdout]
    return {remote(n, m) for d in docs for n, m in read_index(d)['files'].items()}


def clean(delete, live):
    out = ssh('clean', *(['--delete'] if delete else []), stdin=lines(sorted(live_names(live))))
    print(out, end='')


def join(old, ours, theirs):
    """Both changes of an index; a file that both sides changed in another way is a conflict."""
    files, bad = {}, []
    for k in sorted({*old, *ours, *theirs}):
        a, b, c = old.get(k), ours.get(k), theirs.get(k)
        v = b if a == c or b == c else c if a == b else None
        if v is None and not (a == c or a == b or b == c):
            bad.append(k)
        elif v:
            files[k] = v
    return files, bad


def resolve():
    old, ours, theirs = (read_index(r.stdout) if (r := subprocess.run(['git', 'show', f':{i}:web/tiles.json'], cwd=ROOT, capture_output=True, text=True)).returncode == 0 else {'files': {}} for i in (1, 2, 3))
    files, bad = join(old['files'], ours['files'], theirs['files'])
    # the catalogs come from the files: the pack scripts write them again after `pull --sync`
    for k in [k for k in bad if k.endswith('.json')]:
        files[k] = ours['files'][k]
    bad = [k for k in bad if not k.endswith('.json')]
    if bad:
        raise Fault(f'both sides changed {", ".join(bad[:10])} ({len(bad)}): build these tiles again from the joined data')
    write_index({'host': ours['host'], 'files': files})
    print(f'tiles.py: joined, {len(files)} files; next: tiles.py pull --sync, pack_detail.sh --index, pack_water.sh --index')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest='cmd', required=True)
    s.add_parser('index')
    s.add_parser('pull').add_argument('--sync', action='store_true')
    s.add_parser('push').add_argument('--dry-run', action='store_true')
    s.add_parser('verify').add_argument('--all', action='store_true')
    c = s.add_parser('clean')
    c.add_argument('--delete', action='store_true')
    c.add_argument('--live', help='an index file instead of the live one (a test)')
    s.add_parser('resolve')
    s.add_parser('status')
    a = p.parse_args()
    STORE.mkdir(parents=True, exist_ok=True)
    try:
        if a.cmd == 'index':
            index()
        elif a.cmd == 'pull':
            pull(a.sync)
        elif a.cmd == 'push':
            push(a.dry_run)
        elif a.cmd == 'verify':
            verify(everything=a.all)
        elif a.cmd == 'clean':
            clean(a.delete, a.live)
        elif a.cmd == 'resolve':
            resolve()
        else:
            print(ssh('status'), end='')
    except Fault as e:
        sys.exit(f'tiles.py: {e}')


if __name__ == '__main__':
    main()
