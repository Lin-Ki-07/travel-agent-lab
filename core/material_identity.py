"""Conservative content grouping; no independence claims or storage changes."""

from dataclasses import dataclass

from core.material_retrieval import ExcludedMaterial, filter_readable_materials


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
