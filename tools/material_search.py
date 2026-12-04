"""Structured Tavily candidate adapter; no model or business database access."""
import os
from tavily import TavilyClient


def search_material_candidates(query):
    key = os.environ.get('TAVILY_API_KEY')
    if not key:
        raise RuntimeError('Search configuration unavailable')
    response = TavilyClient(api_key=key).search(query=query, search_depth='basic',
        include_answer=False, max_results=5, timeout=10)
    results = response.get('results')
    if not isinstance(results, list):
        raise RuntimeError('Search response unavailable')
    return results
