from copy import deepcopy
import json
import unittest

from core.material_retrieval import parse_material_relevance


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
