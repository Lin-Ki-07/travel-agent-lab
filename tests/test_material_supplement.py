from datetime import date
import unittest
from unittest.mock import Mock, patch

from core.material_supplement import supplement_queries, run_supplement
from core.trip_models import TripRequest
from tools.material_search import search_material_candidates


class SupplementTests(unittest.TestCase):
    def setUp(self):
        self.trip = TripRequest('青岛', date(2026, 12, 10), 3, preferences=['看海'])
        self.gaps = [dict(kind='insufficient_materials', need='', evidence=[]),
                     dict(kind='need_missing', need='海鲜', evidence=[]),
                     dict(kind='key_fact', need='', evidence=[dict(material_id='a', quote='博物馆预约')])]

    def test_official_first_targeted_needs_dedup_and_no_search_when_no_gap(self):
        queries = supplement_queries(self.trip, self.gaps + self.gaps)
        self.assertEqual(len(queries), 3)
        self.assertEqual(queries[0]['strategy'], 'official_priority')
        self.assertIn('博物馆预约', queries[0]['query'])
        self.assertIn('海鲜', queries[1]['query'])
        search = Mock()
        self.assertEqual(run_supplement(self.trip, [], search, max_searches=3)['search_calls'], 0)
        search.assert_not_called()

    def test_budget_failure_early_stop_empty_and_input_unchanged(self):
        from copy import deepcopy
        before = deepcopy(self.gaps)
        search = Mock(side_effect=[[], RuntimeError('private secret')])
        result = run_supplement(self.trip, self.gaps, search, max_searches=3)
        self.assertEqual(result['search_calls'], 2)
        self.assertEqual([r['status'] for r in result['queries']], ['empty', 'failed', 'not_run'])
        self.assertNotIn('private secret', str(result))
        self.assertEqual(self.gaps, before)
        self.assertFalse(result['verified'])
        for limit in (0, 1):
            search = Mock(return_value=[])
            result = run_supplement(self.trip, self.gaps, search, max_searches=limit)
            self.assertEqual(search.call_count, limit)
            self.assertEqual(result['queries'][-1]['reason'], 'search_limit')

    def test_candidates_urls_duplicates_and_truncation(self):
        raw = [dict(title='有效', url='https://example.com/a', content='x'*2000),
               dict(title='重复', url='https://example.com/a', content='text'),
               dict(title='恶意', url='javascript:alert(1)', content='text'),
               dict(title='凭证', url='https://user:pass@example.com', content='text'), {}]
        result = run_supplement(self.trip, self.gaps[:1], Mock(return_value=raw), max_searches=1)
        self.assertEqual(len(result['queries'][0]['results']), 1)
        self.assertEqual(len(result['queries'][0]['results'][0]['text']), 1500)
        self.assertEqual(result['unresolved_gaps'], self.gaps[:1])

    def test_pending_reading_and_place_ambiguity_do_not_trigger_search(self):
        search = Mock()
        gaps = [dict(kind=k, need='', evidence=[]) for k in
                ('place_ambiguity', 'retrieval_incomplete', 'coverage_unresolved')]
        self.assertEqual(run_supplement(self.trip, gaps, search, max_searches=3)['queries'], [])
        search.assert_not_called()
        for limit in (True, -1, 4):
            with self.assertRaises(ValueError):
                run_supplement(self.trip, [], search, max_searches=limit)

    def test_adapter_one_request_fixed_limits_and_missing_config(self):
        with patch.dict('os.environ', {'TAVILY_API_KEY': 'synthetic'}), patch('tools.material_search.TavilyClient') as client:
            client.return_value.search.return_value = {'results': []}
            self.assertEqual(search_material_candidates('青岛'), [])
            client.return_value.search.assert_called_once_with(query='青岛', search_depth='basic',
                include_answer=False, max_results=5, timeout=10)
        with patch.dict('os.environ', {}, clear=True), patch('tools.material_search.TavilyClient') as client:
            with self.assertRaises(RuntimeError): search_material_candidates('青岛')
            client.assert_not_called()
