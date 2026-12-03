"""Conservative content grouping; no independence claims or storage changes."""

from dataclasses import dataclass
import json

from core.material_retrieval import ExcludedMaterial, filter_readable_materials


@dataclass(frozen=True)
class MaterialPairAssessment:
    """Structurally valid claim; quote provenance does not prove the claim."""

    left_id: str
    right_id: str
    status: str
    left_quotes: tuple[str, ...]
    right_quotes: tuple[str, ...]


def parse_material_pair_assessment(raw: str, left: dict, right: dict) -> MaterialPairAssessment:
    """Validate one pair's claimed relationship against complete readable bodies.

    same_article claims a shared article; distinct_information claims different
    useful information, not independent authorship. uncertain carries no quotes.
    This parser establishes neither relevance nor semantic correctness. Results
    must not alone certify independent-source counts or reduce search.
    """
    for material in (left, right):
        identifier = material.get('id')
        if not isinstance(identifier, str) or not identifier.strip():
            raise ValueError('资料ID必须是非空字符串')
    if left['id'] == right['id']:
        raise ValueError('必须提供两份不同资料')
    readable, excluded = filter_readable_materials([left, right])
    if excluded or len(readable) != 2:
        raise ValueError('双方资料必须已读取且正文非空')

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('判定不能包含重复字段')
            result[key] = value
        return result

    if not isinstance(raw, str):
        raise ValueError('判定必须为JSON文本')
    try:
        data = json.loads(raw, object_pairs_hook=unique_object)
    except json.JSONDecodeError as exc:
        raise ValueError('判定不是合法JSON') from exc
    if not isinstance(data, dict) or set(data) != {'status', 'left_quotes', 'right_quotes'}:
        raise ValueError('判定字段不合法')
    status = data['status']
    if status not in ('same_article', 'distinct_information', 'uncertain'):
        raise ValueError('判定状态不合法')
    for key, material in (('left_quotes', left), ('right_quotes', right)):
        quotes = data[key]
        if not isinstance(quotes, list):
            raise ValueError('引用必须为列表')
        if status == 'uncertain':
            if quotes:
                raise ValueError('待判断不能携带确定性引用')
        elif not quotes:
            raise ValueError('明确判定必须提供双方引用')
        for quote in quotes:
            if not isinstance(quote, str) or not quote.strip() or quote not in material['read_text']:
                raise ValueError('引用必须是对应资料的连续原文')
    return MaterialPairAssessment(left['id'], right['id'], status,
                                  tuple(data['left_quotes']), tuple(data['right_quotes']))


@dataclass(frozen=True)
class MaterialContentGroup:
    material_ids: tuple[str, ...]
    evidence: str  # exact_body or unresolved; neither establishes independence


@dataclass
class MaterialContentGrouping:
    groups: list[MaterialContentGroup]
    excluded: list[ExcludedMaterial]


def group_material_content(candidates: list[dict]) -> MaterialContentGrouping:
    """Group ready records by exact complete read_text, preserving first order.

    Caller supplies trip-linked/explicitly selected records with unique IDs.
    No whitespace/URL/title normalization, substring or similarity matching.
    Matching text is content evidence only, not proof of a shared article.
    Distinct groups remain unresolved relative to each other; their number must
    not be used as an independent-source count or to reduce supplement search.
    Relevance is not evaluated here. Inputs and collections are never changed.
    """
    ids = [material['id'] for material in candidates]
    if any(not isinstance(identifier, str) or not identifier.strip() for identifier in ids):
        raise ValueError('资料ID必须是非空字符串')
    if len(set(ids)) != len(ids):
        raise ValueError('候选资料ID不能重复')
    readable, excluded = filter_readable_materials(candidates)
    by_body: dict[str, list[str]] = {}
    for material in readable:
        by_body.setdefault(material['read_text'], []).append(material['id'])
    return MaterialContentGrouping(groups=[
        MaterialContentGroup(tuple(members), 'exact_body' if len(members) > 1 else 'unresolved')
        for members in by_body.values()
    ], excluded=excluded)
