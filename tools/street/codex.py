"""A second pair of eyes: the same request to a model of Codex, and the claims that two cheap reviewers confirm for each other.

The Codex CLI runs with the ChatGPT login of this machine, so a question costs nothing in the ledger; the limits of the plan count.
An answer stays in `<workspace>/.street/codex/`: the same question is not asked twice.
"""
import base64, concurrent.futures, hashlib, json, os, re, subprocess, tempfile

import api
import schema

CLI = os.environ.get('K16_CODEX', 'bunx @openai/codex@0.180.0').split()
KEEP = os.path.join(api.STREET, 'codex')
AT_ONCE = int(os.environ.get('K16_CODEX_AT_ONCE', 4))


class Limit(RuntimeError):
    """The plan of Codex is used up for now: no other question has a chance."""


def ask(model, params):
    """The parsed answer of `model` to the parameters of `api.request` (one user message with texts and pictures, and a schema)."""
    key = hashlib.sha1(json.dumps([model, params], sort_keys=True).encode()).hexdigest()[:20]
    kept = os.path.join(KEEP, f'{key}.json')
    if os.path.exists(kept):
        return json.load(open(kept, encoding='utf-8'))
    os.makedirs(KEEP, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=KEEP) as d:
        text, files = [params['system'][0]['text'], 'Answer from the text and the pictures here only. Run no command and open no file.'], []
        for c in params['messages'][0]['content']:
            if c['type'] == 'text':
                text.append(c['text'])
            else:
                files.append(os.path.join(d, f'{len(files) + 1}.webp'))
                with open(files[-1], 'wb') as f:
                    f.write(base64.b64decode(c['source']['data']))
                text.append(f'[picture {len(files)}]')
        form, out = os.path.join(d, 'schema.json'), os.path.join(d, 'answer.json')
        with open(form, 'w', encoding='utf-8') as f:
            json.dump(params['output_config']['format']['schema'], f)
        run = subprocess.run([*CLI, 'exec', '-m', model, '-c', 'model_reasoning_effort="low"', '--ephemeral', '--ignore-user-config', '--skip-git-repo-check', '-s', 'read-only',
                              '--output-schema', form, '-o', out, *(v for f in files for v in ('-i', f)), '-'], input='\n\n'.join(text), text=True, capture_output=True, cwd=d, timeout=600)
        if run.returncode or not os.path.exists(out) or not os.path.getsize(out):         # a used up plan leaves an empty file
            said = (run.stderr + run.stdout)[-600:]
            raise (Limit if re.search(r'usage limit|rate limit|quota', said, re.I) else api.Refused)(said)
        answer = json.loads(open(out, encoding='utf-8').read())
    with open(kept + '.new', 'w', encoding='utf-8') as f:
        json.dump(answer, f, ensure_ascii=False)
    os.replace(kept + '.new', kept)
    return answer


def pool(call, requests, at_once=AT_ONCE):
    """{id: params} -> {id: the answer of `call(params)`, or an Exception}. A used up plan or budget stops everything."""
    out = {}
    with concurrent.futures.ThreadPoolExecutor(at_once) as threads:
        jobs = {threads.submit(call, p): k for k, p in requests.items()}
        for job in concurrent.futures.as_completed(jobs):
            try:
                out[jobs[job]] = job.result()
            except (api.Refused, ValueError, subprocess.TimeoutExpired) as e:
                out[jobs[job]] = e
            except BaseException:
                for other in jobs:
                    other.cancel()
                raise
    return out


CHECK = """You check claims about a real house against its street photos. Another reviewer compared the photos with renders of a 3D model and asks for changes of the
model. For each claim look at the photos yourself. `right` is true only when a photo clearly shows what the claim says AND the render of that place shows something else. It is false when
the photo shows it in another way, when trees, a fence or the edge of the picture hide the place, when the side of the house in the claim is not in a photo, or when you are not sure."""
VERDICTS = schema.obj({'claims': schema.many(schema.obj({'n': {'type': 'integer'}, 'sees': {'type': 'string', 'description': 'what the photo shows at this place, short'}, 'right': {'type': 'boolean'}}), 20)})


def claims(answer, fits):
    """The corrections of a reviewer that the spec can take (`fits`): [the defect with only those]."""
    out = []
    for d in answer['defects']:
        good = [f for f in d['fixes'] if fits(f)] if d['weight'] != 'minor' else []
        if good:
            out.append({**d, 'fixes': good})
    return out


def question(model, content, rows):
    """The request that lets `model` judge the claims of another reviewer about the same pictures."""
    text = 'Claims:\n' + '\n'.join(f"{n}. {d['what']}, {d['where']}: the photo shows: {d['photo']}. The render shows: {d['render']}. Change: " + '; '.join(f"{f['op']} {f['path']} {f['value']}" for f in d['fixes'])
                                    for n, d in enumerate(rows, 1))
    return api.request(model, CHECK, [*content, {'type': 'text', 'text': text}], 3000, VERDICTS, 'low')


def confirmed(rows, verdict):
    """The claims that the other reviewer sees too."""
    yes = {c['n'] for c in verdict['claims'] if c['right']} if isinstance(verdict, dict) else set()
    return [d for n, d in enumerate(rows, 1) if n in yes]


def pair(first, second, requests, fits, paid):
    """The answers of two cheap reviewers in one: {id: answer or an Exception}. Each defect of it has corrections that the spec can take and that were
    confirmed against the photos: what `second` (Codex) claims by `first`, what `first` claims by both. The rest is dropped.
    `fits(id, fix)`: the spec takes this correction and changes. `paid(params)`: one answer of `first`."""
    clean = lambda r: schema.clamp(r, schema.REVIEW_ANSWER) if isinstance(r, dict) else r
    theirs = {k: clean(r) for k, r in pool(lambda p: ask(second, p), requests).items()}
    ours = {k: clean(r) for k, r in pool(paid, requests).items()}
    good = [k for k in requests if isinstance(ours[k], dict) and isinstance(theirs[k], dict)]
    rows = {k: (claims(theirs[k], lambda f: fits(k, f)), claims(ours[k], lambda f: fits(k, f))) for k in good}
    talk = {k: question(first, requests[k]['messages'][0]['content'], rows[k][0] + rows[k][1]) for k in good if any(rows[k])}
    judge = pool(paid, talk)
    also = pool(lambda p: ask(second, p), {k: question(first, requests[k]['messages'][0]['content'], rows[k][1]) for k in talk if rows[k][1]})
    out = {k: ours[k] if not isinstance(ours[k], dict) else theirs[k] for k in requests if k not in good}
    for k in good:
        bad = next((v for v in (judge.get(k), also.get(k)) if isinstance(v, Exception)), None)
        yes = confirmed(rows[k][0] + rows[k][1], judge.get(k))
        out[k] = bad or {'score': min(ours[k]['score'], theirs[k]['score']),
                         'defects': [d for d in rows[k][0] if d in yes] + [d for d in confirmed(rows[k][1], also.get(k)) if d in yes]}
    return out
