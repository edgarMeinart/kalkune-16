#!/usr/bin/env python3
"""The queue of the agents for the resources of one Linux machine (AGENTS.md, section 5.9).

    agent_queue.py status
    agent_queue.py acquire chrome --as <name> --why "<task>" [--exclusive]
    agent_queue.py renew   --as <name>
    agent_queue.py release --as <name>
    agent_queue.py run heavy --as <name> --why "<task>" [--max 1800] -- <command>
    agent_queue.py tell <name> "<text>" --as <name>

Exit codes: 0 done; 69 the queue time is over, do not try again now; 70 the lease is lost; 73 refused, do not repeat;
75 still in the queue, call again (the place is kept). `run` returns the code of its command, 124 after --max.

No call waits without a limit. The state is a file in the RAM disk of the user, so a reboot clears it; a kernel lock
guards it for the time of one change only, and the kernel frees that lock when its process dies.
"""
import argparse
import contextlib
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

DIR = f'/run/user/{os.getuid()}/k16-agent-queue-v1'
# What one lease needs. A chrome is the game with its GPU process, measured: 4 GB of RAM, 2 GB of VRAM.
NEED = {'chrome': {'ram': 4000, 'vram': 2000, 'cores': 4}, 'heavy': {'ram': 5000, 'vram': 0, 'cores': 4}}
TTL = 600            # s, a lease of `acquire` without a renew
MAX_HOLD = 2700      # s, after this a renew fails if another agent waits
QUEUE_MAX = 3600     # s, the longest time of one ticket in the queue
COOLDOWN = 600       # s, after QUEUE_MAX the same agent cannot queue again
GRACE = 180          # s, a ticket keeps its place without a call
ACTIVE = 10          # s, a ticket without a call for this time does not hold up the others
RAMP = 120           # s, a new lease has not taken its memory yet
WAIT_LIMIT = 280     # s, the longest wait of one call
POLL = 2
LOCK_LIMIT = 20

DONE, GIVE_UP, LOST, REFUSED, QUEUED = 0, 69, 70, 73, 75
now = time.monotonic      # one clock for all processes; it stops while the machine sleeps


class Exit(Exception):
    def __init__(self, code, text):
        self.code, self.text = code, text


# ---- the machine

