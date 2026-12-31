#!/usr/bin/env python3
"""The only door to the Anthropic API of the detail pipeline: it counts the money before a request leaves.

The key is `ANTHROPIC_KEY` of `<workspace>/.env`. The ledger `<workspace>/.street/ledger.jsonl` (not in git) has one
JSON row for each event: `hold` = the upper estimate of a request that is about to leave, `call` = what an answer cost,
`release` = the end of a hold (its request was refused, or all its answers are in `call` rows). A process that dies
between them leaves its hold: the money may be spent, so it stays counted.
    api.py                      prints the sums of the ledger
    K16_API_LIMIT=5 ...         a lower total limit for one run (it can only lower it)
"""
import base64, collections, contextlib, fcntl, io, json, math, os, sys, time, uuid

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SPACE = os.path.dirname(ROOT)
STREET = os.path.join(SPACE, '.street')
LEDGER = os.path.join(STREET, 'ledger.jsonl')
ENV = os.path.join(SPACE, '.env')
TOTAL_LIMIT, BLOCK_LIMIT = 330.0, 12.0
SCOUT, SURVEY, HERO, CODE = 'claude-haiku-5-5', 'claude-sonnet-5-5', 'claude-opus-5-5', 'claude-opus-5-6'
PRICE = {SCOUT: (0.1, 0.5), SURVEY: (2.0, 10.0), HERO: (4.0, 20.0), CODE: (4.0, 20.0)}       # USD per million tokens: input, output (Haiku: prompts up to 100k tokens)
READ = {SCOUT: 0.1}                                                      # a cache hit against the input price; the 5.5 and 5.6 models: 0.05
BATCH, CACHE_WRITE = 0.5, 1.25
SEARCH = 0.01                                                            # USD for one web search of the server tool


class BudgetExceeded(RuntimeError):
    pass


class Refused(RuntimeError):
    """The model gave no usable answer (cut at max_tokens, or a refusal). The call is in the ledger."""


