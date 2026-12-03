from copy import deepcopy
from datetime import date
import json
import unittest
from unittest.mock import Mock

from core.exceptions import LLMError
from core.material_retrieval import (
    parse_material_relevance, retrieve_material_snippets, RELEVANCE_SYSTEM_PROMPT,
)
from core.trip_models import TripRequest


class MaterialRelevanceTests(unittest.TestCase):
    def setUp(self):
        self.material = {
            'id': 'saved-id', 'title': '多城市资料', 'url': 'https://example.com/source',
            'read_status': 'ready',
            'read_text': '杭州：西湖散步。\n青岛：八大关看海。\n青岛：市场吃海鲜。',
        }

    def parse(self, status, quotes):
        return parse_material_relevance(
            json.dumps({'status': status, 'quotes': quotes}), self.material)

    def test_exact_quotes_preserve_original_metadata_and_input(self):
        before = deepcopy(self.material)
        quotes = ['青岛：八大关看海。', '青岛：市场吃海鲜。']
        result = self.parse('relevant', quotes)
        self.assertEqual([s.text for s in result.snippets], quotes)
        self.assertEqual(result.excluded, [])
        for snippet in result.snippets:
            self.assertEqual((snippet.material_id, snippet.title, snippet.source_url),
                             ('saved-id', '多城市资料', 'https://example.com/source'))
        self.assertEqual(self.material, before)

    def test_negative_and_uncertain_are_distinct(self):
        for status, reason in [('irrelevant', 'irrelevant'),
                               ('uncertain', 'relevance_uncertain')]:
            with self.subTest(status=status):
                result = self.parse(status, [])
                self.assertEqual(result.snippets, [])
                self.assertEqual([(e.material_id, e.reason) for e in result.excluded],
                                 [('saved-id', reason)])

    def test_invalid_quotes_reject_entire_response(self):
        for quotes in [[], ['改写：在八大关欣赏海景'], ['其他资料独有原文'],
                       ['青岛：八大关看海。', '虚构引用'], [''], ['  '], [None],
                       ['八大关看海。青岛：市场吃海鲜。']]:
            with self.subTest(quotes=quotes), self.assertRaises(ValueError):
                self.parse('relevant', quotes)

    def test_malformed_or_contradictory_outputs_are_rejected(self):
        outputs = ['not json', '[]', 'null', '{}',
                   '{"status":"relevant","quotes":[],"id":"forged"}',
                   '{"status":"relevant","quotes":"八大关"}',
                   '{"status":"unknown","quotes":[]}',
                   '{"status":[],"quotes":[]}',
                   '{"status":"uncertain","quotes":["八大关"]}',
                   '{"status":"irrelevant","quotes":["八大关"]}',
                   '{"status":"irrelevant","status":"uncertain","quotes":[]}',
                   '```json\n{"status":"irrelevant","quotes":[]}\n```', None]
        for raw in outputs:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_material_relevance(raw, self.material)

    def test_unread_failed_and_empty_text_cannot_be_classified(self):
        for updates in [{'read_status': 'unread'}, {'read_status': 'failed'},
                        {'read_text': ''}, {'read_text': ' \n'}, {'read_text': None}]:
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                parse_material_relevance('{"status":"irrelevant","quotes":[]}',
                                         {**self.material, **updates})


