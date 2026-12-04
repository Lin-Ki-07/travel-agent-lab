import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import api
from core import material_store as store
from core.exceptions import LLMError
from core.model_usage import purpose, UsageRecordingError


class MaterialAnalysisApiTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.db = Path(temp) / 'materials.db'
        original = store._connect

        def isolated(path):
            self.assertEqual(Path(path), self.db, 'business database forbidden')
            return original(self.db)

        self.enterContext(patch.object(store, '_connect', side_effect=isolated))
        self.enterContext(patch.object(api, 'MATERIAL_DB_PATH', self.db))
        self.enterContext(patch.object(api, 'list_saved_plans', return_value=[{'plan_id': 'a'}]))
        self.model = Mock()
        self.model.generate.side_effect = self.answer
        self.create = self.enterContext(patch.object(api, 'create_llm', return_value=self.model))
        self.client = self.enterContext(TestClient(api.app))
        self.body = dict(trip=dict(destination='青岛', start_date='2026-12-10', days='3'),
            plan_id='a', max_relevance_calls=3, max_pair_calls=3,
            max_relevance_input_chars=20000, max_relevance_output_chars=4000,
            max_pair_input_chars=20000, max_pair_output_chars=4000)

    def save(self, title, plan='a', ready=True):
        item = store.save_material(dict(title=title, content=title), db_path=self.db)
        if ready:
            store.save_read_result(item, title, '', self.db)
        if plan:
            store.set_material_plan(item['id'], plan, True, self.db)
        return item

    def answer(self, messages, system_prompt):
        self.assertEqual(purpose.get(), 'material_analysis')
        payload = json.loads(messages[0].content)
        if 'material' in payload:
            return json.dumps(dict(status='relevant', quotes=[payload['material']['read_text']]))
        return json.dumps(dict(status='distinct_information',
            left_quotes=[payload['left']['read_text']], right_quotes=[payload['right']['read_text']]))

    def post(self, **updates):
        return self.client.post('/api/materials/analyze', json=self.body | updates)

    def test_scope_union_source_evidence_counts_and_no_writes(self):
        shared = self.save('清晨看海')
        store.set_material_plan(shared['id'], 'b', True, self.db)
        selected = self.save('海鲜市场', plan='b')
        self.save('不应发送', plan='b')
        self.save('未读', ready=False)
        before = store.list_materials(self.db)
        links = {m['id']: store.material_plan_ids(m['id'], self.db) for m in before}
        response = self.post(selected_material_ids=[shared['id'], selected['id'], selected['id']])
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data['relevance_calls'], data['pair_calls']), (2, 1))
        self.assertEqual(data['count']['independent_count'], 2)
        self.assertEqual({s['material_id'] for s in data['retrieval']['snippets']},
                         {shared['id'], selected['id']})
        self.assertEqual(data['retrieval']['excluded'][0]['reason'], 'unread')
        pair = data['pair_batch']['pairs'][0]
        self.assertEqual(pair['result']['assessment']['status'], 'distinct_information')
        self.assertEqual({pair['left_id'], pair['right_id']}, {shared['id'], selected['id']})
        self.create.assert_called_once()
        self.assertEqual(len(response.headers['X-Request-ID']), 32)
        self.assertEqual(store.list_materials(self.db), before)
        self.assertEqual({m['id']: store.material_plan_ids(m['id'], self.db) for m in before}, links)

    def test_empty_unread_zero_budget_and_oversize_input_never_create_client(self):
        self.assertEqual(self.post().json()['count']['independent_count'], 0)
        self.save('未读', ready=False)
        self.assertEqual(self.post().json()['relevance_calls'], 0)
        self.save('已读')
        for updates, reason in [({'max_relevance_calls': 0}, 'relevance_call_limit'),
                                ({'max_relevance_input_chars': 1}, 'relevance_input_too_long')]:
            response = self.post(**updates)
            self.assertEqual(response.status_code, 200)
            self.assertIn(reason, [e['reason'] for e in response.json()['retrieval']['excluded']])
        self.create.assert_not_called()

    def test_invalid_missing_limits_scope_and_candidate_cap_reject_before_client(self):
        for updates, code in [({'max_pair_calls': True}, 422), ({'max_relevance_calls': 11}, 422),
                              ({'max_pair_calls': 11}, 422), ({'max_pair_input_chars': 20001}, 422),
                              ({'max_pair_output_chars': 4001}, 422), ({'unexpected': 1}, 422),
                              ({'selected_material_ids': [' ']}, 422), ({'plan_id': ''}, 422),
                              ({'trip': {'destination': 1}}, 422),
                              ({'plan_id': 'missing'}, 404),
                              ({'selected_material_ids': ['missing']}, 404)]:
            with self.subTest(updates=updates):
                self.assertEqual(self.post(**updates).status_code, code)
        for field in ('max_relevance_calls', 'max_pair_calls', 'max_relevance_input_chars',
                      'max_relevance_output_chars', 'max_pair_input_chars', 'max_pair_output_chars'):
            body = {key: value for key, value in self.body.items() if key != field}
            self.assertEqual(self.client.post('/api/materials/analyze', json=body).status_code, 422)
        with patch.object(api, 'list_material_candidates', return_value=[{}] * 101):
            self.assertEqual(self.post().status_code, 422)
        self.create.assert_not_called()

    def test_explicit_selection_without_plan_and_partial_budget_visible(self):
        items = [self.save(title, plan='b') for title in ('清晨', '傍晚', '餐饮')]
        response = self.post(plan_id=None, selected_material_ids=[m['id'] for m in items],
                             max_relevance_calls=2, max_pair_calls=0)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data['relevance_calls'], data['pair_calls']), (2, 0))
        self.assertIsNone(data['count']['independent_count'])
        self.assertEqual(data['count']['reason'], 'relation_unresolved')
        self.assertEqual(data['retrieval']['excluded'][0]['reason'], 'relevance_call_limit')
        self.assertEqual(data['pair_batch']['pairs'][0]['result']['reason'], 'pair_call_limit')

    def test_pair_failure_stops_and_hides_exception_text(self):
        for title in ('清晨', '傍晚', '餐饮'):
            self.save(title)

        def answer(messages, system_prompt):
            if 'left' in json.loads(messages[0].content):
                raise LLMError('synthetic-sensitive-detail')
            return self.answer(messages, system_prompt)

        self.model.generate.side_effect = answer
        response = self.post()
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data['relevance_calls'], data['pair_calls']), (3, 1))
        self.assertEqual([p['result']['reason'] for p in data['pair_batch']['pairs']],
                         ['pair_failed', 'pair_not_run_after_failure', 'pair_not_run_after_failure'])
        self.assertIsNone(data['count']['independent_count'])
        self.assertNotIn('synthetic-sensitive-detail', response.text)

    def test_ledger_failure_in_either_stage_returns_sanitized_502(self):
        self.save('清晨')
        self.save('傍晚')
        for stage in ('relevance', 'pair'):
            self.model.reset_mock()

            def answer(messages, system_prompt):
                if ('material' in json.loads(messages[0].content)) == (stage == 'relevance'):
                    raise UsageRecordingError('开始', 'synthetic-sensitive-id')
                return self.answer(messages, system_prompt)

            self.model.generate.side_effect = answer
            response = self.post()
            self.assertEqual(response.status_code, 502)
            self.assertNotIn('synthetic-sensitive-id', response.text)
            self.assertEqual(self.model.generate.call_count, 1 if stage == 'relevance' else 3)
        self.create.side_effect = ValueError('synthetic-config-detail')
        response = self.post()
        self.assertEqual(response.status_code, 502)
        self.assertNotIn('synthetic-config-detail', response.text)

    def test_conflict_is_serialized_as_pending_count_with_evidence(self):
        for title in ('清晨', '傍晚', '餐饮'):
            self.save(title)
        statuses = iter(['same_article', 'distinct_information', 'same_article'])

        def answer(messages, system_prompt):
            result = json.loads(self.answer(messages, system_prompt))
            if 'left_quotes' in result:
                result['status'] = next(statuses)
            return json.dumps(result)

        self.model.generate.side_effect = answer
        response = self.post()
        self.assertEqual(response.status_code, 200)
        count = response.json()['count']
        self.assertIsNone(count['independent_count'])
        self.assertEqual(count['reason'], 'relation_conflict')
        self.assertEqual(count['relations']['groups'][0]['status'], 'conflict')
        self.assertEqual(len(count['relations']['groups'][0]['conflict_pairs']), 1)

    def test_coverage_stage_and_gaps_serialized_and_failure_keeps_count(self):
        self.save('小麦岛看海')
        self.body['trip']['preferences'] = '看海,吃海鲜'

        def answer(messages, system_prompt):
            payload = json.loads(messages[0].content)
            if 'snippets' in payload:
                return json.dumps(dict(requirements=[dict(need='看海', status='supported', evidence=[
                    dict(material_id=payload['snippets'][0]['material_id'], quote='小麦岛看海')]),
                    dict(need='吃海鲜', status='missing', evidence=[])], checks=[]))
            return self.answer(messages, system_prompt)

        self.model.generate.side_effect = answer
        response = self.post(max_coverage_calls=1)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data['relevance_calls'], data['pair_calls'], data['coverage_calls']), (1, 0, 1))
        self.assertEqual([g['kind'] for g in data['gaps']], ['insufficient_materials', 'need_missing'])
        self.assertEqual(data['gaps'][1]['need'], '吃海鲜')
        self.assertEqual(data['count']['independent_count'], 1)
        self.assertEqual(self.post(max_coverage_calls=2).status_code, 422)
        self.model.generate.side_effect = [json.dumps(dict(status='relevant', quotes=['小麦岛看海'])),
                                           LLMError('synthetic')]
        data = self.post(max_coverage_calls=1).json()
        self.assertEqual(data['count']['independent_count'], 1)
        self.assertIn('coverage_unresolved', [g['kind'] for g in data['gaps']])
        self.model.generate.side_effect = [json.dumps(dict(status='relevant', quotes=['小麦岛看海'])),
                                           UsageRecordingError('开始', 'synthetic-coverage-id')]
        response = self.post(max_coverage_calls=1)
        self.assertEqual(response.status_code, 502)
        self.assertNotIn('synthetic-coverage-id', response.text)
