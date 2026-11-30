"""复用 Web 的有限地点匹配规则；只定位，不修改行程。"""

import re

from core.chat_contract import ActivityTarget, ClarifyResponse, EditTargetResponse
from core.trip_models import Itinerary


SUFFIXES = ("风景区", "博物馆", "植物园", "动物园", "游乐园", "古城", "公园", "景区")
EDIT_INTENT = re.compile(r"不想去|不想逛|不喜欢|不要去|不去了|不去|换掉|替换")


def resolve_edit_target(text: str, itinerary: Itinerary):
    intent = EDIT_INTENT.search(text)
    if intent is None:
        return None
    mentioned = re.split(r"[，。！？；,!?;\n]", text[intent.end():], maxsplit=1)[0]
    used = {a.place_id for day in itinerary.daily_plans for a in day.activities}
    places = [p for p in itinerary.places if p.place_id in used and p.name]
    matches = [p for p in places if p.name in mentioned]
    if matches:
        longest = max(len(p.name) for p in matches)
        matches = [p for p in matches if len(p.name) == longest]
    else:
        matches = [p for p in places if any(
            p.name.endswith(suffix) and len(p.name[:-len(suffix)]) >= 2
            and p.name[:-len(suffix)] in mentioned for suffix in SUFFIXES
        )]
    if not matches:
        lengths = {
            p.place_id: max((length for length in range(2, len(p.name))
                            if any(p.name[start:start + length] in mentioned
                                   for start in range(len(p.name) - length + 1))), default=0)
            for p in places
        }
        longest = max(lengths.values(), default=0)
        if longest >= 2:
            matches = [p for p in places if lengths[p.place_id] == longest]
    ids = {p.place_id for p in matches}
    targets = [ActivityTarget(day_number=day.day_number, activity_index=index, place_id=a.place_id)
               for day in itinerary.daily_plans for index, a in enumerate(day.activities)
               if a.place_id in ids]
    if not targets:
        return None
    if len(targets) > 1:
        return ClarifyResponse(message="找到多个可能的活动，请说明第几天第几项；行程尚未修改。")
    return EditTargetResponse(message="已定位目标，尚未修改行程", target=targets[0])
