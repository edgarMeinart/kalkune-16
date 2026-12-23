"""python3 tools/test_agent_queue.py — the queue with short times, a fixed machine and its own state directory."""
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import agent_queue as q  # noqa: E402

BIG = {'ram': 32000, 'ram_free': 30000, 'cores': 4, 'vram': 8000, 'vram_free': 8000}       # 4 cores: one place for each resource
WIDE = {**BIG, 'cores': 16}


class Queue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.children = []
        self.addCleanup(lambda: [(p.kill(), p.communicate()) for p in self.children])

    def start(self, *args, machine=BIG, session='', **times):
        times = {'DIR': self.tmp.name + '/q', 'POLL': 0.1, **times}
        code = (f'import sys; sys.path.insert(0, {HERE!r}); import agent_queue as q\nfor k, v in {times!r}.items(): setattr(q, k, v)\n'
                f'q.sample = lambda: dict({machine!r})\ntry: sys.exit(q.main())\nexcept q.Exit as e: print(e.text); sys.exit(e.code)')
        env = {k: v for k, v in os.environ.items() if k not in ('AQ_LEASE', 'PI_TERMINAL_OWNER_PID')}
        p = subprocess.Popen([sys.executable, '-c', code, *args], env={**env, 'PI_SESSION_ID': session}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.children.append(p)
        return p

    def call(self, *args, **kw):
        p = self.start(*args, **kw)
        out = p.communicate(timeout=20)[0]
        return p.returncode, out

    def get(self, name, res='chrome', wait='0', *more, **kw):
        return self.call('acquire', res, '--as', name, '--why', 'test', '--wait', wait, *more, **kw)

    def state(self):
        with open(self.tmp.name + '/q/state.json') as f:
            return json.load(f)

    def until(self, check, limit=10):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if check():
                return
            time.sleep(0.05)
        self.fail('time is over')

    def test_order_of_arrival_is_kept_between_calls(self):
        self.assertEqual(self.get('one')[0], q.DONE)
        self.assertEqual(self.get('two')[0], q.QUEUED)
        self.assertEqual(self.get('three')[0], q.QUEUED)
        self.call('release', '--as', 'one')
        self.assertEqual(self.get('three')[0], q.QUEUED)
        self.assertEqual(self.get('two')[0], q.DONE)

    def test_a_silent_ticket_holds_up_nobody_and_is_dropped(self):
        self.get('one')
        self.get('silent')
        self.call('release', '--as', 'one')
        self.assertEqual(self.get('three', wait='5', ACTIVE=1)[0], q.DONE)
        self.call('status', GRACE=0)
        self.assertEqual(self.state()['tickets'], [])

    def test_an_expired_lease_is_taken_back_with_its_browser_only(self):
        out = self.get('one', TTL=1)[1]
        profile = re.search(r'--user-data-dir=(\S+)', out)[1]
        sleeper = 'import time; time.sleep(60)'
        mine = subprocess.Popen([sys.executable, '-c', sleeper, f'--user-data-dir={profile}'])
        other = subprocess.Popen([sys.executable, '-c', sleeper, f'--user-data-dir={profile}0'])
        self.children += [mine, other]
        self.assertEqual(self.get('two', wait='8')[0], q.DONE)
        self.assertEqual(mine.wait(5), -signal.SIGTERM)
        self.assertIsNone(other.poll())
        self.assertFalse(os.path.exists(profile))
        code, out = self.call('renew', '--as', 'one')
        self.assertEqual(code, q.LOST)
        self.assertIn('taken back', out)

    def test_the_queue_ends_and_a_loop_is_refused(self):
        self.get('one')
        self.assertEqual(self.get('two', wait='5', QUEUE_MAX=1)[0], q.GIVE_UP)
        self.assertEqual(self.get('two', wait='5')[0], q.REFUSED)
        self.assertEqual(self.state()['tickets'], [])

    def test_a_holder_cannot_renew_for_ever_while_another_waits(self):
        self.get('one')
        self.assertEqual(self.call('renew', '--as', 'one', MAX_HOLD=0)[0], q.DONE)
        self.get('two')
        self.assertEqual(self.call('renew', '--as', 'one', MAX_HOLD=0)[0], q.LOST)

    def test_one_lease_for_one_agent_and_one_session_for_one_name(self):
        self.get('one', session='s1')
        self.assertEqual(self.get('one', session='s1')[0], q.DONE)
        self.assertEqual(self.get('one', 'heavy', session='s1')[0], q.REFUSED)
        self.assertEqual(self.get('one', session='s2')[0], q.REFUSED)
        self.assertEqual(len(self.state()['leases']), 1)

    def test_run_returns_the_code_and_frees_the_place(self):
        code = self.call('run', 'heavy', '--as', 'one', '--why', 'test', '--', 'sh', '-c', 'exit 3')[0]
        self.assertEqual((code, self.state()['leases']), (3, []))

    def test_run_stops_a_hanging_command_with_its_detached_child(self):
        t = time.monotonic()
        code = self.call('run', 'heavy', '--as', 'one', '--why', 'test', '--max', '1', '--', 'sh', '-c',
                         f'setsid sh -c "echo \\$\\$ > {self.tmp.name}/pid; exec sleep 60" & sleep 60')[0]
        self.assertEqual(code, 124)
        self.assertLess(time.monotonic() - t, 10)
        with open(self.tmp.name + '/pid') as f:
            self.assertIsNone(q.started(int(f.read())))
        self.assertEqual(self.state()['leases'], [])

    def test_a_killed_wrapper_frees_the_place_and_its_command_stops(self):
        p = self.start('run', 'heavy', '--as', 'one', '--why', 'test', '--', 'sh', '-c', f'echo $$ > {self.tmp.name}/pid; exec sleep 60')
        self.until(lambda: os.path.exists(self.tmp.name + '/pid') and os.path.getsize(self.tmp.name + '/pid'))
        p.kill()
        p.wait()
        self.assertEqual(self.get('two', 'heavy', wait='5')[0], q.DONE)
        with open(self.tmp.name + '/pid') as f:
            self.assertIsNone(q.started(int(f.read())))

    def test_no_lease_inside_a_lease(self):
        me = os.path.join(HERE, 'agent_queue.py')
        code, out = self.call('run', 'heavy', '--as', 'one', '--why', 'test', '--', sys.executable, me, 'acquire', 'chrome', '--as', 'two', '--why', 'test')
        self.assertEqual(code, q.REFUSED, out)

    def test_exclusive_waits_for_all_and_nobody_passes_it(self):
        self.get('one', 'heavy', machine=WIDE)
        bench = self.start('acquire', 'chrome', '--exclusive', '--as', 'bench', '--why', 'test', '--wait', '15', machine=WIDE)
        self.until(lambda: self.state()['tickets'])
        self.assertEqual(self.get('late', machine=WIDE)[0], q.QUEUED)
        self.call('release', '--as', 'one')
        self.assertEqual(bench.wait(10), q.DONE)
        self.assertEqual(self.get('later', 'heavy', machine=WIDE)[0], q.QUEUED)

    def test_twenty_at_once_never_pass_the_capacity(self):
        ps = [self.start('acquire', 'chrome', '--as', f'agent{i}', '--why', 'test', '--wait', '0', machine=WIDE) for i in range(20)]
        codes = [(p.communicate(timeout=30), p.returncode)[1] for p in ps]
        self.assertLessEqual(set(codes), {q.DONE, q.QUEUED})
        self.assertEqual(len(self.state()['leases']), codes.count(q.DONE))
        self.assertLessEqual(codes.count(q.DONE), q.capacity('chrome', WIDE))

    def test_the_places_follow_the_machine(self):
        self.assertEqual(q.capacity('chrome', WIDE), 3)                                    # the VRAM is the limit
        self.assertEqual(q.capacity('chrome', {**WIDE, 'vram': 24000}), 4)                 # the cores
        self.assertEqual(q.capacity('chrome', {**WIDE, 'ram': 4000, 'vram': None}), 1)     # never none
        short = {**WIDE, 'ram_free': 5000}
        self.assertEqual(self.get('one', machine=short)[0], q.QUEUED)
        self.assertEqual(self.get('one', machine=WIDE)[0], q.DONE)
        both = {**WIDE, 'ram_free': 8000}                                                  # the first has not taken its memory yet
        self.assertEqual(self.get('two', machine=both)[0], q.QUEUED)

    def test_a_message_arrives_once(self):
        self.call('tell', 'two', 'port 5190 is mine', '--as', 'one')
        self.assertIn('MESSAGE from one: port 5190 is mine', self.get('two')[1])
        self.assertNotIn('MESSAGE', self.call('renew', '--as', 'two')[1])


if __name__ == '__main__':
    unittest.main()
