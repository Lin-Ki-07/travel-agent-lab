from copy import deepcopy
import json
import unittest

from core.material_identity import group_material_content, parse_material_pair_assessment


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
