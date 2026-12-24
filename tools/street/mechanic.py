#!/usr/bin/env python3
"""The mechanic: repairs a fault class in the generators. One fault, a fresh context, a money limit.

    mechanic.py BLOCK --tile i,j --faults FILE [--usd 4]

FILE: JSON [{kind, text, item, tile}]. The model reads and edits only the generators (ALLOWED) and may run the geometry
check. The script itself decides: the faulty tile and three finished tiles must have 0 faults, else every edit is undone.
"""
import argparse, json, os, random, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import api  # noqa: E402

ALLOWED = re.compile(r'^(blender/(build_detail|detail_\w+)\.py|blender/detail_props/\w+\.py|tools/(check_detail\.py|town_ground\.mjs)|data/detail/(spec|street)/[\w]+\.json)$')
SYSTEM = """You repair the Blender generators of a game (Python, no bpy knowledge needed beyond what the files show). They build detailed houses and streets of a real town from JSON specs. Main rule of the owner: no overlapping or doubled faces, no holes, no artefacts.

You get ONE group of faults of the automatic check. Find the CAUSE in the generator and repair the class of the fault for all houses, not the one house. Never weaken the check, never special-case an id, never delete a feature to hide a fault, unless the check itself is clearly wrong (then say why in one line and repair the check).
Work with small steps: grep first, read only the ranges you need, make the smallest edit that is right, run `check`. Finish with one short line in Russian: the cause and the change. You have little money: do not explain, do not read whole files."""
TOOLS = [
    {'name': 'grep', 'description': 'Lines that match a Python regex, with numbers (at most 60).', 'input_schema': {'type': 'object', 'properties': {'pattern': {'type': 'string'}, 'path': {'type': 'string', 'description': 'a file, or a folder: blender, tools'}}, 'required': ['pattern', 'path']}},
    {'name': 'read', 'description': 'Lines first..last of a file (at most 220).', 'input_schema': {'type': 'object', 'properties': {'path': {'type': 'string'}, 'first': {'type': 'integer'}, 'last': {'type': 'integer'}}, 'required': ['path', 'first', 'last']}},
    {'name': 'edit', 'description': 'Replaces one exact, unique piece of text of an allowed file.', 'input_schema': {'type': 'object', 'properties': {'path': {'type': 'string'}, 'old': {'type': 'string'}, 'new': {'type': 'string'}}, 'required': ['path', 'old', 'new']}},
    {'name': 'check', 'description': 'Builds a tile in memory and prints its faults. Takes about a minute.', 'input_schema': {'type': 'object', 'properties': {'tile': {'type': 'string', 'description': 'i,j'}, 'houses': {'type': 'string', 'description': 'ids with commas: only these houses (faster)'}}, 'required': ['tile']}},
]


def inside(path):
    full = os.path.realpath(os.path.join(ROOT, path))
    if not full.startswith(os.path.realpath(ROOT) + os.sep) or '/.git' in full:
        raise ValueError('outside of the project')
    return full


class Busy(Exception):
    """The queue of the machine gives no place: that says nothing about the model of the tile."""


def check(tile, houses=None):
    # a place in the queue of the machine (AGENTS.md 5.9)
    cmd = ['python3', os.path.join(ROOT, 'tools', 'agent_queue.py'), 'run', 'heavy', '--as', 'street-mechanic', '--why', f'check of {tile}', '--wait', '270', '--max', '1200', '--',
           'blender', '-b', '--factory-startup', '--python-exit-code', '1', '-P', 'tools/check_detail.py', '--', '--tiles', tile] + (['--houses', houses] if houses else [])
    for _ in range(14):
        out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)          # the queue stops the check after --max
        if out.returncode != 75:
            break                                          # 75: in the queue, the same call keeps the place
    if out.returncode in (69, 70, 73, 75):
        raise Busy((out.stdout + out.stderr).strip()[-300:])
    if out.returncode == 124:
        return False, 'the check took more than 20 minutes'
    text = out.stdout + out.stderr
    rows = [line[:320] for line in text.split('\n') if re.match(r'^(    \S|check_detail|Traceback|\w*Error|  File)', line)]
    return bool(re.search(r'^check_detail: 0 faults', text, re.M)), '\n'.join(rows[-40:]) or text[-1500:]