def picture(path, side=1365):
    """An image file as a content block, at most `side` px wide or high."""
    from PIL import Image
    im = Image.open(path).convert('RGB')
    im.thumbnail((side, side))
    buf = io.BytesIO()
    im.save(buf, 'WEBP', quality=82)
    return {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/webp', 'data': base64.b64encode(buf.getvalue()).decode()}}


LOOSE = 'Answer with one JSON object and nothing else. It must fit this JSON schema:'


def request(model, system, content, max_tokens, schema=None, effort=None, loose=False):
    """The parameters of `messages.create`. `content`: a string, a list of content blocks, or a list of messages.
    loose: the schema goes as text, for one that the API refuses as too large; the caller checks the answer."""
    if schema and loose:
        from schema import for_api
        system, schema = f'{system}\n{LOOSE}\n{json.dumps(for_api(schema), ensure_ascii=False)}', None
    p = {'model': model, 'max_tokens': max_tokens,
         'system': [{'type': 'text', 'text': system, 'cache_control': {'type': 'ephemeral'}}],
         'messages': content if isinstance(content, list) and content and 'role' in content[0] else [{'role': 'user', 'content': content}]}
    out = {}
    if schema:
        from schema import for_api
        out['format'] = {'type': 'json_schema', 'schema': for_api(schema)}
    if effort:
        out['effort'] = effort
    if out:
        p['output_config'] = out
    return p


def _tokens(node):
    """An upper estimate: 2 bytes of text per token; an image by its area."""
    if isinstance(node, dict):
        if node.get('type') == 'image':
            from PIL import Image
            w, h = Image.open(io.BytesIO(base64.b64decode(node['source']['data']))).size
            return math.ceil(w * h / 750 * 1.3) + 50
        return 4 + sum(_tokens(k) + _tokens(v) for k, v in node.items())
    if isinstance(node, (list, tuple)):
        return 2 + sum(_tokens(v) for v in node)
    return math.ceil(len(str(node).encode()) / 2) + 1


def estimate(params, batch=False):
    pin, pout = PRICE[params['model']]
    return (_tokens(params) * pin * CACHE_WRITE + params['max_tokens'] * pout) / 1e6 * (BATCH if batch else 1)


def cost(model, usage, batch=False):
    pin, pout = PRICE[model]
    get = lambda k: getattr(usage, k, None) or 0
    usd = (get('input_tokens') * pin + get('cache_creation_input_tokens') * pin * CACHE_WRITE
           + get('cache_read_input_tokens') * pin * READ.get(model, 0.05) + get('output_tokens') * pout) / 1e6
    found = getattr(getattr(usage, 'server_tool_use', None), 'web_search_requests', None) or 0
    return usd * (BATCH if batch else 1) + found * SEARCH


class Api:
    def __init__(self, ledger=LEDGER, client=None, total=None, block=BLOCK_LIMIT):
        self.path, self._client = ledger, client
        self.total = min(TOTAL_LIMIT, total if total is not None else float(os.environ.get('K16_API_LIMIT', TOTAL_LIMIT)))
        self.block = min(BLOCK_LIMIT, block)
        os.makedirs(os.path.dirname(os.path.abspath(ledger)), exist_ok=True)

    # ---- the ledger

    @contextlib.contextmanager
    def _open(self):
        with open(self.path, 'a+', encoding='utf-8') as f:
            fcntl.flock(f, fcntl.LOCK_EX)           # two processes must not both see the last dollar
            f.seek(0)
            yield f, [json.loads(line) for line in f if line.strip()]

    @staticmethod
    def _sum(rows, block=None):
        done = {r['hold'] for r in rows if r['type'] == 'release'}
        paid = collections.Counter()                # a hold that is still open counts only what is not in `call` rows yet
        usd = 0.0
        for r in rows:
            if r['type'] == 'call':
                paid[r.get('hold')] += r['usd']
                if block in (None, r['block']):
                    usd += r['usd']
        for r in rows:
            if r['type'] == 'hold' and r['id'] not in done and block in (None, r['block']):
                usd += max(0.0, r['usd'] - paid[r['id']])
        return usd

    def spent(self, block=None):
        with self._open() as (_, rows):
            return self._sum(rows, block)

    @staticmethod
    def _write(f, row):
        f.write(json.dumps({'t': time.strftime('%Y-%m-%dT%H:%M:%S'), **row}, ensure_ascii=False) + '\n')
        f.flush()

    def _hold(self, usd, block, task):
        with self._open() as (f, rows):
            for name, limit, have in (('total', self.total, self._sum(rows)), (f'block {block}', self.block, self._sum(rows, block))):
                if have + usd > limit:
                    raise BudgetExceeded(f'{name}: ${have:.4f} spent + at most ${usd:.4f} is over ${limit:.2f}')
            hold = uuid.uuid4().hex[:12]
            self._write(f, {'type': 'hold', 'id': hold, 'block': block, 'task': task, 'usd': usd})
            return hold

    def _release(self, hold):
        with self._open() as (f, _):
            self._write(f, {'type': 'release', 'hold': hold})

    def _call(self, hold, block, task, model, message, batch):
        u = message.usage
        usd = cost(model, u, batch)
        with self._open() as (f, _):
            self._write(f, {'type': 'call', 'hold': hold, 'block': block, 'task': task, 'model': model, 'batch': batch,
                            'in': u.input_tokens, 'out': u.output_tokens, 'cache_write': getattr(u, 'cache_creation_input_tokens', 0) or 0,
                            'cache_read': getattr(u, 'cache_read_input_tokens', 0) or 0, 'usd': round(usd, 6), 'msg': message.id})
        return usd

    # ---- the requests

    @property
    def client(self):
        if self._client is None:
            import anthropic
            key = next((line.split('=', 1)[1].strip().strip('"\'') for line in open(ENV, encoding='utf-8')
                        if line.startswith('ANTHROPIC_KEY=')), None)
            if not key:
                sys.exit(f'no ANTHROPIC_KEY in {ENV}')
            self._client = anthropic.Anthropic(api_key=key, max_retries=4)      # the SDK repeats 429, 5xx and 529 only with a pause
        return self._client

    def ask(self, params, block, task):
        """One request now. Returns the text of the answer, or the parsed JSON when a schema was given."""
        import anthropic
        hold = self._hold(estimate(params), block, task)
        try:
            m = self.client.messages.create(**params, timeout=600)
        except anthropic.APIStatusError:
            self._release(hold)                     # refused: nothing was generated
            raise
        self._call(hold, block, task, params['model'], m, False)
        self._release(hold)
        return self.answer(params, m)

    def turn(self, params, block, task, most=None):
        """One turn of a talk with tools: the message itself. `most`: the largest sum of this talk so far plus this turn (USD)."""
        import anthropic
        hold = self._hold(min(estimate(params), most) if most else estimate(params), block, task)
        try:
            m = self.client.messages.create(**params, timeout=600)
        except anthropic.APIStatusError:
            self._release(hold)
            raise
        usd = self._call(hold, block, task, params['model'], m, False)
        self._release(hold)
        return m, usd

    @staticmethod
    def answer(params, m):
        if m.stop_reason not in ('end_turn', 'stop_sequence'):
            raise Refused(f'stop_reason {m.stop_reason}')
        text = ''.join(b.text for b in m.content if b.type == 'text')
        if LOOSE in params['system'][0]['text']:
            return json.loads(text[text.index('{'):text.rindex('}') + 1])          # without the fence that some models put round it
        return json.loads(text) if 'format' in params.get('output_config', {}) else text

    def batch(self, requests, block, task, poll=20, patience=None):
        """{custom id: params} through the Batch API (half price). Returns {custom id: answer or an Exception}.

        The id of a batch that waits is in `.street/batches/`: a second run with the same requests takes it up again.
        `patience` (s, or K16_PATIENCE): a batch that is older is cancelled (what it did not answer costs nothing) and the rest
        is asked directly, at the full price; each such answer is kept beside the note, so no crash pays for it twice."""
        import anthropic, hashlib
        if not requests:
            return {}
        folder = os.path.join(os.path.dirname(os.path.abspath(self.path)), 'batches')
        os.makedirs(folder, exist_ok=True)
        key = hashlib.sha1(json.dumps(requests, sort_keys=True).encode()).hexdigest()[:16]
        note = os.path.join(folder, f'{key}.json')
        if os.path.exists(note):
            job = json.load(open(note, encoding='utf-8'))
        else:
            hold = self._hold(sum(estimate(p, True) for p in requests.values()), block, task)
            try:
                b = self.client.messages.batches.create(requests=[{'custom_id': k, 'params': p} for k, p in requests.items()])
            except anthropic.APIStatusError:
                self._release(hold)
                raise
            job = {'batch': b.id, 'hold': hold, 'block': block, 'task': task, 'ids': list(requests)}
            json.dump(job, open(note, 'w', encoding='utf-8'))
        patience = patience if patience is not None else float(os.environ.get('K16_PATIENCE') or 0)
        while (b := self.client.messages.batches.retrieve(job['batch'])).processing_status != 'ended':
            if patience and b.processing_status == 'in_progress' and time.time() - b.created_at.timestamp() > patience:
                print(f'the batch is older than {patience / 3600:.1f} h: cancelled, the rest is asked directly', flush=True)
                self.client.messages.batches.cancel(job['batch'])
            time.sleep(poll)
        with self._open() as (_, rows):
            booked = {r['msg'] for r in rows if r['type'] == 'call'}
            released = any(r['type'] == 'release' and r['hold'] == job['hold'] for r in rows)
        out, late = {}, []
        for r in self.client.messages.batches.results(job['batch']):
            if r.result.type in ('canceled', 'expired') and patience:
                late.append(r.custom_id)
                continue
            if r.result.type != 'succeeded':
                out[r.custom_id] = Refused(str(getattr(r.result, 'error', r.result.type))[:400])
                continue
            m = r.result.message
            if m.id not in booked:
                self._call(job['hold'], block, task, requests[r.custom_id]['model'], m, True)
            try:
                out[r.custom_id] = self.answer(requests[r.custom_id], m)
            except (Refused, ValueError) as e:
                out[r.custom_id] = e
        if not released:
            self._release(job['hold'])
        if late:
            kept = note[:-5] + '.direct.json'
            have = json.load(open(kept, encoding='utf-8')) if os.path.exists(kept) else {}
            for k in late:
                if k not in have:
                    try:
                        have[k] = self.ask(requests[k], block, task)
                    except (Refused, ValueError) as e:
                        out[k] = e
                        continue
                    with open(kept + '.new', 'w', encoding='utf-8') as f:
                        json.dump(have, f, ensure_ascii=False)
                    os.replace(kept + '.new', kept)
                out[k] = have[k]
        return out


def main():
    api = Api()
    with api._open() as (_, rows):
        blocks = sorted({r['block'] for r in rows if 'block' in r})
        for b in blocks:
            tasks = collections.Counter()
            for r in rows:
                if r['type'] == 'call' and r['block'] == b:
                    tasks[r['task']] += r['usd']
            print(f'{b:12} ${api._sum(rows, b):8.4f}  ' + ', '.join(f'{k} ${v:.4f}' for k, v in tasks.items()))
        print(f'{"total":12} ${api._sum(rows):8.4f}  of ${api.total:.2f}')


if __name__ == '__main__':
    main()
