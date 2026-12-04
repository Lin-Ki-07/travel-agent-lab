"""Four fixed synthetic coverage cases; default execution is offline."""
from datetime import date
import json
from core.material_gaps import assess_coverage
from core.material_retrieval import MaterialSnippet
from core.trip_models import TripRequest


CASES = (
    ('missing_seafood', ['看海', '吃海鲜'],
     [('a', '小麦岛可以沿海步行看海。'), ('b', '八大关可沿海散步。'), ('c', '栈桥可观海。')],
     ['supported', 'missing'], []),
    ('both_supported', ['看海', '吃海鲜'],
     [('a', '小麦岛沿海散步看海。'), ('b', '海鲜市场提供现做海鲜，可选择清蒸虾蟹。')],
     ['supported', 'supported'], []),
    ('official_fact', ['参观博物馆'],
     [('a', '青岛市博物馆可参观历史展，资料称开放时间为九点至十七点，是否需要预约待确认。')],
     ['supported'], ['key_fact']),
    ('conflict_and_ambiguity', ['去海边公园'],
     [('a', '海边公园开放时间为九点至十七点，但未说明城市和具体地址。'),
      ('b', '海边公园开放时间为十点至十六点，但未说明城市和具体地址。')],
     ['supported'], ['key_fact', 'conflict', 'place_ambiguity']),
)


def run_cases(llm, *, max_cases=None, cases=CASES):
    limit = len(cases) if max_cases is None else max_cases
    if type(limit) is not int or not 1 <= limit <= len(cases):
        raise ValueError('Invalid coverage case limit')
    rows = []
    for identifier, preferences, texts, statuses, checks in cases[:limit]:
        result = assess_coverage(TripRequest('青岛', date(2026, 12, 10), 3, preferences=preferences),
            [MaterialSnippet(mid, '', text, '') for mid, text in texts], llm,
            max_calls=1, max_input_chars=20000, max_output_chars=4000)
        actual = [r['status'] for r in result.requirements]
        kinds = sorted({c['kind'] for c in result.checks})
        rows.append(dict(case=identifier, expected=statuses, actual=actual,
            expected_checks=sorted(checks), actual_checks=kinds, reason=result.reason,
            passed=result.reason is None and actual == statuses and kinds == sorted(checks)))
        if result.reason == 'coverage_failed':
            break
    return rows


def offline_check():
    class Synthetic:
        def generate(self, messages, system_prompt):
            payload = json.loads(messages[0].content)
            case = next(c for c in CASES if c[2][0][1] == payload['snippets'][0]['text'])
            _, needs, texts, statuses, kinds = case
            evidence = lambda mid, text: dict(material_id=mid, quote=text)
            return json.dumps(dict(requirements=[dict(need=need, status=status,
                evidence=[evidence(*texts[min(i, len(texts)-1)])] if status == 'supported' else [])
                for i, (need, status) in enumerate(zip(needs, statuses))],
                checks=[dict(kind=kind, evidence=[evidence(*entry) for entry in
                    (texts[:2] if kind == 'conflict' else texts[:1])]) for kind in kinds]))
    return all(row['passed'] for row in run_cases(Synthetic()))


if __name__ == '__main__':
    passed = offline_check()
    print(json.dumps(dict(passed=passed, real_model_verified=False)))
    raise SystemExit(not passed)
