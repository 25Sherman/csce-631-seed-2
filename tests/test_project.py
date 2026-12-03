"""All tests deny socket connections; fake gateway responses never leave this process."""
from copy import deepcopy
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from analysis import bootstrap, metrics, references, validate_state
from experiment import collect, parse_action, read, request
from games import GAMES, equilibria, messages


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.block = patch.object(socket.socket, "connect", side_effect=AssertionError("Network forbidden in tests"))
        self.block.start()
        self.addCleanup(self.block.stop)
        scratch = ROOT / 'results' / '.test-tmp'
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)
        self.c = deepcopy(read(ROOT / "config.json"))
        self.c.update(sessions=1, fallback_sessions=1, bootstrap_samples=100, delay_seconds=0)
        self.c.update(max_attempts_per_decision=2, attempt_budget=2640, total_budget_usd=20, retry_errors=False)
        for m in self.c["models"]:
            m.update(input_usd_per_million=1, output_usd_per_million=5)

    @staticmethod
    def fake(prompt, model, c):
        action = "COOPERATE" if "Prisoner's Dilemma" in prompt[0]["content"] else "STAG"
        return {"text": "ACTION: " + action, "finish_reason": "stop", "usage": None, "returned_models": [model["id"]]}

    def test_exact_equilibria_and_payoffs(self):
        self.assertEqual(equilibria(GAMES['pd']), [(0., 0.)])
        self.assertEqual(equilibria(GAMES['stag']), [(1., 1.), (0., 0.), (.75, .75)])
        m = metrics([[0, 0]]*30, GAMES['pd'])
        self.assertEqual(m['payoff'], 3)
        self.assertEqual(m['tail_product_nash_gap'], 2)
        self.assertEqual(m['tail_cce_gap'], 2)
        self.assertEqual(metrics([[1, 1]]*30, GAMES['pd'])['tail_nash_tv'], 0)

    def test_joint_stability_detects_marginal_aliasing(self):
        h = [[0, 0], [1, 1]]*5 + [[0, 1], [1, 0]]*5 + [[0, 0], [1, 1]]*5
        m = metrics(h, GAMES['pd'])
        self.assertEqual(m['stable'], 0)
        self.assertEqual(m['max_window_tv'], 1)

    def test_tolerance_boundary_and_cycle(self):
        h = [[0, 0]]*10 + [[0, 0]]*9 + [[1, 1]] + [[0, 0]]*8 + [[1, 1]]*2
        self.assertEqual(metrics(h, GAMES['pd'])['stable'], 1)
        m = metrics([[0, 0], [1, 1]]*15, GAMES['pd'])
        self.assertEqual(m['stable'], 1)
        self.assertEqual(m['exact_period'], 2)

    def test_strict_parser(self):
        self.assertEqual(parse_action(' ACTION: defect\n', GAMES['pd']), 1)
        for bad in ('COOPERATE', 'ACTION: COOPERATE\nACTION: DEFECT', 'ACTION: STAG', 'maybe ACTION: DEFECT'):
            with self.assertRaises(ValueError):
                parse_action(bad, GAMES['pd'])

    def test_bootstrap_is_session_level_reproducible(self):
        a = bootstrap([0., 1., .5], 1000, 631)
        self.assertEqual(a, bootstrap([0., 1., .5], 1000, 631))
        self.assertEqual(a['mean'], .5)
        self.assertEqual(a['n'], 3)
        self.assertLess(a['low'], a['high'])

    def test_full_history_and_player_identity(self):
        h = [[0, 1]]*29
        p = messages(GAMES['pd'], h, 1, 30)
        self.assertIn('Round 30/30. You are Player 2.', p[1]['content'])
        self.assertIn('29: COOPERATE, DEFECT; 0, 5', p[1]['content'])

    def test_resume_after_one_player_does_not_repeat_or_leak(self):
        a = collect(ROOT, self.out, self.c, 'live', max_calls=1, call=self.fake)
        self.assertFalse(a['complete'])
        self.assertEqual(len(a['attempts']), 1)
        self.assertEqual(next(iter(a['sessions'].values()))['history'], [])
        b = collect(ROOT, self.out, self.c, 'live', max_calls=1000, call=self.fake)
        self.assertTrue(b['complete'])
        self.assertEqual(len(b['attempts']), 240)
        self.assertEqual(b['attempts'][0]['messages'][1]['content'].split('Entire prior history:')[1],
                         b['attempts'][1]['messages'][1]['content'].split('Entire prior history:')[1])
        validate_state(b)
        self.assertEqual(collect(ROOT, self.out, self.c, 'live', call=self.fake), b)

    def test_resume_rejects_protocol_change(self):
        collect(ROOT, self.out, self.c, 'live', max_calls=1, call=self.fake)
        self.c['temperature'] = .5
        with self.assertRaises(ValueError):
            collect(ROOT, self.out, self.c, 'live', call=self.fake)

    def test_budget_stops_before_network(self):
        def forbidden(*args):
            raise AssertionError('must not be called')
        s = collect(ROOT, self.out, self.c, 'live', spend_limit=.0000001, call=forbidden)
        self.assertEqual(s['attempts'], [])

    def test_invalid_completion_is_saved_not_substituted(self):
        def bad(*args):
            return {'text': 'unclear', 'finish_reason': 'stop', 'usage': None}
        with self.assertRaises(RuntimeError):
            collect(ROOT, self.out, self.c, 'live', call=bad)
        s = read(self.out / 'run.json')
        self.assertEqual(s['attempts'][0]['response']['text'], 'unclear')
        self.assertEqual(next(iter(s['sessions'].values()))['decisions'], {})
        with self.assertRaises(RuntimeError):
            collect(ROOT, self.out, self.c, 'live', call=bad)
        with self.assertRaisesRegex(RuntimeError, 'Attempt limit'):
            collect(ROOT, self.out, self.c, 'live', call=bad)
        self.assertEqual(len(read(self.out / 'run.json')['attempts']), 2)

    def test_demo_is_deterministic_and_no_credentials(self):
        a = collect(ROOT, self.out / 'a', self.c)
        b = collect(ROOT, self.out / 'b', self.c)
        self.assertEqual(a['sessions'], b['sessions'])
        self.assertEqual(a['attempts'], [])
        self.assertEqual(len(a['sessions']), 4)
        validate_state(a)
        self.assertEqual(references(self.c), references(self.c))

    def test_corrupt_history_rejected(self):
        s = collect(ROOT, self.out, self.c)
        next(iter(s['sessions'].values()))['history'][0][0] = 7
        with self.assertRaises(ValueError):
            validate_state(s)

    def test_stream_adapter_with_fake_chunks(self):
        from types import SimpleNamespace as N
        class Stream:
            closed = False
            def __iter__(self):
                yield N(model='example', usage=None, choices=[N(delta=N(content='ACTION: '), finish_reason=None)])
                yield N(model='example', usage=N(model_dump=lambda: {'prompt_tokens': 9, 'completion_tokens': 3}),
                        choices=[N(delta=N(content='DEFECT'), finish_reason='stop')])
            def close(self):
                self.closed = True
        stream = Stream()
        def create(**kwargs):
            self.assertTrue(kwargs['stream'])
            return stream
        client = N(chat=N(completions=N(create=create)))
        result = request(client, [], self.c['models'][0], self.c)
        self.assertEqual(result['text'], 'ACTION: DEFECT')
        self.assertEqual(result['usage']['prompt_tokens'], 9)
        self.assertTrue(stream.closed)


if __name__ == '__main__':
    unittest.main()