def run(name, a, kept):
    if name == 'grep':
        base, out = inside(a['path']), []
        rx = re.compile(a['pattern'])
        files = [base] if os.path.isfile(base) else [os.path.join(d, f) for d, _, fs in os.walk(base) for f in fs if f.endswith(('.py', '.mjs'))]
        for f in sorted(files):
            for n, line in enumerate(open(f, encoding='utf-8', errors='ignore'), 1):
                if rx.search(line):
                    out.append(f'{os.path.relpath(f, ROOT)}:{n}: {line.rstrip()[:200]}')
        return '\n'.join(out[:60]) or 'nothing'
    if name == 'read':
        rows = open(inside(a['path']), encoding='utf-8').read().split('\n')
        first = max(1, a['first'])
        return '\n'.join(f'{n}: {rows[n - 1][:400]}' for n in range(first, min(len(rows), a['last'], first + 219) + 1))
    if name == 'edit':
        if not ALLOWED.match(a['path']):
            return 'refused: this file is not yours'
        full = inside(a['path'])
        text = open(full, encoding='utf-8').read()
        if text.count(a['old']) != 1:
            return f'refused: the old text is there {text.count(a["old"])} times'
        kept.setdefault(full, text)
        text = text.replace(a['old'], a['new'])
        if full.endswith('.py'):
            try:
                compile(text, full, 'exec')
            except SyntaxError as e:
                return f'refused: {e}'
        elif full.endswith('.json'):
            json.loads(text)
        open(full, 'w', encoding='utf-8').write(text)
        return 'done'
    return check(a['tile'], a.get('houses'))[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('block')
    ap.add_argument('--tile', required=True)
    ap.add_argument('--faults', required=True)
    ap.add_argument('--usd', type=float, default=4.0)
    a = ap.parse_args()
    faults = json.load(open(a.faults, encoding='utf-8'))
    client, spent, kept = api.Api(), 0.0, {}
    model = os.environ.get('K16_MECHANIC', api.CODE)
    talk = [{'role': 'user', 'content': f'Block {a.block}, tile {a.tile}. Faults:\n' + '\n'.join(f'- {f["kind"]}: {f["text"]}' for f in faults[:12])
             + '\n\nMain files: blender/build_detail.py (houses), detail_forms.py (bays, dormers, balconies), detail_plans.py (rooms), detail_furn.py (furniture), detail_sheds.py, detail_arch.py, detail_street.py (roads, fences, props), detail_field.py; tools/check_detail.py (the check).'}]
    end = ''
    try:
        for _ in range(60):
            p = api.request(model, SYSTEM, talk, 6000, effort='medium')
            p['tools'] = TOOLS
            talk[-1]['content'] = [{**c, 'cache_control': {'type': 'ephemeral'}} if n == len(talk[-1]['content']) - 1 else c for n, c in enumerate(talk[-1]['content'])] if isinstance(talk[-1]['content'], list) else talk[-1]['content']
            m, usd = client.turn(p, a.block, 'mechanic')
            for t in talk:                              # only the newest turn keeps the mark: at most 4 are allowed
                if isinstance(t['content'], list):
                    t['content'] = [{k: v for k, v in c.items() if k != 'cache_control'} for c in t['content']]
            spent += usd
            talk.append({'role': 'assistant', 'content': [c.model_dump(exclude_none=True) for c in m.content]})
            for c in m.content:
                if c.type == 'text' and c.text.strip():
                    print('MECHANIC', c.text.strip()[:600], flush=True)
                    end = c.text.strip()
            calls = [c for c in m.content if c.type == 'tool_use']
            if not calls:
                break
            back = []
            for c in calls:
                try:
                    text = run(c.name, c.input, kept)
                except (OSError, ValueError, KeyError, re.error) as e:
                    text = f'error: {e}'
                print(f'  {c.name} {json.dumps(c.input, ensure_ascii=False)[:180]} -> {text[:100]!r}', flush=True)
                back.append({'type': 'tool_result', 'tool_use_id': c.id, 'content': text[:14000]})
            talk.append({'role': 'user', 'content': back})
            if spent > a.usd:
                print(f'limit of ${a.usd} reached')
                break
        done = [b for b in json.load(open(os.path.join(ROOT, 'data/detail/blocks.json')))['blocks'] if b['status'] == 'done' and b['kind'] == 'houses']
        tiles = [a.tile] + random.sample(sorted({f'{i},{j}' for b in done for i, j in b['tiles']} - {a.tile}), min(3, len(done)))
        if not kept:
            sys.exit('the mechanic changed nothing: ' + end[:400])
        for t in tiles:
            ok, text = check(t)
            print(f'verify {t}: {"0 faults" if ok else text[:600]}', flush=True)
            if not ok:
                sys.exit(f'after the repair tile {t} still has faults')
        kept_files = sorted(os.path.relpath(f, ROOT) for f in kept)
        kept.clear()                                    # good: the edits stay
        print('JSON ' + json.dumps({'note': end[:500], 'files': kept_files, 'usd': round(spent, 3)}, ensure_ascii=False))
    except Busy as e:                                       # the edits go back, the same faults are tried again later
        print(f'MACHINE BUSY {e}', flush=True)
        sys.exit(75)
    finally:
        for f, text in kept.items():
            open(f, 'w', encoding='utf-8').write(text)


if __name__ == '__main__':
    main()
