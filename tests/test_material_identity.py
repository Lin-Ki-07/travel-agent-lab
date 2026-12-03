from copy import deepcopy
import unittest

from core.material_identity import group_material_content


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
