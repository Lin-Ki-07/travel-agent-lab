import json
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import api
from core import trip_store
from core import material_store as store
from core.exceptions import LLMError
from core.model_usage import purpose, UsageRecordingError
from core.trip_models import Place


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

    def test_supplement_is_explicit_scoped_and_cached(self):
        self.save('海边散步')
        before = store.list_materials(self.db)
        url = '/api/materials/supplement'
        with patch.object(api, 'search_material_candidates') as search:
            analysis = self.post().json()
            payload = dict(analysis_id=analysis['analysis_id'], max_searches=1)
            search.assert_not_called()
            self.assertEqual(self.client.post(url, json=payload | {'gaps': []}).status_code, 422)
            self.assertEqual(self.client.post(url, json=payload | {'max_searches': True}).status_code, 422)
            def overlapping(query):
                self.assertEqual(self.client.post(url, json=payload).status_code, 409)
                return [dict(title='旅行笔记', url='https://example.org/a', content='候选体验')]
            search.side_effect = overlapping
            first = self.client.post(url, json=payload).json()
            self.assertEqual(first['queries'][0]['status'], 'candidates')
            self.assertEqual(first['unresolved_gaps'], analysis['gaps'])
            self.assertEqual(self.client.post(url, json=payload).json(), first)
            with patch.object(api, 'monotonic', return_value=float('inf')):
                self.assertEqual(self.client.post(url, json=payload).status_code, 409)
            self.assertEqual(self.client.post(url, json=payload | {'analysis_id': 'unknown'}).status_code, 409)
            search.assert_called_once()
        self.assertEqual(self.model.generate.call_count, 1)
        self.assertEqual(store.list_materials(self.db), before)

    def test_place_lookup_requires_scoped_keyword_and_explicit_choice(self):
        self.save('海滨公园')
        self.save('未关联公园', plan='b')
        before = store.list_materials(self.db)
        places = [Place(id_, '海滨公园', address, 36, 120, 'amap', datetime.now(timezone.utc))
                  for id_, address in [('a', '东区'), ('b', '西区')]]
        with patch.object(api, 'search_amap_places', side_effect=[
            [*places, places[1]], [], RuntimeError('private map failure'),
        ]) as search:
            analysis = self.post(trip=self.body['trip'] | {'preferences': '必去博物馆,老街,山顶'}).json()
            search.assert_not_called()
            base = dict(analysis_id=analysis['analysis_id'])
            url = '/api/materials/places'
            choice = url + '/choice'
            query = base | {'keyword': '海滨公园'}
            self.assertEqual(self.client.post(url, json=base | {'keyword': '未关联公园'}).status_code, 422)
            self.assertEqual(self.client.put(choice, json=query | {'place_id': 'b'}).status_code, 409)
            response = self.client.post(url, json=query)
            self.assertEqual([p['place_id'] for p in response.json()['candidates']], ['a', 'b'])
            self.assertEqual(self.client.post(url, json=query).json(), response.json())
            search.assert_called_once_with('青岛', '海滨公园')
            self.assertEqual(self.client.put(choice, json=query | {'place_id': 'forged'}).status_code, 422)
            self.assertEqual(self.client.put(choice, json=query | {'place_id': 'b'}).json()['place']['address'], '西区')
            self.assertIsNone(self.client.put(choice, json=query | {'place_id': None}).json()['place'])
            self.assertEqual(self.client.post(url, json=base | {'keyword': '博物馆'}).json()['status'], 'no_match')
            failure = self.client.post(url, json=base | {'keyword': '老街'})
            self.assertEqual(failure.json(), {'status': 'failed', 'candidates': []})
            self.assertEqual(self.client.post(url, json=base | {'keyword': '山顶'}).status_code, 409)
            self.assertEqual(search.call_count, 3)
            with patch.object(api, 'monotonic', return_value=float('inf')):
                self.assertEqual(self.client.put(choice, json=query | {'place_id': 'b'}).status_code, 409)
        self.assertEqual(self.model.generate.call_count, 1)
        self.assertEqual(store.list_materials(self.db), before)

    def test_material_draft_checks_required_places_and_original_citations(self):
        item = self.save('博物馆展出陶瓷，旁边有公园')
        self.body['trip'].update(days='1', preferences='必去博物馆')
        analysis = self.post().json()
        base = dict(analysis_id=analysis['analysis_id'])
        endpoint = '/api/materials/draft'
        place = Place('museum', '博物馆', '东区', 36, 120, 'amap', datetime.now(timezone.utc))
        park = Place('park', '公园', '东区', 36, 120, 'amap', place.queried_at)
        self.model.reset_mock()
        self.assertEqual(self.client.post(endpoint, json=base).status_code, 422)
        self.model.generate.assert_not_called()
        query = base | {'keyword': '博物馆'}
        with patch.object(api, 'search_amap_places', side_effect=[[place], [park]]):
            self.client.post('/api/materials/places', json=query)
            self.client.post('/api/materials/places', json=base | {'keyword': '公园'})
        self.client.put('/api/materials/places/choice', json=query | {'place_id': 'museum'})
        self.client.put('/api/materials/places/choice', json=base | {'keyword': '公园', 'place_id': 'park'})
        with patch.object(api, 'search_material_candidates', return_value=[
            dict(title='补搜体验', url='https://example.org/a', content='参观展厅'),
        ]):
            self.client.post('/api/materials/supplement', json=base | {'max_searches': 1})
        before = dict(api.generated_plans)

        def answer(place_id, ids):
            def model_response(messages, system_prompt):
                self.assertEqual(purpose.get(), 'material_draft')
                payload = json.loads(messages[0].content)
                self.assertEqual(payload['required_place_ids'], ['museum'])
                self.assertEqual(payload['sources']['S1']['material_id'], item['id'])
                return json.dumps(dict(daily_plans=[dict(plan_date='2026-12-10',
                    activities=[dict(place_id=place_id, description='看陶瓷展',
                                     start_time='09:00', end_time='10:00', citation_ids=ids)],
                    estimated_cost_cny=None, cost_basis=None)], estimated_total_cny=None))
            return model_response

        for place_id, ids in [('museum', ['fake']), ('park', ['S1']), ('museum', [])]:
            self.model.generate.side_effect = answer(place_id, ids)
            self.assertEqual(self.client.post(endpoint, json=base).status_code, 502)
        self.model.generate.side_effect = answer('museum', ['S1', 'S2', 'S1'])
        result = self.client.post(endpoint, json=base).json()
        self.assertEqual(result['citations'], [[['S1', 'S2']]])
        self.assertEqual(result['sources']['S1']['text'], '博物馆展出陶瓷，旁边有公园')
        self.assertEqual(result['sources']['S2']['kind'], 'search')
        self.assertEqual(result['unresolved_gaps'], analysis['gaps'])
        self.assertEqual(self.model.generate.call_count, 4)
        plan_id = result['plan_id']
        self.addCleanup(api.generated_plans.pop, plan_id, None)
        self.assertEqual(set(api.generated_plans) - set(before), {plan_id})
        trip_db = self.db.with_name('trips.db')
        save = lambda id_, itinerary: trip_store.save_itinerary(id_, itinerary, trip_db)
        load = lambda id_: trip_store.load_itinerary(id_, trip_db)
        with patch.object(api, 'save_itinerary', side_effect=save) as writer, patch.object(api, 'load_itinerary', side_effect=load):
            self.assertEqual(self.client.get(f'/api/plans/{plan_id}').status_code, 404)
            writer.side_effect = OSError('private path')
            self.assertEqual(self.client.post(f'/api/plans/{plan_id}/save').json(),
                             {'detail': '暂时无法保存行程，请重试'})
            writer.side_effect = save
            for _ in range(2):
                self.assertTrue(self.client.post(f'/api/plans/{plan_id}/save').json()['saved'])
            store.save_material(dict(title='已修改收藏', content='替换的正文'), item['id'], self.db)
            api.generated_plans.pop(plan_id)
            reopened = self.client.get(f'/api/plans/{plan_id}').json()['itinerary']
            self.assertEqual(reopened['material_snapshot'], result['itinerary']['material_snapshot'])
            self.assertEqual(len(trip_store.list_saved_plans(trip_db)), 1)
            self.assertIsNone(load('a'))
        self.assertEqual(self.model.generate.call_count, 4)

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
