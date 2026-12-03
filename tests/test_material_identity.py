from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from core.material_identity import (group_material_content, parse_material_pair_assessment,
                                    assess_material_pair, assess_material_pairs, PAIR_SYSTEM_PROMPT)
from core.exceptions import LLMError
from core.model_usage import UsageRecordingError


def material(identifier, text, **updates):
    return dict(id=identifier, read_text=text, read_status='ready', **updates)


class MaterialContentTests(unittest.TestCase):
    def test_exact_full_body_groups_keep_every_id_and_do_not_mutate(self):
        items = [material('a', '青岛看海。', title='原文'),
                 material('b', '杭州散步。'),
                 material('c', '青岛看海。', title='不同标题', url='https://example.com/c')]
        before = deepcopy(items)
        result = group_material_content(items)
        self.assertEqual([(g.material_ids, g.evidence) for g in result.groups],
                         [(('a', 'c'), 'exact_body'), (('b',), 'unresolved')])
        self.assertEqual(items, before)
        self.assertEqual(result.excluded, [])

    def test_fragments_whitespace_and_same_place_do_not_prove_identity_or_independence(self):
        texts = ['青岛看海。晚上散步。', '青岛看海。', ' 青岛看海。', '青岛看海。适合清晨。']
        result = group_material_content([material(str(i), text) for i, text in enumerate(texts)])
        self.assertEqual([g.material_ids for g in result.groups], [(str(i),) for i in range(4)])
        self.assertTrue(all(g.evidence == 'unresolved' for g in result.groups))

    def test_unread_failed_and_empty_bodies_are_excluded(self):
        items = [dict(id='a', read_status='unread', read_text='相同'),
                 dict(id='b', read_status='failed', read_text='相同'),
                 material('c', ' '), material('d', '相同')]
        result = group_material_content(items)
        self.assertEqual([g.material_ids for g in result.groups], [('d',)])
        self.assertEqual([(e.material_id, e.reason) for e in result.excluded],
                         [('a', 'unread'), ('b', 'read_failed'), ('c', 'empty_read_text')])

    def test_empty_and_invalid_ids(self):
        self.assertEqual(group_material_content([]).groups, [])
        for ids in [('a', 'a'), ('',), (None,)]:
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                group_material_content([material(identifier, '正文') for identifier in ids])


