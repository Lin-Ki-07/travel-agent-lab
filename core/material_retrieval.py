"""User-material retrieval types and read-state filtering; no service calls."""

from dataclasses import dataclass, field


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
