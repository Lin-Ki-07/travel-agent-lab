"""Explicit read-only selection. No business imports, writes, or external queries."""
import copy
import hashlib
import json
import sqlite3
import threading
from pathlib import Path

MAX_BYTES = 8 * 1024 * 1024
MAX_PLANS = 20


def read_selection(database, ids):
    if not 1 <= len(ids) <= MAX_PLANS or len(set(ids)) != len(ids):
        raise ValueError('请选择1至20份不同的已保存行程')
    connection = sqlite3.connect(Path(database).resolve().as_uri() + '?mode=ro', uri=True)
    try:
        connection.execute('PRAGMA query_only=ON')
        connection.execute('BEGIN')
        plans = []
        for plan_id in ids:
            row = connection.execute('SELECT schema_version,itinerary_json FROM saved_plans WHERE plan_id=?', (plan_id,)).fetchone()
            if row is None or row[0] != 1:
                raise ValueError('所选行程已删除或版本不兼容，请刷新列表')
            if len(row[1].encode('utf-8')) > MAX_BYTES:
                raise ValueError('所选资料过大，请减少选择')
            data = json.loads(row[1])
            allowed = {'request', 'places', 'daily_plans', 'estimated_total_cny', 'generated_at', 'web_evidence'}
            if not isinstance(data, dict) or set(data) - allowed or not isinstance(data.get('daily_plans'), list) or not isinstance(data.get('places'), list):
                raise ValueError('所选行程格式不兼容')
            payload = dict(protocol_version=1, schema_version=1, plan_id=plan_id, itinerary=data, read_only=True)
            payload['revision'] = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            plans.append(payload)
        result = dict(protocol_version=1, collection_version=1, plans=plans)
        if len(json.dumps(result, ensure_ascii=False).encode()) > MAX_BYTES:
            raise ValueError('所选资料过大，请减少选择')
        return result
    finally:
        connection.close()


class Selection:
    def __init__(self):
        self._lock = threading.Lock()
        self._value = dict(protocol_version=1, collection_version=1, plans=[])

    def replace(self, value):
        with self._lock:
            self._value = copy.deepcopy(value)

    def read(self):
        with self._lock:
            return copy.deepcopy(self._value)
