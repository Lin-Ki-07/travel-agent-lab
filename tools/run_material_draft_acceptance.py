"""One fixed planning case. Offline by default."""
import argparse
from datetime import date, datetime, timezone
import json

from core.material_draft import generate_material_draft
from core.trip_models import Place, TripRequest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args()
    trip = TripRequest('青岛', date(2026, 12, 10), 1, preferences=['必去青岛市博物馆'])
    places = [Place('museum-fixture', '青岛市博物馆', '合成地址', 36, 120, 'fixture',
                    datetime.now(timezone.utc))]
    sources = {'S1': dict(kind='saved', title='合成博物馆笔记',
                          text='在青岛市博物馆参观陶瓷展览。', url='https://example.org/museum')}

    class Model:
        calls = 0

        def generate(self, messages, system_prompt):
            if self.calls:
                raise RuntimeError('Call limit reached')
            self.calls += 1
            if not args.live:
                return json.dumps(dict(
                    daily_plans=[dict(plan_date='2026-12-10', activities=[dict(
                        place_id='museum-fixture', description='参观陶瓷展览',
                        start_time='09:00', end_time='10:00', citation_ids=['S1'])],
                        estimated_cost_cny=None, cost_basis=None)],
                    estimated_total_cny=None,
                ))
            from dotenv import load_dotenv
            from openai import OpenAI
            from core.config import LLMConfig

            load_dotenv()
            config = LLMConfig.from_env()
            with OpenAI(api_key=config.api_key, base_url=config.base_url, timeout=60, max_retries=0) as client:
                response = client.chat.completions.create(
                    model=config.model, temperature=config.temperature, max_tokens=2048,
                    messages=[{'role': 'system', 'content': system_prompt}] +
                             [message.to_dict() for message in messages],
                )
            return response.choices[0].message.content

    model = Model()
    try:
        itinerary, _ = generate_material_draft(model, trip, places, {'museum-fixture'}, sources, [])
        passed = itinerary.material_snapshot['sources'] == sources
    except Exception as exc:
        print(f'draft failed error_type={type(exc).__name__} attempts={model.calls}')
        return 1
    print(f'draft passed={passed} mode={"live" if args.live else "offline"} calls={model.calls}')
    return int(not passed)


if __name__ == '__main__':
    raise SystemExit(main())
