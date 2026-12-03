from copy import deepcopy
from datetime import date
import json
import unittest
from unittest.mock import Mock

from core.exceptions import LLMError
from core.material_analysis import analyze_materials
from core.model_usage import UsageRecordingError
from core.trip_models import TripRequest


class MaterialAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.request = TripRequest(destination='青岛', start_date=date(2026, 12, 10), days=3)
        self.items = [dict(id=identifier, title=identifier, url=f'https://example.com/{identifier}',
                           read_text=f'青岛体验{identifier}。', read_status='ready') for identifier in 'abcd']
        self.model = Mock()
        self.model.generate.side_effect = self.answer

    def answer(self, messages, system_prompt):
        payload = json.loads(messages[0].content)
        if 'material' in payload:
            item = payload['material']
            return json.dumps(dict(status='relevant', quotes=[item['read_text']] * 2))
        return json.dumps(dict(status='distinct_information',
            left_quotes=[payload['left']['read_text']], right_quotes=[payload['right']['read_text']]))

    def run_analysis(self, **limits):
        return analyze_materials(self.request, self.items, self.model, **dict(
            max_relevance_calls=4, max_pair_calls=6,
            max_relevance_input_chars=20000, max_relevance_output_chars=4000,
            max_pair_input_chars=20000, max_pair_output_chars=4000) | limits)

    def test_mixed_relevance_scopes_pairs_counts_calls_and_preserves_inputs(self):
        original = self.answer

        def answer(messages, system_prompt):
            payload = json.loads(messages[0].content)
            if 'material' in payload and payload['material']['title'] == 'd':
                return '{"status":"irrelevant","quotes":[]}'
            if 'left' in payload and payload['left']['title'] == 'a' and payload['right']['title'] == 'b':
                return json.dumps(dict(status='same_article',
                    left_quotes=[payload['left']['read_text']], right_quotes=[payload['right']['read_text']]))
            return original(messages, system_prompt)

        self.model.generate.side_effect = answer
        before = deepcopy((self.request, self.items))
        result = self.run_analysis()
        self.assertEqual((result.relevance_calls, result.pair_calls), (4, 3))
        self.assertEqual(self.model.generate.call_count, 7)
        self.assertEqual(result.pair_batch.attempted_calls, 3)
        self.assertEqual(result.count.independent_count, 2)
        self.assertEqual(len(result.retrieval.snippets), 6)
        self.assertEqual([(p.left_id, p.right_id) for p in result.pair_batch.pairs],
                         [('a', 'b'), ('a', 'c'), ('b', 'c')])
        self.assertEqual([(e.material_id, e.reason) for e in result.retrieval.excluded], [('d', 'irrelevant')])
        self.assertEqual((self.request, self.items), before)

    def test_separate_budgets_do_not_borrow_and_partial_retrieval_remains_visible(self):
        result = self.run_analysis(max_relevance_calls=2, max_pair_calls=0)
        self.assertEqual((result.relevance_calls, result.pair_calls), (2, 0))
        self.assertIsNone(result.count.independent_count)
        self.assertEqual(result.count.reason, 'relation_unresolved')
        self.assertEqual(result.pair_batch.pairs[0].result.reason, 'pair_call_limit')
        self.assertEqual([e.reason for e in result.retrieval.excluded], ['relevance_call_limit'] * 2)
        self.model.reset_mock()
        result = self.run_analysis(max_relevance_calls=3, max_pair_calls=1)
        self.assertEqual((result.relevance_calls, result.pair_calls), (3, 1))
        self.assertEqual(self.model.generate.call_count, 4)
        self.assertEqual([p.result.reason for p in result.pair_batch.pairs],
                         [None, 'pair_call_limit', 'pair_call_limit'])

    def test_empty_unread_zero_budget_and_single_relevant_need_no_pair_calls(self):
        for items, limits, expected, calls in (
            ([], {}, 0, 0),
            ([{**self.items[0], 'read_status': 'unread'}], {}, 0, 0),
            (self.items, {'max_relevance_calls': 0}, 0, 0),
            (self.items[:1], {}, 1, 1),
        ):
            self.model.reset_mock()
            self.items = items
            result = self.run_analysis(**limits)
            self.assertEqual(result.count.independent_count, expected)
            self.assertEqual((result.relevance_calls, result.pair_calls), (calls, 0))
            self.assertEqual(self.model.generate.call_count, calls)

    def test_relevance_failure_keeps_reason_and_successful_subset(self):
        self.model.generate.side_effect = [LLMError('synthetic'),
            '{"status":"uncertain","quotes":[]}', '{}',
            json.dumps(dict(status='relevant', quotes=[self.items[3]['read_text']]))]
        result = self.run_analysis()
        self.assertEqual((result.relevance_calls, result.pair_calls), (4, 0))
        self.assertEqual(result.count.independent_count, 1)
        self.assertEqual([e.reason for e in result.retrieval.excluded],
                         ['relevance_failed', 'relevance_uncertain', 'invalid_relevance_output'])

    def test_pair_failure_stops_and_keeps_adopted_snippets(self):
        def answer(messages, system_prompt):
            if 'left' in json.loads(messages[0].content):
                raise LLMError('synthetic')
            return self.answer(messages, system_prompt)

        self.model.generate.side_effect = answer
        result = self.run_analysis()
        self.assertEqual((result.relevance_calls, result.pair_calls), (4, 1))
        self.assertEqual(len(result.retrieval.snippets), 8)
        self.assertIsNone(result.count.independent_count)
        self.assertEqual([p.result.reason for p in result.pair_batch.pairs],
                         ['pair_failed'] + ['pair_not_run_after_failure'] * 5)

    def test_ledger_failure_in_either_stage_aborts_without_further_calls(self):
        for stage in ('relevance', 'pair'):
            self.model.reset_mock()

            def answer(messages, system_prompt):
                payload = json.loads(messages[0].content)
                if ('material' in payload) == (stage == 'relevance'):
                    raise UsageRecordingError('开始', 'synthetic')
                return self.answer(messages, system_prompt)

            self.model.generate.side_effect = answer
            with self.assertRaises(UsageRecordingError):
                self.run_analysis()
            self.assertEqual(self.model.generate.call_count, 1 if stage == 'relevance' else 5)

    def test_all_limits_and_ids_validated_before_first_call(self):
        for limits in ({'max_pair_calls': True}, {'max_relevance_calls': -1},
                       {'max_pair_input_chars': 0}, {'max_pair_output_chars': 0},
                       {'max_relevance_input_chars': False}, {'max_relevance_output_chars': 1.5}):
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                self.run_analysis(**limits)
        for ids in (('a', 'a'), ('',), (None,)):
            self.items = [dict(self.items[0], id=identifier) for identifier in ids]
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                self.run_analysis()
        self.model.generate.assert_not_called()

    def test_stage_character_limits_skip_or_reject_without_hidden_calls(self):
        result = self.run_analysis(max_relevance_input_chars=1)
        self.assertEqual((result.relevance_calls, result.pair_calls), (0, 0))
        self.assertEqual([e.reason for e in result.retrieval.excluded], ['relevance_input_too_long'] * 4)
        result = self.run_analysis(max_relevance_output_chars=1)
        self.assertEqual((result.relevance_calls, result.pair_calls), (4, 0))
        self.assertEqual([e.reason for e in result.retrieval.excluded], ['relevance_output_too_long'] * 4)
        result = self.run_analysis(max_pair_input_chars=1)
        self.assertEqual((result.relevance_calls, result.pair_calls), (4, 0))
        self.assertEqual([p.result.reason for p in result.pair_batch.pairs], ['pair_input_too_long'] * 6)
        result = self.run_analysis(max_pair_output_chars=1)
        self.assertEqual((result.relevance_calls, result.pair_calls), (4, 6))
        self.assertIsNone(result.count.independent_count)
        self.assertEqual([p.result.reason for p in result.pair_batch.pairs], ['pair_output_too_long'] * 6)

    def test_uncertainty_and_conflict_propagate_without_certifying_count(self):
        self.items = self.items[:3]
        for statuses, reason in [(('same_article', 'distinct_information', 'same_article'),
                                  'relation_conflict'),
                                 (('distinct_information', 'uncertain', 'distinct_information'),
                                  'relation_unresolved')]:
            statuses_left = iter(statuses)

            def answer(messages, system_prompt):
                payload = json.loads(messages[0].content)
                if 'material' in payload:
                    return self.answer(messages, system_prompt)
                status = next(statuses_left)
                return json.dumps(dict(status=status,
                    left_quotes=[] if status == 'uncertain' else [payload['left']['read_text']],
                    right_quotes=[] if status == 'uncertain' else [payload['right']['read_text']]))

            self.model.generate.side_effect = answer
            result = self.run_analysis()
            self.assertIsNone(result.count.independent_count)
            self.assertEqual(result.count.reason, reason)
            self.assertEqual((result.relevance_calls, result.pair_calls), (3, 3))

    def test_input_copy_keeps_stages_consistent_if_caller_records_change(self):
        original = deepcopy(self.items)

        def answer(messages, system_prompt):
            self.items[0]['title'] = '外部后来修改标题'
            self.items[0]['read_text'] = '外部后来修改正文'
            self.request.preferences.append('外部后来修改偏好')
            return self.answer(messages, system_prompt)

        self.model.generate.side_effect = answer
        result = self.run_analysis()
        self.assertEqual(result.count.independent_count, 4)
        self.assertEqual(result.retrieval.snippets[0].text, original[0]['read_text'])
        for call in self.model.generate.call_args_list:
            payload = json.loads(call.args[0][0].content)
            if 'trip' in payload:
                self.assertEqual(payload['trip']['preferences'], [])
            if 'left' in payload:
                self.assertEqual(payload['left']['read_text'], next(
                    item['read_text'] for item in original if item['title'] == payload['left']['title']))
