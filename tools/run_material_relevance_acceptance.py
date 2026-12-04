"""Explicit live runner for synthetic relevance or pair cases, without business storage.

Requires separately authorized real calls. No live work without --live.
Report contains synthetic quotations and usage, never configuration secrets.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from tools.evaluate_material_relevance import BOUNDARY_CASES, CASES, run_cases
from tools.evaluate_material_identity import CASES as PAIR_CASES, run_cases as run_pair_cases
from tools.evaluate_material_coverage import CASES as COVERAGE_CASES, run_cases as run_coverage_cases


def suite_case_ids(suite):
    if suite == 'coverage-conflict':
        return [COVERAGE_CASES[-1][0]]
    if suite == 'coverage':
        return [case[0] for case in COVERAGE_CASES]
    if suite == 'identity':
        return [case.identifier for case in PAIR_CASES]
    if suite not in ('full', 'boundary'):
        raise ValueError('Unknown acceptance suite')
    return [case[0] for case in (BOUNDARY_CASES if suite == 'boundary' else CASES)]


def execute_suite(suite, llm, request_limit):
    if suite == 'coverage-conflict':
        return run_coverage_cases(llm, max_cases=request_limit, cases=COVERAGE_CASES[-1:])
    if suite == 'coverage':
        return run_coverage_cases(llm, max_cases=request_limit)
    if suite == 'identity':
        return run_pair_cases(llm, max_cases=request_limit)
    suite_case_ids(suite)  # Validate before executing anything.
    cases = BOUNDARY_CASES if suite == 'boundary' else CASES
    return run_cases(llm, stop_on_failure=True, max_cases=request_limit, cases=cases)


def safe_error_chain(exc):
    """Keep exception types and numeric OS codes; never messages or headers."""
    chain = []
    seen = set()
    while exc is not None and id(exc) not in seen and len(chain) < 6:
        seen.add(id(exc))
        item = {'type': type(exc).__name__}
        for key in ('errno', 'winerror', 'verify_code'):
            value = getattr(exc, key, None)
            if type(value) is int:
                item[key] = value
        chain.append(item)
        exc = exc.__cause__ or exc.__context__
    return chain


def response_diagnostic(response):
    """Retain completion shape and finish reason, never generated text."""
    choices = getattr(response, 'choices', None) or []
    choice = choices[0] if choices else None
    message = getattr(choice, 'message', None)
    content = getattr(message, 'content', None)
    finish = getattr(choice, 'finish_reason', None)
    return {
        'choice_count': len(choices),
        'finish_reason': finish if finish in ('stop', 'length', 'content_filter',
                                              'tool_calls', 'function_call') else 'unknown',
        'content_chars': len(content) if isinstance(content, str) else 0,
        'has_nonblank_content': isinstance(content, str) and bool(content.strip()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--max-requests', type=int, choices=range(1, len(CASES) + 1), default=6)
    parser.add_argument('--suite', choices=('full', 'boundary', 'identity', 'coverage', 'coverage-conflict'), default='full')
    parser.add_argument('--max-output-tokens', type=int, choices=(512, 1024, 2048), default=512)
    args = parser.parse_args()
    if not args.live:
        parser.error('Real model calls require explicit --live and prior authorization')
    case_ids = suite_case_ids(args.suite)
    request_limit = min(args.max_requests, len(case_ids))

    # Only this explicit branch loads credentials; never print configuration/errors.
    from dotenv import load_dotenv
    from openai import OpenAI, APIError
    from core.config import LLMConfig
    from core.exceptions import LLMError
    from core.model_usage import start_call, finish_call, list_calls

    load_dotenv(Path(__file__).resolve().parents[1] / '.env')
    config = LLMConfig.from_env()
    if not config.model or not config.api_key:
        raise RuntimeError('Model configuration incomplete')

    with TemporaryDirectory(prefix='material-semantic-') as folder:
        ledger = Path(folder) / 'usage.db'
        diagnostics = []

        class LimitedClient:
            calls = 0

            def generate(self, messages, system_prompt):
                if self.calls >= request_limit:
                    raise RuntimeError('Authorized request limit reached')
                self.calls += 1
                call_id = start_call(config.provider, config.model, db_path=ledger)
                started = perf_counter()
                response = None
                status, error_type = 'failed', None
                try:
                    response = client.chat.completions.create(
                        model=config.model, temperature=config.temperature,
                        max_tokens=args.max_output_tokens, stream=False,
                        messages=[{'role': 'system', 'content': system_prompt}] +
                                 [message.to_dict() for message in messages],
                    )
                    answer = response.choices[0].message.content if response.choices else None
                    if not answer or not answer.strip():
                        diagnostics.append({'attempt': self.calls,
                                            'response': response_diagnostic(response)})
                        raise LLMError('Empty model response')
                    status = 'succeeded'
                    return answer
                except APIError as exc:
                    error_type = type(exc).__name__
                    diagnostics.append({'attempt': self.calls, 'chain': safe_error_chain(exc)})
                    raise LLMError('Model request failed') from None
                except Exception as exc:
                    error_type = type(exc).__name__
                    raise
                finally:
                    finish_call(call_id, (perf_counter() - started) * 1000,
                                status, response, error_type, db_path=ledger)

        with OpenAI(api_key=config.api_key, base_url=config.base_url,
                    timeout=60.0, max_retries=0) as client:
            rows = execute_suite(args.suite, LimitedClient(), request_limit)
        usage = list_calls(db_path=ledger)
        report = dict(
            mode='live_synthetic_acceptance', model=config.model,
            provider=config.provider, max_requests=request_limit, retries=0, suite=args.suite,
            max_output_tokens_per_request=args.max_output_tokens, timeout_seconds=60,
            passed=len(rows) == len(case_ids) and all(row['passed'] for row in rows), cases=rows,
            attempted_requests=len(usage),
            not_run=case_ids[len(rows):],
            diagnostics=diagnostics,
            usage=[{key: call[key] for key in
                    ('status', 'error_type', 'input_tokens', 'output_tokens', 'total_tokens')}
                   for call in usage],
            limits='Single run of short synthetic texts; no factual, long-text, dedup or end-to-end acceptance.',
        )
        report_name = ('material-relevance-diagnostic.json' if args.max_requests == 1
                       else 'material-relevance-live.json')
        if args.suite == 'boundary':
            report_name = 'material-relevance-boundary.json'
        elif args.suite == 'identity':
            report_name = 'material-identity-live.json'
        elif args.suite == 'coverage':
            report_name = 'material-coverage-live.json'
        elif args.suite == 'coverage-conflict':
            report_name = 'material-coverage-conflict-live.json'
        report_path = Path(__file__).resolve().parents[1] / 'docs/checks' / report_name
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(report, ensure_ascii=True, indent=2))
        return 0 if report['passed'] else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        # Do not expose SDK errors, request headers, URLs or credential values.
        print(json.dumps({'aborted': True, 'error_type': type(exc).__name__}))
        raise SystemExit(1) from None
