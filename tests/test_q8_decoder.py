import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import mlx.core as mx
from mlx_vlm.models.cache import KVCache

from benchmarks.q8_decoder import SequenceKV, greedy_tokens


class SequenceCacheTests(unittest.TestCase):
    def test_append_trim_and_restore_match_head_major_cache(self):
        stock, candidate = KVCache(), SequenceKV()
        stock.step = candidate.step = 4
        for count in (3, 1, 2, 5):
            keys = mx.arange(2 * count * 3).reshape(1, 2, count, 3) + stock.offset
            values = keys[..., :2]
            expected = stock.update_and_fetch(keys, values)
            actual = candidate.update_and_fetch(keys, values)
            for left, right in zip(expected, actual):
                self.assertTrue(mx.array_equal(left, right).item())
            self.assertEqual(stock.offset, candidate.offset)
            if count == 2:
                stock.trim(3)
                candidate.trim(3)
                copy = SequenceKV()
                copy.state = candidate.state
                self.assertEqual(copy.offset, candidate.offset)
                candidate = copy

    def test_greedy_termination_and_prefetch(self):
        for predictions, limit, expected, calls in [
            ([1, 4], 5, [1], 2),
            ([3, 4, 1], 2, [3, 4], 2),
            ([3], 1, [3], 1),
        ]:
            with self.subTest(predictions=predictions, limit=limit):
                forward = Mock(return_value=mx.zeros((1, 1, 2)))
                model = SimpleNamespace(
                    model=SimpleNamespace(layers=[None], language_model=SimpleNamespace(model=forward)),
                    input_ids=mx.array([[0]]), _embed=lambda _: mx.zeros((1, 1, 2)), eos=1,
                    greedy_head=Mock(side_effect=[mx.array([i]) for i in predictions]),
                )
                self.assertEqual(list(greedy_tokens(model, None, limit)), expected)
                self.assertEqual(forward.call_count, calls)
                self.assertIsInstance(forward.call_args.kwargs["cache"][0], SequenceKV)
