import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import api
from core import material_store as store
from core.model_usage import UsageRecordingError


class MaterialRetrievalApiTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / 'materials.db'
        original = store._connect

        def isolated(path):
            self.assertEqual(Path(path), self.db)
            return original(self.db)

        for guard in [patch.object(store, '_connect', side_effect=isolated),
                      patch.object(api, 'MATERIAL_DB_PATH', self.db),
                      patch.object(api, 'list_saved_plans', return_value=[{'plan_id': 'a'}])]:
            guard.start()
            self.addCleanup(guard.stop)
        self.model = Mock()
        guard = patch.object(api, 'create_llm', return_value=self.model)
        self.create = guard.start()
        self.addCleanup(guard.stop)
        self.client = self.enterContext(TestClient(api.app))
        self.body = {'trip': {'destination': '青岛', 'start_date': '2026-12-10', 'days': '3'},
                     'plan_id': 'a', 'max_calls': 2, 'max_input_chars': 10000,
                     'max_output_chars': 2000}

    def save(self, title, linked=True):
        item = store.save_material({'title': title, 'content': title}, db_path=self.db)
        store.save_read_result(item, title, '', self.db)
        if linked:
            store.set_material_plan(item['id'], 'a', True, self.db)
        return item

    def test_explicit_post_scopes_quotes_and_does_not_write(self):
        item = self.save('青岛看海')
        self.save('不应发送', linked=False)
        before = store.list_materials(self.db)
        self.model.generate.return_value = json.dumps({'status': 'relevant', 'quotes': ['青岛看海']})
        response = self.client.post('/api/materials/retrieve', json=self.body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['snippets'], [
            {'material_id': item['id'], 'title': '青岛看海', 'text': '青岛看海', 'source_url': ''}])
        self.assertEqual(response.json()['excluded'], [])
        self.model.generate.assert_called_once()
        self.assertEqual(store.list_materials(self.db), before)
        self.assertEqual(len(response.headers['X-Request-ID']), 32)

    def test_empty_and_zero_budget_do_not_create_model(self):
        self.assertEqual(self.client.post('/api/materials/retrieve', json=self.body).json(),
                         {'snippets': [], 'excluded': []})
        self.save('青岛')
        response = self.client.post('/api/materials/retrieve', json={**self.body, 'max_calls': 0})
        self.assertEqual(response.json()['excluded'][0]['reason'], 'relevance_call_limit')
        self.create.assert_not_called()

    def test_invalid_or_missing_scope_rejected_before_model(self):
        for update, expected in [({'plan_id': 'missing'}, 404),
                                 ({'selected_material_ids': ['missing']}, 404),
                                 ({'plan_id': ''}, 422), ({'max_calls': 11}, 422),
                                 ({'max_calls': True}, 422), ({'max_input_chars': 20001}, 422),
                                 ({'trip': {'destination': 1}}, 422)]:
            with self.subTest(update=update):
                self.assertEqual(self.client.post('/api/materials/retrieve',
                                 json={**self.body, **update}).status_code, expected)
        self.create.assert_not_called()

    def test_usage_recording_failure_aborts_without_exposing_error(self):
        self.save('青岛')
        self.model.generate.side_effect = UsageRecordingError('完成', 'synthetic-id')
        response = self.client.post('/api/materials/retrieve', json=self.body)
        self.assertEqual(response.status_code, 502)
        self.assertNotIn('synthetic-id', response.text)