class MaterialPairAssessmentTests(unittest.TestCase):
    def setUp(self):
        self.left = material('a', '小麦岛清晨人少。沿海步行。')
        self.right = material('b', '小麦岛傍晚拍落日。沿海步行。')

    def parse(self, status, left_quotes, right_quotes):
        return parse_material_pair_assessment(json.dumps(dict(
            status=status, left_quotes=left_quotes, right_quotes=right_quotes)), self.left, self.right)

    def test_statuses_preserve_input_ids_and_quotes_without_mutation(self):
        before = deepcopy((self.left, self.right))
        for status in ('same_article', 'distinct_information'):
            result = self.parse(status, ['小麦岛清晨人少。'], ['小麦岛傍晚拍落日。'])
            self.assertEqual((result.left_id, result.right_id, result.status), ('a', 'b', status))
            self.assertEqual(result.left_quotes, ('小麦岛清晨人少。',))
        result = self.parse('uncertain', [], [])
        self.assertEqual(result.left_quotes, ())
        self.assertEqual((self.left, self.right), before)
        # A valid same_article claim above is not proof that different text is a reprint.

    def test_forged_swapped_or_missing_evidence_is_rejected(self):
        for status, left, right in [
            ('same_article', ['小麦岛傍晚拍落日。'], ['小麦岛傍晚拍落日。']),
            ('distinct_information', ['改写'], ['沿海步行。']),
            ('same_article', ['小麦岛清晨人少。', '虚构'], ['沿海步行。']),
            ('same_article', [], ['沿海步行。']),
            ('uncertain', ['沿海步行。'], []),
        ]:
            with self.subTest(status=status, left=left), self.assertRaises(ValueError):
                self.parse(status, left, right)

    def test_invalid_schema_and_duplicate_keys_are_rejected(self):
        for raw in (None, '[]', '{', '{}',
                    '{"status":"uncertain","status":"uncertain","left_quotes":[],"right_quotes":[]}',
                    '{"status":"uncertain","left_quotes":[],"right_quotes":[],"left_id":"forged"}',
                    '{"status":"independent","left_quotes":[],"right_quotes":[]}',
                    '{"status":"uncertain","left_quotes":"","right_quotes":[]}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_material_pair_assessment(raw, self.left, self.right)

    def test_same_id_or_unread_body_cannot_be_assessed(self):
        raw = '{"status":"uncertain","left_quotes":[],"right_quotes":[]}'
        for updates in ({'id': 'a'}, {'id': ''}, {'read_status': 'failed'},
                        {'read_status': 'unread'}, {'read_text': ' '}):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                parse_material_pair_assessment(raw, self.left, {**self.right, **updates})


class MaterialPairFlowTests(unittest.TestCase):
    def setUp(self):
        self.left = material('a', '清晨看海。', title='早游')
        self.right = material('b', '傍晚拍照。', title='晚游')
        self.llm = Mock()
        self.llm.generate.return_value = json.dumps(dict(status='distinct_information',
            left_quotes=['清晨看海。'], right_quotes=['傍晚拍照。']))

    def run_pair(self, **limits):
        return assess_material_pair(self.left, self.right, self.llm,
            **dict(max_calls=1, max_input_chars=20000, max_output_chars=4000) | limits)

    def test_single_call_contains_full_bodies_and_preserves_inputs(self):
        before = deepcopy((self.left, self.right))
        result = self.run_pair()
        self.assertEqual(result.assessment.status, 'distinct_information')
        self.assertIsNone(result.reason)
        self.llm.generate.assert_called_once()
        call = self.llm.generate.call_args
        self.assertEqual(json.loads(call.args[0][0].content), {
            'left': {'title': '早游', 'read_text': '清晨看海。'},
            'right': {'title': '晚游', 'read_text': '傍晚拍照。'}})
        self.assertEqual(call.kwargs['system_prompt'], PAIR_SYSTEM_PROMPT)
        self.assertEqual((self.left, self.right), before)

    def test_unread_and_zero_budget_do_not_call_model(self):
        self.assertEqual(self.run_pair(max_calls=0).reason, 'pair_call_limit')
        self.right['read_status'] = 'failed'
        result = self.run_pair()
        self.assertEqual(result.reason, 'pair_not_readable')
        self.assertEqual([(e.material_id, e.reason) for e in result.excluded], [('b', 'read_failed')])
        self.llm.generate.assert_not_called()

    def test_exact_input_boundary_and_long_output(self):
        self.run_pair()
        size = len(self.llm.generate.call_args.args[0][0].content) + len(PAIR_SYSTEM_PROMPT)
        self.llm.reset_mock()
        self.assertEqual(self.run_pair(max_input_chars=size - 1).reason, 'pair_input_too_long')
        self.llm.generate.assert_not_called()
        self.assertIsNotNone(self.run_pair(max_input_chars=size).assessment)
        output_size = len(self.llm.generate.return_value)
        self.assertIsNotNone(self.run_pair(max_output_chars=output_size).assessment)
        self.assertEqual(self.run_pair(max_output_chars=output_size - 1).reason, 'pair_output_too_long')

    def test_failure_invalid_and_uncertain_remain_distinct(self):
        self.llm.generate.side_effect = LLMError('synthetic')
        self.assertEqual(self.run_pair().reason, 'pair_failed')
        self.llm.generate.assert_called_once()
        self.llm.generate.side_effect = None
        for raw in ('{}', None, '{"status":"same_article","left_quotes":["伪造"],"right_quotes":["傍晚拍照。"]}'):
            self.llm.generate.return_value = raw
            self.assertEqual(self.run_pair().reason, 'invalid_pair_output')
        self.llm.generate.return_value = '{"status":"uncertain","left_quotes":[],"right_quotes":[]}'
        self.assertEqual(self.run_pair().assessment.status, 'uncertain')

    def test_ledger_failure_propagates_and_invalid_limits_fail_before_call(self):
        for limits in ({'max_calls': 2}, {'max_calls': True}, {'max_input_chars': 0},
                       {'max_output_chars': 1.5}):
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                self.run_pair(**limits)
        self.llm.generate.assert_not_called()
        self.llm.generate.side_effect = UsageRecordingError('开始', 'synthetic')
        with self.assertRaises(UsageRecordingError):
            self.run_pair()


class MaterialPairBatchTests(unittest.TestCase):
    def setUp(self):
        self.items = [material('a', '清晨看海。'), material('b', '傍晚拍照。'),
                      material('c', '当地海鲜。')]
        self.llm = Mock()
        self.llm.generate.return_value = json.dumps(dict(
            status='uncertain', left_quotes=[], right_quotes=[]))

    def run_batch(self, **limits):
        return assess_material_pairs(self.items, self.llm,
            **dict(max_calls=3, max_input_chars=20000, max_output_chars=4000) | limits)

    def test_every_pair_once_in_order_preserves_ids_bodies_and_inputs(self):
        self.items[2]['read_text'] = self.items[0]['read_text']
        before = deepcopy(self.items)
        statuses = ['distinct_information', 'same_article', 'uncertain']
        self.llm.generate.side_effect = [json.dumps(dict(
            status='distinct_information', left_quotes=['清晨看海。'], right_quotes=['傍晚拍照。'])),
            json.dumps(dict(status='same_article', left_quotes=['清晨看海。'], right_quotes=['清晨看海。'])),
            self.llm.generate.return_value]
        result = self.run_batch()
        self.assertEqual([(p.left_id, p.right_id) for p in result.pairs],
                         [('a', 'b'), ('a', 'c'), ('b', 'c')])
        self.assertEqual(result.attempted_calls, 3)
        self.assertEqual(self.llm.generate.call_count, 3)
        for pair, call, status in zip(result.pairs, self.llm.generate.call_args_list, statuses):
            payload = json.loads(call.args[0][0].content)
            for side, identifier in [('left', pair.left_id), ('right', pair.right_id)]:
                original = next(item for item in self.items if item['id'] == identifier)
                self.assertEqual(payload[side]['read_text'], original['read_text'])
            self.assertEqual(pair.result.assessment.status, status)
            self.assertEqual((pair.result.assessment.left_id, pair.result.assessment.right_id),
                             (pair.left_id, pair.right_id))
        self.assertEqual(self.items, before)
        self.assertEqual(result.excluded, ())

    def test_zero_and_one_call_limits_keep_unattempted_pairs(self):
        zero = self.run_batch(max_calls=0)
        self.assertEqual(zero.attempted_calls, 0)
        self.assertEqual([p.result.reason for p in zero.pairs], ['pair_call_limit'] * 3)
        self.llm.generate.assert_not_called()
        one = self.run_batch(max_calls=1)
        self.assertEqual(one.attempted_calls, 1)
        self.llm.generate.assert_called_once()
        self.assertEqual([p.result.reason for p in one.pairs],
                         [None, 'pair_call_limit', 'pair_call_limit'])

    def test_oversized_pairs_do_not_spend_budget_for_later_short_pair(self):
        self.items[0]['read_text'] = '长' * 20000
        result = self.run_batch(max_calls=1)
        self.assertEqual(result.attempted_calls, 1)
        self.llm.generate.assert_called_once()
        self.assertEqual([p.result.reason for p in result.pairs],
                         ['pair_input_too_long', 'pair_input_too_long', None])
        self.assertEqual(result.pairs[2].result.assessment.status, 'uncertain')

    def test_call_failure_stops_and_ledger_failure_propagates(self):
        for failure_index in (0, 1):
            self.llm.reset_mock()
            self.llm.generate.side_effect = ([self.llm.generate.return_value] * failure_index
                                             + [LLMError('synthetic')])
            result = self.run_batch()
            self.assertEqual(result.attempted_calls, failure_index + 1)
            self.assertEqual(self.llm.generate.call_count, failure_index + 1)
            self.assertEqual([p.result.reason for p in result.pairs],
                             [None] * failure_index + ['pair_failed']
                             + ['pair_not_run_after_failure'] * (2 - failure_index))
        self.llm.reset_mock()
        self.llm.generate.side_effect = UsageRecordingError('开始', 'synthetic')
        with self.assertRaises(UsageRecordingError):
            self.run_batch()
        self.llm.generate.assert_called_once()

    def test_invalid_and_long_outputs_consume_calls_without_hiding_other_pairs(self):
        self.llm.generate.side_effect = ['{}', 'x' * 4001, self.llm.generate.return_value]
        result = self.run_batch()
        self.assertEqual(result.attempted_calls, 3)
        self.assertEqual([p.result.reason for p in result.pairs],
                         ['invalid_pair_output', 'pair_output_too_long', None])

    def test_unread_exclusion_and_empty_or_single_readable_input_never_call(self):
        self.items.extend([dict(id='d', read_status='unread'),
                           dict(id='e', read_status='failed'), material('f', ' ')])
        result = self.run_batch()
        self.assertEqual(len(result.pairs), 3)
        self.assertEqual([(e.material_id, e.reason) for e in result.excluded],
                         [('d', 'unread'), ('e', 'read_failed'), ('f', 'empty_read_text')])
        self.llm.reset_mock()
        for items in ([], self.items[:1], self.items[3:], self.items[2:]):
            self.items = items
            result = self.run_batch()
            self.assertEqual(result.pairs, ())
            self.assertEqual(result.attempted_calls, 0)
        self.llm.generate.assert_not_called()

    def test_invalid_limits_or_duplicate_ids_fail_before_any_call(self):
        for limits in ({'max_calls': -1}, {'max_calls': True}, {'max_calls': 1.5},
                       {'max_input_chars': 0}, {'max_output_chars': False}):
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                self.run_batch(**limits)
        for ids in (('a', 'a'), ('a', ''), ('a', None)):
            self.items = [material(identifier, '正文') for identifier in ids]
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                self.run_batch()
        self.items = []
        with self.assertRaises(ValueError):
            self.run_batch(max_calls=-1)
        self.llm.generate.assert_not_called()
