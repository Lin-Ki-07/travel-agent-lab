import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import material_store as store
from core.material_retrieval import filter_readable_materials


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