def sample():
    """RAM and VRAM in MB, total and free, and the cores. VRAM is None without an answer of nvidia-smi."""
    mem = {k: int(v.split()[0]) // 1024 for k, v in (line.split(':') for line in open('/proc/meminfo'))}
    m = {'ram': mem['MemTotal'], 'ram_free': mem['MemAvailable'], 'cores': len(os.sched_getaffinity(0)), 'vram': None, 'vram_free': None}
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=memory.total,memory.free', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, timeout=5, check=True).stdout
        m['vram'], m['vram_free'] = map(int, out.splitlines()[0].split(','))
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        pass
    return m


def need(res, m):
    """A small machine must still give one lease: a need is at most half of what the machine has."""
    return {k: min(NEED[res][k], (m[k] or 0) // 2) for k in ('ram', 'vram')}


def capacity(res, m):
    """The most leases of a resource on this machine; the free memory decides again at each grant."""
    n = NEED[res]
    caps = [m['ram'] * 0.6 // n['ram'], m['cores'] // n['cores']]
    if n['vram'] and m['vram']:
        caps.append(m['vram'] * 0.8 // n['vram'])
    return max(1, int(min(caps)))


def shortage(st, res, m):
    """The text of the missing memory, or None."""
    want, free = need(res, m), {'ram': m['ram_free'] - m['ram'] // 20, 'vram': m['vram_free']}
    for x in st['leases']:                           # granted, but not in the numbers of the machine yet
        if now() - x['since'] < RAMP or (x['res'] == 'chrome' and not processes(x)):
            for k, v in need(x['res'], m).items():
                if free[k] is not None:
                    free[k] -= v
    for k in ('ram', 'vram'):
        if want[k] and free[k] is not None and free[k] < want[k]:
            return f'{k.upper()}: {max(0, free[k])} MB can be given, {want[k]} MB needed'
    return None


# ---- processes

def started(pid):
    """The start time of a process: a pid alone can belong to a new process."""
    try:
        with open(f'/proc/{pid}/stat') as f:
            fields = f.read().rpartition(')')[2].split()
        return None if fields[0] == 'Z' else fields[19]
    except OSError:
        return None


def slurp(path):
    try:
        with open(path, 'rb') as f:
            return f.read()
    except OSError:
        return b''


def processes(lease):
    """The processes of a lease only: its mark in the environment, its Chrome profile in the arguments, their children.

    Chromium overwrites its environment, so the profile finds it."""
    mark = f'AQ_LEASE={lease["id"]}'.encode()
    profile = re.compile(b'--user-data-dir=' + re.escape(lease['profile'].encode()) + b'(?=[\0 ]|$)')
    parent, mine = {}, set()
    for name in os.listdir('/proc'):
        if not name.isdigit():
            continue
        pid = int(name)
        stat = slurp(f'/proc/{pid}/stat').rpartition(b')')[2].split()
        if not stat or stat[0] == b'Z':
            continue
        parent[pid] = int(stat[1])
        if mark in slurp(f'/proc/{pid}/environ').split(b'\0') or profile.search(slurp(f'/proc/{pid}/cmdline')):
            mine.add(pid)
    while more := {p for p, q in parent.items() if q in mine and p not in mine}:
        mine |= more
    return mine - {os.getpid()}


def stop(lease):
    """Ends what a lease started, in at most about 5 s, and removes its profile."""
    for sig, limit in ((signal.SIGTERM, 3), (signal.SIGKILL, 2)):
        end = now() + limit
        for pid in processes(lease):
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, sig)
        while processes(lease) and now() < end:
            time.sleep(0.1)
    shutil.rmtree(lease['profile'], ignore_errors=True)


# ---- the state

@contextlib.contextmanager
def state():
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    with open(f'{DIR}/lock', 'w') as lock:
        end = now() + LOCK_LIMIT
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if now() > end:
                    raise Exit(GIVE_UP, f'The state is locked for {LOCK_LIMIT} s. Show this to the owner: fuser -v {DIR}/lock')
                time.sleep(0.05)
        try:
            with open(f'{DIR}/state.json') as f:
                st = json.load(f)
        except FileNotFoundError:
            st = {'seq': 0, 'leases': [], 'tickets': [], 'cooldown': {}, 'mail': []}
        over = None
        try:
            yield st
        except Exit as e:                # a refusal also changes the state
            over = e
        with open(f'{DIR}/state.new', 'w') as f:
            json.dump(st, f, ensure_ascii=False)
        os.replace(f'{DIR}/state.new', f'{DIR}/state.json')
        if over:
            raise over


def log(text):
    with open(f'{DIR}/events.log', 'a') as f:
        f.write(f'{time.strftime("%F %T")} {text}\n')


def dead(x):
    """Why a lease is over, or None."""
    if x['pid'] and started(x['pid']) != x['born']:
        return 'its process ended'
    if now() > x['until']:
        return 'its time ended'
    return None


def sweep(st):
    """Takes back the dead leases and drops the abandoned tickets."""
    for x in list(st['leases']):
        why = dead(x)
        if why:
            stop(x)
            st['leases'].remove(x)
            log(f'taken back {x["res"]} from {x["name"]}: {why}')
            post(st, 'queue', x['name'], f'Your lease of {x["res"]} was taken back: {why}. Its processes are stopped.')
    st['tickets'] = [t for t in st['tickets'] if now() - t['beat'] < GRACE]
    st['cooldown'] = {k: v for k, v in st['cooldown'].items() if v > now()}


def post(st, sender, to, text):
    st['mail'] = [m for m in st['mail'] if now() - m['at'] < 7200][-49:] + [{'from': sender, 'to': to, 'text': text[:500], 'at': now()}]


def mail(st, name):
    for m in [m for m in st['mail'] if m['to'] == name]:
        print(f'MESSAGE from {m["from"]}: {m["text"]}')
        st['mail'].remove(m)


def lease_of(st, name):
    return next((x for x in st['leases'] if x['name'] == name), None)


def minutes(s):
    return f'{s / 60:.0f} min' if s >= 90 else f'{s:.0f} s'


# ---- the queue

def blocker(st, t, m):
    """Why a ticket must wait, or None. The order is the order of arrival; a ticket that nobody polls holds up nobody."""
    for a in st['tickets']:
        if a is t:
            break
        if now() - a['beat'] < ACTIVE and (a['res'] == t['res'] or a['exclusive'] or a['short']):
            return f'{a["name"]} is before you'
    names = ', '.join(f'{x["name"]} ({x["res"]}, {x["why"]})' for x in st['leases'])
    if t['exclusive'] and st['leases']:
        return f'exclusive: waits for the end of {names}'
    if any(x['exclusive'] for x in st['leases']):
        return f'the machine is exclusive for {names}'
    used, cap = sum(x['res'] == t['res'] for x in st['leases']), capacity(t['res'], m)
    if used >= cap:
        return f'{used} of {cap} places taken: {names}'
    t['short'] = shortage(st, t['res'], m)
    return t['short']


def take(a, pid=None, limit=None):
    """Waits for a lease for at most a.wait seconds."""
    if os.environ.get('AQ_LEASE'):
        raise Exit(REFUSED, 'This command already runs in a lease. Do not take a second one.')
    session, end = os.environ.get('PI_SESSION_ID', ''), now() + min(a.wait, WAIT_LIMIT)
    owner = int(os.environ.get('PI_TERMINAL_OWNER_PID') or 0) or None
    key = f'{a.name}/{a.res}'
    while True:
        m = sample()
        with state() as st:
            sweep(st)
            mail(st, a.name)
            x, t = lease_of(st, a.name), next((t for t in st['tickets'] if t['name'] == a.name), None)
            if any(y and y['session'] != session for y in (x, t)):
                raise Exit(REFUSED, f'The name {a.name} belongs to another session. Use your own name.')
            if x:
                if pid or x['run'] or x['res'] != a.res or x['exclusive'] != a.exclusive:
                    raise Exit(REFUSED, f'You hold {x["res"]} already. One agent has one lease: release it first.')
                return x
            if t and (t['res'], t['exclusive']) != (a.res, a.exclusive):
                raise Exit(REFUSED, f'You wait for {t["res"]} already. Leave that queue first: release --as {a.name}')
            if not t:
                if key in st['cooldown']:
                    raise Exit(REFUSED, f'You waited the full time. The next try is possible in {minutes(st["cooldown"][key] - now())}.')
                t = {'name': a.name, 'session': session, 'res': a.res, 'why': a.why, 'exclusive': a.exclusive, 'since': now(), 'short': None}
                st['tickets'].append(t)
            t['beat'], t['short'] = now(), None
            why = blocker(st, t, m)
            if not why:
                st['tickets'].remove(t)
                st['seq'] += 1
                lid = f'{a.name}-{st["seq"]}-{os.getpid()}'
                who = pid or owner
                x = {'id': lid, 'name': a.name, 'session': session, 'res': a.res, 'why': a.why, 'exclusive': a.exclusive, 'since': now(),
                     'until': now() + (limit or TTL), 'run': bool(pid), 'pid': who, 'born': who and started(who),
                     'profile': f'/tmp/k16-aq-{os.getuid()}/{lid}'}
                os.makedirs(x['profile'], mode=0o700)
                st['leases'].append(x)
                log(f'given {a.res} to {a.name} after {minutes(now() - t["since"])}: {a.why}')
                return x
            if now() - t['since'] > QUEUE_MAX:
                st['tickets'].remove(t)
                st['cooldown'][key] = now() + COOLDOWN
                log(f'given up {a.res} by {a.name}: {why}')
                raise Exit(GIVE_UP, f'No {a.res} in {minutes(QUEUE_MAX)}: {why}. Do not try again now: do the work that needs no {a.res}, then report this to the owner.')
            place = sum(o['res'] == a.res for o in st['tickets'][:st['tickets'].index(t) + 1])
            waited = now() - t['since']
        if now() >= end:
            raise Exit(QUEUED, f'QUEUED {a.res}, place {place}, {minutes(waited)} of {minutes(QUEUE_MAX)}: {why}.\nCall the same command again within {minutes(GRACE)}: the place is kept.')
        time.sleep(POLL)


def acquire(a):
    x = take(a)
    print(f'LEASE {x["res"]} for {a.name}, {minutes(x["until"] - now())} left. Renew before each long step, release at the end.')
    if x['res'] == 'chrome':
        print(f'--user-data-dir={x["profile"]}')


def renew(a):
    with state() as st:
        mail(st, a.name)
        x = lease_of(st, a.name)
        if not x or (x['pid'] and dead(x) == 'its process ended'):
            raise Exit(LOST, 'You have no lease. Stop your work with the resource and acquire again.')
        if x['run']:
            raise Exit(REFUSED, 'A lease of `run` lasts until its command ends or until --max. It needs no renew.')
        waiting = [t for t in st['tickets'] if now() - t['beat'] < GRACE]
        held = now() - x['since']
        if held > MAX_HOLD and waiting:
            raise Exit(LOST, f'You hold {x["res"]} for {minutes(held)} and {waiting[0]["name"]} waits. Release it now.')
        x['until'] = now() + TTL
        print(f'RENEWED {x["res"]} for {minutes(TTL)}, held for {minutes(held)}.')
        for t in waiting:
            print(f'WAITING {t["name"]}: {t["res"]}, {minutes(now() - t["since"])}, {t["why"]}')


def release(a):
    with state() as st:
        mail(st, a.name)
        st['tickets'] = [t for t in st['tickets'] if t['name'] != a.name]
        x = lease_of(st, a.name)
        if x:
            stop(x)
            st['leases'].remove(x)
            log(f'released {x["res"]} by {a.name} after {minutes(now() - x["since"])}')
    print('RELEASED' if x else 'You have no lease; you are not in the queue.')


def run(a):
    if not shutil.which(a.command[0]):
        raise Exit(REFUSED, f'No such command: {a.command[0]}')
    signals = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)

    def interrupt(sig, _):
        for s in signals:                 # a second signal must not break the cleanup
            signal.signal(s, signal.SIG_IGN)
        raise SystemExit(128 + sig)
    for s in signals:
        signal.signal(s, interrupt)
    x = None
    try:
        x = take(a, pid=os.getpid(), limit=a.max + 30)        # the 30 s are for a wrapper that hangs: then the next agent takes it back
        print(f'LEASE {a.res} for {a.name}, at most {minutes(a.max)}', file=sys.stderr, flush=True)
        child = subprocess.Popen(a.command, env={**os.environ, 'AQ_LEASE': x['id'], 'AQ_PROFILE': x['profile']})
        try:
            code = child.wait(timeout=a.max)
        except subprocess.TimeoutExpired:
            print(f'Stopped after {minutes(a.max)} (--max).', file=sys.stderr)
            return 124
        return code if code >= 0 else 128 - code
    finally:
        if x:
            stop(x)
        with state() as st:
            if x:
                st['leases'] = [y for y in st['leases'] if y['id'] != x['id']]
                log(f'ended {a.res} of {a.name} after {minutes(now() - x["since"])}')


def tell(a):
    with state() as st:
        post(st, a.name, a.to, a.text)
        mail(st, a.name)
    print(f'{a.to} sees the message at its next call of the queue. Do not wait for an answer.')


def status(a):
    m = sample()
    with state() as st:
        sweep(st)
        vram = f', VRAM {m["vram_free"]} of {m["vram"]} MB free' if m['vram'] else ''
        print(f'machine: RAM {m["ram_free"]} of {m["ram"]} MB free{vram}, {m["cores"]} cores')
        for res in NEED:
            print(f'{res}: {sum(x["res"] == res for x in st["leases"])} of {capacity(res, m)} places taken; {shortage(st, res, m) or "memory for one more"}')
        for x in st['leases']:
            print(f'LEASE {x["name"]}: {x["res"]}{" exclusive" if x["exclusive"] else ""}, held {minutes(now() - x["since"])}, {minutes(x["until"] - now())} left, {x["why"]}')
        for t in st['tickets']:
            print(f'WAITING {t["name"]}: {t["res"]}{" exclusive" if t["exclusive"] else ""}, {minutes(now() - t["since"])}, {t["why"]}')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='op', required=True)
    sub.add_parser('status').set_defaults(do=status)
    for f in (acquire, run):
        s = sub.add_parser(f.__name__)
        s.set_defaults(do=f)
        s.add_argument('res', choices=NEED)
        s.add_argument('--why', required=True)
        s.add_argument('--exclusive', action='store_true', help='nothing else runs: for a measurement of the frame time')
        s.add_argument('--wait', type=float, default=240, help=f'seconds of this call, at most {WAIT_LIMIT}')
        if f is run:
            s.add_argument('--max', type=float, default=1800, help='seconds; then the command is stopped')
    for f in (renew, release, tell):
        s = sub.add_parser(f.__name__)
        s.set_defaults(do=f)
        if f is tell:
            s.add_argument('to')
            s.add_argument('text')
    for name, s in sub.choices.items():
        if name != 'status':
            s.add_argument('--as', dest='name', required=True, help='your own name: <worktree>-<task>')
    argv = sys.argv[1:]
    cut = argv.index('--') if '--' in argv else len(argv)
    a = p.parse_args(argv[:cut])
    a.command = argv[cut + 1:]
    if (a.op == 'run') != bool(a.command):
        p.error('only `run` takes a command, after --')
    if a.op != 'status' and not re.fullmatch(r'[\w-]{3,60}', a.name, re.ASCII):
        p.error('--as: 3 to 60 letters, digits, - or _')
    if not sys.platform.startswith('linux'):
        raise Exit(REFUSED, 'The queue works on Linux only.')
    return a.do(a) or DONE


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exit as e:
        print(e.text, file=sys.stderr)
        sys.exit(e.code)