class MaterialRetrievalFlowTests(unittest.TestCase):
    def setUp(self):
        self.request = TripRequest('青岛', date(2026, 12, 10), 3,
                                   budget_cny=2000, preferences=['看海', '海鲜'])
        self.item = {'id': 'a', 'title': '参考', 'url': 'https://example.com/a',
                     'read_status': 'ready', 'read_text': '青岛八大关看海。'}

    def run_flow(self, items, llm, **limits):
        return retrieve_material_snippets(
            self.request, items, llm,
            **({'max_calls': 10, 'max_input_chars': 10000,
                'max_output_chars': 2000} | limits))

    def test_empty_and_unread_scope_never_calls_model(self):
        llm = Mock()
        self.assertEqual(self.run_flow([], llm).snippets, [])
        result = self.run_flow([{**self.item, 'read_status': 'unread'},
                                {**self.item, 'id': 'b', 'read_status': 'failed'}], llm)
        self.assertEqual([e.reason for e in result.excluded], ['unread', 'read_failed'])
        llm.generate.assert_not_called()

    def test_request_payload_quotes_and_mutation_boundary(self):
        items = [self.item, {**self.item, 'id': 'b', 'title': '标题青岛',
                             'read_text': '杭州西湖散步。'}]
        before = deepcopy(items)
        llm = Mock()
        llm.generate.side_effect = [
            json.dumps({'status': 'relevant', 'quotes': ['青岛八大关看海。']}),
            '{"status":"irrelevant","quotes":[]}',
        ]
        result = self.run_flow(items, llm)
        self.assertEqual([s.material_id for s in result.snippets], ['a'])
        self.assertEqual(result.excluded[0].reason, 'irrelevant')
        self.assertEqual(items, before)
        first, second = llm.generate.call_args_list
        payload = json.loads(first.args[0][0].content)
        self.assertEqual(payload['trip']['preferences'], ['看海', '海鲜'])
        self.assertEqual(payload['trip']['start_date'], '2026-12-10')
        self.assertEqual(payload['material']['read_text'], self.item['read_text'])
        self.assertEqual(json.loads(second.args[0][0].content)['material']['read_text'], '杭州西湖散步。')
        self.assertEqual(first.kwargs['system_prompt'], RELEVANCE_SYSTEM_PROMPT)

    def test_failure_and_invalid_output_preserve_later_success(self):
        llm = Mock()
        llm.generate.side_effect = [LLMError('synthetic failure'),
                                    '{"status":"relevant","quotes":["虚构"]}',
                                    '{"status":"relevant","quotes":["看海"]}']
        result = self.run_flow([{**self.item, 'id': str(i)} for i in range(3)], llm)
        self.assertEqual([s.material_id for s in result.snippets], ['2'])
        self.assertEqual([e.reason for e in result.excluded],
                         ['relevance_failed', 'invalid_relevance_output'])
        self.assertEqual(llm.generate.call_count, 3)

    def test_failed_calls_consume_budget_and_zero_budget_skips(self):
        llm = Mock()
        llm.generate.side_effect = LLMError('synthetic')
        result = self.run_flow([self.item, {**self.item, 'id': 'b'}], llm, max_calls=1)
        self.assertEqual([e.reason for e in result.excluded],
                         ['relevance_failed', 'relevance_call_limit'])
        self.assertEqual(llm.generate.call_count, 1)
        llm.reset_mock()
        self.assertEqual(self.run_flow([self.item], llm, max_calls=0).excluded[0].reason,
                         'relevance_call_limit')
        llm.generate.assert_not_called()

    def test_long_input_not_truncated_and_does_not_spend_call_budget(self):
        llm = Mock()
        llm.generate.return_value = '{"status":"uncertain","quotes":[]}'
        result = self.run_flow([{**self.item, 'id': 'long', 'read_text': '长' * 10000},
                                self.item], llm, max_calls=1, max_input_chars=1000)
        self.assertEqual([e.reason for e in result.excluded],
                         ['relevance_input_too_long', 'relevance_uncertain'])
        self.assertEqual(llm.generate.call_count, 1)
        self.assertEqual(json.loads(llm.generate.call_args.args[0][0].content)
                         ['material']['read_text'], self.item['read_text'])

    def test_input_size_boundary_includes_serialized_trip_and_prompt(self):
        llm = Mock()
        llm.generate.return_value = '{"status":"uncertain","quotes":[]}'
        self.run_flow([self.item], llm)
        size = len(llm.generate.call_args.args[0][0].content) + len(RELEVANCE_SYSTEM_PROMPT)
        llm.reset_mock()
        self.run_flow([self.item], llm, max_input_chars=size)
        llm.generate.assert_called_once()
        llm.reset_mock()
        self.assertEqual(self.run_flow([self.item], llm, max_input_chars=size - 1)
                         .excluded[0].reason, 'relevance_input_too_long')
        llm.generate.assert_not_called()

    def test_output_limit_and_invalid_policy(self):
        llm = Mock()
        llm.generate.return_value = '{"status":"uncertain","quotes":[]}'
        size = len(llm.generate.return_value)
        self.assertEqual(self.run_flow([self.item], llm, max_output_chars=size)
                         .excluded[0].reason, 'relevance_uncertain')
        self.assertEqual(self.run_flow([self.item], llm, max_output_chars=size - 1)
                         .excluded[0].reason, 'relevance_output_too_long')
        for limits in [{'max_calls': -1}, {'max_calls': True},
                       {'max_input_chars': 0}, {'max_output_chars': 1.5}]:
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                self.run_flow([], llm, **limits)
