import tempfile
import json
from datetime import date
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from core import material_store as store
from core.material_retrieval import filter_readable_materials, retrieve_material_snippets
from core.exceptions import LLMError
from core.trip_models import TripRequest


class MaterialCandidateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'materials.db'
        original_connect = store._connect

        def isolated_connect(path):
            self.assertEqual(Path(path), self.db, 'business database access forbidden')
            return original_connect(self.db)

        guard = patch.object(store, '_connect', side_effect=isolated_connect)
        guard.start()
        self.addCleanup(guard.stop)

    def save(self, title):
        return store.save_material({'title': title, 'content': title}, db_path=self.db)

    def test_union_isolation_read_states_and_no_mutation(self):
        shared = self.save('shared')
        unread = self.save('unread')
        failed = self.save('failed')
        selected = self.save('explicit selection from other trip')
        other = self.save('other trip only')
        self.save('unlinked and unselected')
        for item in [shared, unread, failed]:
            store.set_material_plan(item['id'], 'a', True, self.db)
        for item in [shared, selected, other]:
            store.set_material_plan(item['id'], 'b', True, self.db)
        store.save_read_result(shared, 'ready text', '', self.db)
        store.save_read_result(selected, 'selected text', '', self.db)
        store.save_read_result(failed, '', 'synthetic failure', self.db)
        before = store.list_materials(self.db)
        links_before = {m['id']: store.material_plan_ids(m['id'], self.db) for m in before}
        candidates = store.list_material_candidates(
            'a', [shared['id'], shared['id'], selected['id']], db_path=self.db)
        self.assertEqual({m['id'] for m in candidates},
                         {shared['id'], unread['id'], failed['id'], selected['id']})
        self.assertEqual(len(candidates), 4)
        readable, excluded = filter_readable_materials(candidates)
        self.assertEqual({m['id'] for m in readable}, {shared['id'], selected['id']})
        self.assertEqual({m.material_id: m.reason for m in excluded},
                         {unread['id']: 'unread', failed['id']: 'read_failed'})
        self.assertEqual(store.list_materials(self.db), before)
        self.assertEqual({m['id']: store.material_plan_ids(m['id'], self.db) for m in before}, links_before)

    def test_empty_scope_selection_only_and_unlink(self):
        item = self.save('reference')
        store.set_material_plan(item['id'], 'a', True, self.db)
        self.assertEqual(store.list_material_candidates(db_path=self.db), [])
        self.assertEqual(store.list_material_candidates('empty', db_path=self.db), [])
        self.assertEqual(store.list_material_candidates(None, [item['id']], db_path=self.db), [item])
        store.set_material_plan(item['id'], 'a', False, self.db)
        self.assertEqual(store.list_material_candidates('a', db_path=self.db), [])
        self.assertEqual(store.list_material_candidates('a', [item['id']], db_path=self.db), [item])

    def test_missing_selection_and_invalid_scope_fail_explicitly(self):
        with self.assertRaises(KeyError):
            store.list_material_candidates(None, ['missing'], db_path=self.db)
        for kwargs in [{'plan_id': ''}, {'selected_material_ids': 'id'},
                       {'selected_material_ids': [None]}, {'selected_material_ids': [' ']}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                store.list_material_candidates(db_path=self.db, **kwargs)
        with self.assertRaises(TypeError):
            store.list_material_candidates('a')

    def test_scoped_database_to_retrieval_preserves_sources_and_links(self):
        shared = self.save('共享多城市')
        selected = self.save('显式选择')
        misleading = self.save('青岛攻略标题')
        unread = self.save('未读取')
        failed = self.save('读取失败')
        other = self.save('其他旅程秘密')
        unlinked = self.save('未选秘密')
        for item in [shared, misleading, unread, failed]:
            store.set_material_plan(item['id'], 'a', True, self.db)
        for item in [shared, selected, other]:
            store.set_material_plan(item['id'], 'b', True, self.db)
        texts = {
            shared['id']: '杭州西湖散步。\n青岛八大关看海。',
            selected['id']: '青岛海鲜市场。',
            misleading['id']: '杭州灵隐寺游览。',
            other['id']: '其他旅程秘密正文', unlinked['id']: '未选秘密正文',
        }
        for item in [shared, selected, misleading, other, unlinked]:
            store.save_read_result(item, texts[item['id']], '', self.db)
        store.save_read_result(failed, '', 'synthetic read failure', self.db)
        before = store.list_materials(self.db)
        links = {m['id']: store.material_plan_ids(m['id'], self.db) for m in before}
        seen = []

        def generate(messages, *, system_prompt):
            payload = json.loads(messages[0].content)
            text = payload['material']['read_text']
            seen.append(text)
            # Synthetic responses exercise plumbing, not model understanding.
            if text == texts[shared['id']]:
                return json.dumps({'status': 'relevant', 'quotes': ['青岛八大关看海。']})
            if text == texts[selected['id']]:
                return json.dumps({'status': 'relevant', 'quotes': ['青岛海鲜市场。']})
            self.assertEqual(text, texts[misleading['id']])
            return '{"status":"irrelevant","quotes":[]}'

        llm = Mock()
        llm.generate.side_effect = generate
        candidates = store.list_material_candidates(
            'a', [selected['id'], shared['id'], shared['id']], db_path=self.db)
        result = retrieve_material_snippets(
            TripRequest('青岛', date(2026, 12, 10), 3, preferences=['看海', '海鲜']),
            candidates, llm, max_calls=3, max_input_chars=10000, max_output_chars=2000)
        self.assertCountEqual(seen, [texts[item['id']] for item in [shared, selected, misleading]])
        self.assertEqual({s.material_id: s.text for s in result.snippets},
                         {shared['id']: '青岛八大关看海。', selected['id']: '青岛海鲜市场。'})
        self.assertEqual({e.material_id: e.reason for e in result.excluded},
                         {unread['id']: 'unread', failed['id']: 'read_failed',
                          misleading['id']: 'irrelevant'})
        originals = {m['id']: m for m in before}
        for snippet in result.snippets:
            original = originals[snippet.material_id]
            self.assertEqual((snippet.title, snippet.source_url),
                             (original['title'], original['url']))
            self.assertIn(snippet.text, original['read_text'])
        self.assertEqual(store.list_materials(self.db), before)
        self.assertEqual({m['id']: store.material_plan_ids(m['id'], self.db) for m in before}, links)

    def test_database_retrieval_failures_and_empty_scope_never_write_back(self):
        items = [self.save(title) for title in ['模型故障', '非法引用', '成功资料']]
        for item in items:
            store.set_material_plan(item['id'], 'a', True, self.db)
            store.save_read_result(item, item['title'], '', self.db)
        before = store.list_materials(self.db)
        llm = Mock()

        def generate(messages, *, system_prompt):
            text = json.loads(messages[0].content)['material']['read_text']
            if text == '模型故障':
                raise LLMError('synthetic')
            quote = '不存在的引用' if text == '非法引用' else text
            return json.dumps({'status': 'relevant', 'quotes': [quote]})

        llm.generate.side_effect = generate
        request = TripRequest('青岛', date(2026, 12, 10), 3)
        result = retrieve_material_snippets(
            request, store.list_material_candidates('a', db_path=self.db), llm,
            max_calls=3, max_input_chars=10000, max_output_chars=2000)
        self.assertEqual([s.material_id for s in result.snippets], [items[2]['id']])
        self.assertEqual({e.reason for e in result.excluded},
                         {'relevance_failed', 'invalid_relevance_output'})
        self.assertEqual(store.list_materials(self.db), before)
        llm.reset_mock()
        empty = retrieve_material_snippets(
            request, store.list_material_candidates('empty', db_path=self.db), llm,
            max_calls=3, max_input_chars=10000, max_output_chars=2000)
        self.assertEqual((empty.snippets, empty.excluded), ([], []))
        llm.generate.assert_not_called()
