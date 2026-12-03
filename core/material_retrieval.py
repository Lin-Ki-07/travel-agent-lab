"""User-material retrieval types and read-state filtering; no service calls."""

from dataclasses import dataclass, field
import json


@dataclass(frozen=True)
class MaterialSnippet:
    material_id: str
    title: str
    text: str
    source_url: str


@dataclass(frozen=True)
class ExcludedMaterial:
    material_id: str
    reason: str


@dataclass
class MaterialRetrievalResult:
    snippets: list[MaterialSnippet] = field(default_factory=list)
    excluded: list[ExcludedMaterial] = field(default_factory=list)


def filter_readable_materials(
    candidates: list[dict],
) -> tuple[list[dict], list[ExcludedMaterial]]:
    """Filter already-scoped records; passing does not establish relevance.

    Callers must supply only trip-linked or explicitly selected materials.
    Returned records are shallow copies; input records are never modified.
    """
    readable = []
    excluded = []

    for material in candidates:
        status = material.get('read_status')

        if status == 'unread':
            reason = 'unread'
        elif status == 'failed':
            reason = 'read_failed'
        elif status != 'ready':
            reason = 'unknown_read_status'
        else:
            text = material.get('read_text')
            if isinstance(text, str) and text.strip():
                readable.append(dict(material))
                continue
            reason = 'empty_read_text'

        excluded.append(ExcludedMaterial(material['id'], reason))

    return readable, excluded


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('相关性输出不能包含重复字段')
        result[key] = value
    return result


def parse_material_relevance(raw: str, material: dict) -> MaterialRetrievalResult:
    """Validate one response against one readable record, without service calls.

    Raises ValueError for invalid output; never returns partial quotations.
    Exact quotation matching establishes provenance, not relevance or accuracy.
    """
    text = material.get('read_text')
    if (material.get('read_status') != 'ready' or
            not isinstance(text, str) or not text.strip()):
        raise ValueError('资料必须已读取成功且正文非空')
    if not isinstance(raw, str):
        raise ValueError('相关性输出必须是JSON文本')
    try:
        data = json.loads(raw, object_pairs_hook=_unique_json_object)
    except json.JSONDecodeError as exc:
        raise ValueError('相关性输出不是合法JSON') from exc
    if not isinstance(data, dict) or set(data) != {'status', 'quotes'}:
        raise ValueError('相关性输出必须且仅包含status和quotes')
    status, quotes = data['status'], data['quotes']
    if status not in ('relevant', 'irrelevant', 'uncertain'):
        raise ValueError('未知的相关性状态')
    if not isinstance(quotes, list):
        raise ValueError('quotes必须是列表')
    if status != 'relevant':
        if quotes:
            raise ValueError('非相关状态不能携带引用')
        reason = 'irrelevant' if status == 'irrelevant' else 'relevance_uncertain'
        return MaterialRetrievalResult(
            excluded=[ExcludedMaterial(material['id'], reason)])
    if not quotes:
        raise ValueError('相关资料必须提供原文引用')
    for quote in quotes:
        if not isinstance(quote, str) or not quote.strip():
            raise ValueError('引用必须是非空文本')
        if quote not in text:
            raise ValueError('引用不是该资料正文中的连续原文')
    return MaterialRetrievalResult(snippets=[
        MaterialSnippet(material['id'], material['title'], quote, material['url'])
        for quote in quotes
    ])
