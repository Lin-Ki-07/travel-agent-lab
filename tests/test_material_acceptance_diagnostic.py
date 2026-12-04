from types import SimpleNamespace
import unittest

from tools.run_material_relevance_acceptance import response_diagnostic
from tools.run_material_relevance_acceptance import execute_suite, suite_case_ids
from unittest.mock import Mock
from core.exceptions import LLMError


class AcceptanceDiagnosticTests(unittest.TestCase):
    def test_conflict_only_suite_runs_one_unchanged_case_and_keeps_failure(self):
        self.assertEqual(suite_case_ids('coverage-conflict'), ['conflict_and_ambiguity'])
        model = Mock()
        model.generate.side_effect = LLMError('synthetic')
        rows = execute_suite('coverage-conflict', model, 1)
        model.generate.assert_called_once()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['case'], 'conflict_and_ambiguity')
        self.assertEqual(rows[0]['expected_checks'], ['conflict', 'key_fact', 'place_ambiguity'])
        self.assertFalse(rows[0]['passed'])

    def test_output_limit_and_empty_content_metadata_without_generated_text(self):
        response = SimpleNamespace(choices=[SimpleNamespace(finish_reason='length',
            message=SimpleNamespace(content='', reasoning_content='private synthetic reasoning'))])
        self.assertEqual(response_diagnostic(response), dict(choice_count=1, finish_reason='length',
            content_chars=0, has_nonblank_content=False))

    def test_missing_choices_unknown_finish_and_nonblank_content_do_not_leak(self):
        self.assertEqual(response_diagnostic(SimpleNamespace(choices=[])),
                         dict(choice_count=0, finish_reason='unknown', content_chars=0,
                              has_nonblank_content=False))
        for content, expected in [('  ', False), ('private synthetic answer', True), (None, False)]:
            response = SimpleNamespace(choices=[SimpleNamespace(finish_reason='private-server-text',
                message=SimpleNamespace(content=content))])
            result = response_diagnostic(response)
            self.assertEqual(result['finish_reason'], 'unknown')
            self.assertEqual(result['has_nonblank_content'], expected)
            self.assertEqual(set(result), {'choice_count', 'finish_reason', 'content_chars',
                                           'has_nonblank_content'})
