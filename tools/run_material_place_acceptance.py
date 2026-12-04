"""Opt-in live check of the Amap adapter with a fixed public landmark."""
import argparse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', required=True)
    parser.parse_args()
    from dotenv import load_dotenv
    from tools.amap_place_tool import search_amap_places

    load_dotenv()
    try:
        candidates = search_amap_places('青岛', '青岛市博物馆')
    except (RuntimeError, ValueError):
        print('amap lookup failed')
        return 1
    matches = sum(p.name == '青岛市博物馆' and bool(p.address) for p in candidates)
    print(f'amap candidates={len(candidates)} named_matches_with_address={matches}')
    return int(matches == 0)


if __name__ == '__main__':
    raise SystemExit(main())
