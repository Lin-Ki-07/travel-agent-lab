"""Two fixed public queries. Default mode uses a synthetic search function."""
import argparse
from datetime import date

from core.material_supplement import run_supplement
from core.trip_models import TripRequest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args()
    if args.live:
        from dotenv import load_dotenv
        from tools.material_search import search_material_candidates as search
        load_dotenv()
    else:
        def search(query):
            return [dict(title='固定样本', url='https://example.org/travel', content=query)]

    trip = TripRequest('青岛', date(2026, 12, 10), 2)
    gaps = [dict(kind='key_fact', evidence=[dict(quote='青岛市博物馆预约')]),
            dict(kind='need_missing', need='海边散步', evidence=[])]
    result = run_supplement(trip, gaps, search, max_searches=2)
    print('mode', 'live' if args.live else 'offline', 'calls', result['search_calls'])
    for row in result['queries']:
        print(row['strategy'], row['status'], len(row['results']))
    return int(any(row['status'] != 'candidates' for row in result['queries']))


if __name__ == '__main__':
    raise SystemExit(main())
