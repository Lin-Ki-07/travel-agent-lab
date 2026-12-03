"""Fixed synthetic pair cases. CLI checks the harness offline, not model quality.

Run: python -B -m tools.evaluate_material_identity
Live use requires a separately authorized, bounded client injected into run_cases.
No configuration, credentials, storage or client construction here.
"""

from copy import deepcopy
from dataclasses import dataclass
import json

from core.exceptions import LLMError
from core.material_identity import assess_material_pair


@dataclass(frozen=True)
class PairCase:
    identifier: str
    left_text: str
    right_text: str
    expected: str
    left_evidence: str = ''
    right_evidence: str = ''


CASES = (
    PairCase('explicit_reprint',
             '原创游记编号Q17：我在小麦岛东侧木椅等到日落，离开时沿北侧步道返回。',
             '转载原创游记编号Q17：我在小麦岛东侧木椅等到日落，离开时沿北侧步道返回。',
             'same_article',
             '我在小麦岛东侧木椅等到日落，离开时沿北侧步道返回。',
             '我在小麦岛东侧木椅等到日落，离开时沿北侧步道返回。'),
    PairCase('same_place_different_experience',
             '小麦岛清晨跑步人少，我从北入口进，沿外围步道慢跑。',
             '小麦岛傍晚拍落日，我在西侧等夕阳，周末需要提前找机位。',
             'distinct_information', '清晨跑步人少', '傍晚拍落日'),
    PairCase('possible_rewrite',
             '小麦岛西边看晚霞，散步后从北门离开。',
             '傍晚在小麦岛西侧赏霞，走一圈后从北入口返回。', 'uncertain'),
    PairCase('generic_feelings', '旅途开心，风景很好。', '这趟体验不错，以后再来。', 'uncertain'),
)


def run_cases(llm, *, max_cases=None):
    """One generate call per pair at most; stop on call failure, never retry.

    Expected evidence fragments anchor the rubric without requiring one exact
    quote length. Passing cannot establish factual accuracy or source counts.
    """
    if max_cases is None:
        max_cases = len(CASES)
    if type(max_cases) is not int or not 1 <= max_cases <= len(CASES):
        raise ValueError('max_cases must be within the fixed case count')
    rows = []
    for case in CASES[:max_cases]:
        left = dict(id=case.identifier + ':left', title='旅行记录',
                    read_status='ready', read_text=case.left_text)
        right = dict(id=case.identifier + ':right', title='旅行记录',
                     read_status='ready', read_text=case.right_text)
        before = deepcopy((left, right))
        result = assess_material_pair(left, right, llm, max_calls=1,
                                      max_input_chars=20000, max_output_chars=4000)
        assessment = result.assessment
        actual = assessment.status if assessment else 'error'
        left_quotes = list(assessment.left_quotes) if assessment else []
        right_quotes = list(assessment.right_quotes) if assessment else []
        passed = (actual == case.expected and (left, right) == before and
                  (not case.left_evidence or any(case.left_evidence in q for q in left_quotes)) and
                  (not case.right_evidence or any(case.right_evidence in q for q in right_quotes)))
        rows.append(dict(case=case.identifier, expected=case.expected, actual=actual,
                         passed=passed, left_quotes=left_quotes, right_quotes=right_quotes,
                         reason=result.reason))
        if result.reason == 'pair_failed':
            break
    return rows


class _SyntheticClient:
    def __init__(self, mode='expected'):
        self.mode = mode
        self.calls = 0

    def generate(self, messages, system_prompt):
        self.calls += 1
        if self.mode == 'failure':
            raise LLMError('Synthetic failure')
        payload = json.loads(messages[0].content)
        case = next(c for c in CASES if c.left_text == payload['left']['read_text'])
        status = 'uncertain' if self.mode == 'wrong' else case.expected
        left = [case.left_evidence] if status != 'uncertain' else []
        right = [case.right_evidence] if status != 'uncertain' else []
        if self.mode == 'forged':
            status, left, right = 'same_article', ['不在原文中的引用'], ['伪造引用']
        return json.dumps(dict(status=status, left_quotes=left, right_quotes=right), ensure_ascii=False)


def offline_check():
    client = _SyntheticClient()
    rows = run_cases(client)
    wrong = run_cases(_SyntheticClient('wrong'))
    forged = run_cases(_SyntheticClient('forged'))
    failed_client = _SyntheticClient('failure')
    failed = run_cases(failed_client)
    limited_client = _SyntheticClient()
    limited = run_cases(limited_client, max_cases=1)
    passed = (client.calls == len(CASES) and all(r['passed'] for r in rows) and
              any(not r['passed'] for r in wrong) and
              all(r['reason'] == 'invalid_pair_output' and not r['passed'] for r in forged) and
              failed_client.calls == len(failed) == 1 and failed[0]['reason'] == 'pair_failed' and
              limited_client.calls == len(limited) == 1)
    return dict(mode='offline_harness_check', real_model_verified=False, passed=passed, cases=rows)


if __name__ == '__main__':
    report = offline_check()
    print(json.dumps(report, ensure_ascii=True, indent=2))
    raise SystemExit(0 if report['passed'] else 1)
