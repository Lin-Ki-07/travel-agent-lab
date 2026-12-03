from types import SimpleNamespace
import unittest

from tools.run_material_relevance_acceptance import response_diagnostic


class AcceptanceDiagnosticTests(unittest.TestCase):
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
