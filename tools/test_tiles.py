"""python3 tools/test_tiles.py — the index, the store and the check of the streamed files, with a small tree and a host on 127.0.0.1."""
import contextlib
import http.server
import io
import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import tiles  # noqa: E402


class Host(http.server.BaseHTTPRequestHandler):
    files, short = {}, set()
    protocol_version = 'HTTP/1.1'

    def do_GET(self):
        data = self.files.get(self.path[1:])
        if data is not None and self.path[1:] in self.short:
            data = data[:-1]
        self.send_response(200 if data is not None else 404)
        self.send_header('Content-Length', str(len(data or b'')))
        self.send_header('Cache-Control', 'public, max-age=31536000, immutable')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        if self.command == 'GET':
            self.wfile.write(data or b'')
    do_HEAD = do_GET

    def log_message(self, *_):
        pass


class Tiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = pathlib.Path(tmp.name)
        self.pub, self.store = root / 'web' / 'public', root / 'store'
        (self.pub / 'detail').mkdir(parents=True)
        self.store.mkdir()
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Host)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        Host.files, Host.short = {}, set()
        tiles._local = threading.local()
        for p in (mock.patch.multiple(tiles, ROOT=root, PUB=self.pub, INDEX=root / 'web' / 'tiles.json', STORE=self.store),
                  mock.patch.dict(os.environ, K16_TILES=f'http://127.0.0.1:{server.server_port}'),
                  contextlib.redirect_stdout(io.StringIO())):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)
        self.build({'d_1_1': b'tile', 'd_1_2': b'other', 'n_7_0': b'rooms'})

    def build(self, files):
        for n, data in files.items():
            (self.pub / 'detail' / f'{n}.glb').write_bytes(data)
        names = [p.stem for p in (self.pub / 'detail').iterdir()]
        (self.pub / 'detail.json').write_text(json.dumps({'tiles': {n[2:].replace('_', ','): {} for n in names if n[0] == 'd'}, 'chunks': {n: 1 for n in names if n[0] == 'n'}}))
        tiles.index()
        return tiles.read_index()['files']

    def serve(self, files):
        Host.files = {tiles.remote(n, m): tiles.content(n, m) for n, m in files.items()}

    def test_only_a_new_content_gets_a_new_name(self):
        a = tiles.read_index()['files']
        b = self.build({'d_1_1': b'tile again'})
        self.assertEqual(sorted(k for k in a if a[k] != b[k]), ['detail/d_1_1.glb'])
        self.assertEqual(set(a), {'detail.json', 'detail/d_1_1.glb', 'detail/d_1_2.glb', 'detail/n_7_0.glb'})

    def test_a_file_that_is_not_here_stays_in_the_index(self):
        a = tiles.read_index()['files']
        (self.pub / 'detail' / 'd_1_2.glb').unlink()
        tiles.index()
        self.assertEqual(tiles.read_index()['files'], a)

    def test_pull_from_the_store_and_from_the_host(self):
        files = tiles.read_index()['files']
        self.serve(files)
        for p in (self.pub / 'detail').iterdir():
            p.unlink()
        (self.store / tiles.remote('detail/n_7_0.glb', files['detail/n_7_0.glb'])).unlink()
        tiles.pull(False)
        self.assertEqual((self.pub / 'detail' / 'n_7_0.glb').read_bytes(), b'rooms')
        self.assertEqual((self.pub / 'detail' / 'd_1_1.glb').read_bytes(), b'tile')

    def test_pull_refuses_another_content(self):
        files = tiles.read_index()['files']
        self.serve(files)
        name = tiles.remote('detail/n_7_0.glb', files['detail/n_7_0.glb'])
        Host.files[name] = b'wrong'
        (self.store / name).unlink()
        (self.pub / 'detail' / 'n_7_0.glb').unlink()
        with self.assertRaises(tiles.Fault):
            tiles.pull(False)
        self.assertFalse((self.pub / 'detail' / 'n_7_0.glb').exists())

    def test_sync_goes_back_to_an_older_index_but_keeps_unknown_work(self):
        old = tiles.INDEX.read_text()
        self.build({'d_1_1': b'tile again', 'd_3_3': b'new tile'})
        tiles.INDEX.write_text(old)
        tiles.pull(True)
        self.assertEqual((self.pub / 'detail' / 'd_1_1.glb').read_bytes(), b'tile')
        self.assertFalse((self.pub / 'detail' / 'd_3_3.glb').exists())
        self.assertEqual(sorted(json.loads((self.pub / 'detail.json').read_text())['tiles']), ['1,1', '1,2'])
        (self.pub / 'detail' / 'd_1_1.glb').write_bytes(b'built a moment ago')
        with self.assertRaises(tiles.Fault):
            tiles.pull(True)
        self.assertEqual((self.pub / 'detail' / 'd_1_1.glb').read_bytes(), b'built a moment ago')

    def test_verify_finds_a_missing_and_a_cut_file(self):
        files = tiles.read_index()['files']
        self.serve(files)
        tiles.verify(everything=True)
        tiles.verify()
        name = tiles.remote('detail/d_1_2.glb', files['detail/d_1_2.glb'])
        Host.short = {name}
        with self.assertRaisesRegex(tiles.Fault, 'd_1_2'):
            tiles.verify()
        del Host.files[name]
        with self.assertRaisesRegex(tiles.Fault, '404'):
            tiles.verify()

    def test_push_refuses_files_without_an_index(self):
        (self.pub / 'detail.json').write_text('{"tiles": {}, "chunks": {}}')
        with mock.patch.object(tiles, 'ssh', side_effect=AssertionError('no call to the host')), self.assertRaises(tiles.Fault):
            tiles.push(False)

    def test_join_of_two_branches(self):
        old = {'a': '1', 'b': '1', 'c': '1', 'd': '1'}
        self.assertEqual(tiles.join(old, {'a': '2', 'b': '1', 'c': '1', 'd': '1', 'n': '1'}, {'a': '1', 'b': '3', 'd': '1'}), ({'a': '2', 'b': '3', 'd': '1', 'n': '1'}, []))
        self.assertEqual(tiles.join(old, {**old, 'a': '2'}, {**old, 'a': '3'})[1], ['a'])
        self.assertEqual(tiles.join(old, {'b': '1', 'c': '1', 'd': '1'}, {**old, 'a': '3'})[1], ['a'])


if __name__ == '__main__':
    unittest.main(warnings='ignore')
