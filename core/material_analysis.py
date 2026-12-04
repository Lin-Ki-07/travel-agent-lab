"""Bounded relevance -> pair assessment -> count orchestration; no storage."""

from copy import deepcopy
from dataclasses import dataclass

from core.material_identity import (MaterialIndependentCount, MaterialPairBatchResult,
                                    assess_material_pairs, count_independent_materials)
from core.material_retrieval import MaterialRetrievalResult, retrieve_material_snippets
from core.trip_models import TripRequest
from core.material_gaps import MaterialCoverage, assess_coverage, material_gaps


@dataclass(frozen=True)
class MaterialAnalysisResult:
    retrieval: MaterialRetrievalResult
    pair_batch: MaterialPairBatchResult
    count: MaterialIndependentCount
    relevance_calls: int
    pair_calls: int
    coverage: MaterialCoverage
    gaps: tuple[dict, ...]
    coverage_calls: int


class _CountingModel:
    def __init__(self, model):
        self.model = model
        self.calls = 0

    def generate(self, *args, **kwargs):
        self.calls += 1
        return self.model.generate(*args, **kwargs)


def analyze_materials(request: TripRequest, candidates: list[dict], llm, *,
                      max_relevance_calls: int, max_pair_calls: int,
                      max_relevance_input_chars: int, max_relevance_output_chars: int,
                      max_pair_input_chars: int, max_pair_output_chars: int,
                      max_coverage_calls: int = 0, max_coverage_input_chars: int = 20000,
                      max_coverage_output_chars: int = 4000) -> MaterialAnalysisResult:
    """Analyze an already-scoped snapshot with separately bounded model stages.

    Both stages' limits and unique IDs are checked before any generate call.
    Call ceilings are not shared: total generate calls cannot exceed their sum.
    They do not bound retries inside the injected client, tokens or money.
    Relevance failures remain per-record exclusions; pair failures stop later
    pair calls. UsageRecordingError propagates without returning a partial
    success. A count describes only the adopted relevant set, never completeness
    of retrieval: inspect retrieval.excluded before interpreting the result.
    No source loading, persistence, search decision or client creation occurs.
    Only relevant IDs enter quadratic pair collection. Caller limits scope size.
    """
    for name, value, minimum in (
        ('max_relevance_calls', max_relevance_calls, 0),
        ('max_pair_calls', max_pair_calls, 0),
        ('max_relevance_input_chars', max_relevance_input_chars, 1),
        ('max_relevance_output_chars', max_relevance_output_chars, 1),
        ('max_pair_input_chars', max_pair_input_chars, 1),
        ('max_pair_output_chars', max_pair_output_chars, 1),
        ('max_coverage_calls', max_coverage_calls, 0),
        ('max_coverage_input_chars', max_coverage_input_chars, 1),
        ('max_coverage_output_chars', max_coverage_output_chars, 1),
    ):
        if type(value) is not int or value < minimum:
            raise ValueError(f'{name} 必须是大于等于{minimum}的整数')
    if max_coverage_calls > 1:
        raise ValueError('覆盖调用上限必须为0或1')
    snapshot = deepcopy(candidates)
    trip = deepcopy(request)
    ids = [item['id'] for item in snapshot]
    if any(not isinstance(identifier, str) or not identifier.strip() for identifier in ids):
        raise ValueError('资料ID必须是非空字符串')
    if len(set(ids)) != len(ids):
        raise ValueError('候选资料ID不能重复')
    relevance_model = _CountingModel(llm)
    pair_model = _CountingModel(llm)
    retrieval = retrieve_material_snippets(trip, snapshot, relevance_model,
        max_calls=max_relevance_calls, max_input_chars=max_relevance_input_chars,
        max_output_chars=max_relevance_output_chars)
    relevant_ids = {snippet.material_id for snippet in retrieval.snippets}
    pair_batch = assess_material_pairs([item for item in snapshot if item['id'] in relevant_ids],
        pair_model, max_calls=max_pair_calls, max_input_chars=max_pair_input_chars,
        max_output_chars=max_pair_output_chars)
    count = count_independent_materials(snapshot, retrieval.snippets, list(pair_batch.pairs))
    coverage_model = _CountingModel(llm)
    coverage = assess_coverage(trip, retrieval.snippets, coverage_model,
        max_calls=max_coverage_calls, max_input_chars=max_coverage_input_chars,
        max_output_chars=max_coverage_output_chars)
    return MaterialAnalysisResult(retrieval, pair_batch, count,
        relevance_model.calls, pair_model.calls, coverage, material_gaps(retrieval, count, coverage),
        coverage_model.calls)
