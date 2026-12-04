"""Bounded gap-driven searches. Results remain unverified candidate evidence."""
from urllib.parse import urlsplit


def supplement_queries(trip, gaps):
    queries = []
    seen = set()
    priorities = {'key_fact': 0, 'conflict': 0, 'need_missing': 1, 'need_uncertain': 1}
    for gap in sorted(gaps, key=lambda g: priorities.get(g['kind'], 2)):
        kind = gap['kind']
        if kind in ('key_fact', 'conflict'):
            context = ' '.join(e['quote'] for e in gap['evidence'])[:400]
            query = f'{trip.destination} {context} 官方 预约 开放时间 票价'
            strategy = 'official_priority'
        elif kind in ('need_missing', 'need_uncertain'):
            query = f'{trip.destination} {gap["need"]} 旅行体验 攻略 小红书 马蜂窝'
            strategy = 'experience_priority'
        elif kind in ('insufficient_materials', 'relation_unresolved', 'relation_conflict'):
            query = f'{trip.destination} {" ".join(trip.preferences)} 旅行攻略 小红书 马蜂窝'
            strategy = 'experience_priority'
        else:
            continue
        query = query[:400]
        if query not in seen:
            seen.add(query)
            queries.append(dict(kind=kind, query=query, strategy=strategy))
    return queries


def run_supplement(trip, gaps, search, *, max_searches):
    if type(max_searches) is not int or not 0 <= max_searches <= 3:
        raise ValueError('补搜次数必须为0至3')
    queries = supplement_queries(trip, gaps)
    rows, calls, stopped = [], 0, False
    for task in queries:
        row = dict(task, results=[], status='not_run', reason=None)
        if stopped:
            row['reason'] = 'stopped_after_failure'
        elif calls >= max_searches:
            row['reason'] = 'search_limit'
        else:
            calls += 1
            try:
                raw = search(task['query'])
                if not isinstance(raw, list):
                    raise ValueError('Invalid search result')
                results, seen = [], set()
                for item in raw[:5]:
                    if not isinstance(item, dict):
                        continue
                    title, url, text = (item.get(k) for k in ('title', 'url', 'content'))
                    if not all(isinstance(v, str) and v.strip() for v in (title, url, text)):
                        continue
                    if len(url) > 4096 or url in seen or '\\' in url or any(c.isspace() for c in url):
                        continue
                    try:
                        parsed = urlsplit(url)
                        valid = parsed.scheme in ('http', 'https') and parsed.hostname and parsed.username is None
                    except ValueError:
                        continue
                    if not valid:
                        continue
                    seen.add(url)
                    results.append(dict(title=title[:200], url=url, text=text[:1500]))
                row.update(results=results, status='candidates' if results else 'empty', reason=None)
            except Exception:
                row.update(status='failed', reason='search_failed')
                stopped = True
        rows.append(row)
    return dict(search_calls=calls, queries=rows,
                unresolved_gaps=list(gaps), verified=False)
