from datetime import date
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from core.material_gaps import assess_coverage, parse_coverage, material_gaps, MaterialCoverage, COVERAGE_PROMPT
from core.material_retrieval import MaterialSnippet, ExcludedMaterial
from core.exceptions import LLMError
from core.model_usage import UsageRecordingError
from core.trip_models import TripRequest


class MaterialGapTests(unittest.TestCase):
    def setUp(self):
        self.trip = TripRequest('青岛', date(2026, 12, 10), 3, preferences=['看海', '海鲜'])
        self.snippets = [MaterialSnippet('a', '海边', '小麦岛沿海散步，开放时间待核实。', ''),
                         MaterialSnippet('b', '餐饮', '海鲜市场可选择现做海鲜。', '')]
        self.evidence = lambda mid, text: dict(material_id=mid, quote=text)
        self.data = dict(requirements=[dict(need='看海', status='supported', evidence=[
            self.evidence('a', '小麦岛沿海散步')]), dict(need='海鲜', status='missing', evidence=[])],
            checks=[dict(kind='key_fact', evidence=[self.evidence('a', '开放时间待核实')])])
        self.model = Mock()
        self.model.generate.return_value = json.dumps(self.data)

    def run_coverage(self, **limits):
        return assess_coverage(self.trip, self.snippets, self.model, **dict(
            max_calls=1, max_input_chars=20000, max_output_chars=4000) | limits)

    def test_valid_coverage_preserves_need_order_and_exact_evidence(self):
        result = self.run_coverage()
        self.assertIsNone(result.reason)
        self.assertEqual(result.requirements[1]['status'], 'missing')
        self.assertEqual(result.checks[0]['kind'], 'key_fact')
        self.model.generate.assert_called_once()
        payload = json.loads(self.model.generate.call_args.args[0][0].content)
        self.assertEqual(payload['preferences'], ['看海', '海鲜'])
        self.assertEqual(payload['snippets'][0]['text'], self.snippets[0].text)

    def test_omitted_reordered_invented_needs_or_forged_swapped_evidence_rejected(self):
        for change in ('omit', 'reorder', 'invent', 'forged', 'swapped', 'unsupported', 'conflict'):
            data = json.loads(json.dumps(self.data))
            if change == 'omit': data['requirements'].pop()
            if change == 'reorder': data['requirements'].reverse()
            if change == 'invent': data['requirements'][0]['need'] = '登山'
            if change == 'forged': data['requirements'][0]['evidence'][0]['quote'] = '虚构'
            if change == 'swapped': data['requirements'][0]['evidence'][0]['material_id'] = 'b'
            if change == 'unsupported': data['requirements'][0]['evidence'] = []
            if change == 'conflict': data['checks'][0]['kind'] = 'conflict'
            with self.subTest(change=change), self.assertRaises(ValueError):
                parse_coverage(json.dumps(data), self.trip.preferences, self.snippets)
        with self.assertRaises(ValueError):
            parse_coverage('{"requirements":[],"requirements":[],"checks":[]}', [], [])

    def test_conflict_needs_two_sources_and_ambiguity_needs_quotes(self):
        self.data['checks'] = [dict(kind='conflict', evidence=[self.evidence('a', '开放时间待核实'),
            self.evidence('b', '海鲜市场')]), dict(kind='place_ambiguity', evidence=[self.evidence('a', '小麦岛')])]
        result = parse_coverage(json.dumps(self.data), self.trip.preferences, self.snippets)
        self.assertEqual(len(result.checks), 2)
        self.assertEqual(result.requirements[0]['status'], 'supported')
        self.assertIn('需求相关信息与事实/地点可靠性分开判断', COVERAGE_PROMPT)
        self.assertIn('泛指餐饮/玩法类别、一般建议未提供地址，不自动构成地点歧义', COVERAGE_PROMPT)

    def test_no_evidence_and_zero_limits_never_call(self):
        result = self.run_coverage(max_calls=0)
        self.assertEqual(result.reason, 'coverage_call_limit')
        self.snippets = []
        result = self.run_coverage()
        self.assertEqual([i['status'] for i in result.requirements], ['missing', 'missing'])
        self.assertEqual(result.reason, 'no_coverage_evidence')
        self.model.generate.assert_not_called()

    def test_boundaries_failure_and_ledger_propagation(self):
        self.run_coverage()
        size = len(self.model.generate.call_args.args[0][0].content) + len(COVERAGE_PROMPT)
        self.model.reset_mock()
        self.assertEqual(self.run_coverage(max_input_chars=size-1).reason, 'coverage_input_too_long')
        self.model.generate.assert_not_called()
        self.assertIsNone(self.run_coverage(max_input_chars=size).reason)
        self.assertEqual(self.run_coverage(max_output_chars=1).reason, 'coverage_output_too_long')
        self.model.generate.return_value = '{}'
        self.assertEqual(self.run_coverage().reason, 'invalid_coverage_output')
        self.model.generate.side_effect = LLMError('synthetic')
        self.assertEqual(self.run_coverage().reason, 'coverage_failed')
        self.model.generate.side_effect = UsageRecordingError('开始', 'synthetic')
        with self.assertRaises(UsageRecordingError): self.run_coverage()
        for limits in ({'max_calls': True}, {'max_calls': 2}, {'max_input_chars': 0}):
            with self.assertRaises(ValueError): self.run_coverage(**limits)

    def test_counts_zero_to_three_missing_need_and_verification_independent(self):
        retrieval = SimpleNamespace(excluded=[])
        coverage = parse_coverage(json.dumps(self.data), self.trip.preferences, self.snippets)
        for number in range(4):
            gaps = material_gaps(retrieval, SimpleNamespace(independent_count=number), coverage)
            kinds = [gap['kind'] for gap in gaps]
            self.assertEqual('insufficient_materials' in kinds, number < 3)
            self.assertIn('need_missing', kinds)
            self.assertIn('key_fact', kinds)
            self.assertEqual(next(g['need'] for g in gaps if g['kind'] == 'need_missing'), '海鲜')

    def test_unknown_count_and_retrieval_incomplete_never_certify_sufficiency(self):
        for reason in ('relation_unresolved', 'relation_conflict'):
            count = SimpleNamespace(independent_count=None, reason=reason)
            retrieval = SimpleNamespace(excluded=[ExcludedMaterial('a', 'relevance_call_limit')])
            gaps = material_gaps(retrieval, count, MaterialCoverage(reason='coverage_failed'))
            self.assertEqual([g['kind'] for g in gaps], [reason, 'retrieval_incomplete', 'coverage_unresolved'])

    def test_supported_all_has_no_gaps_but_no_sufficiency_flag(self):
        result = material_gaps(SimpleNamespace(excluded=[ExcludedMaterial('x', 'irrelevant')]),
            SimpleNamespace(independent_count=3), MaterialCoverage())
        self.assertEqual(result, ())
