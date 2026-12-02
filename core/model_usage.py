"""模型调用元数据账本；不保存消息、凭证或原始响应。"""

import json
import sqlite3
from contextlib import closing
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from core.exceptions import LLMError


DB_PATH = Path(__file__).resolve().parent.parent / "data" / "model_usage.db"
request_id: ContextVar[str | None] = ContextVar("model_request_id", default=None)
purpose: ContextVar[str] = ContextVar("model_purpose", default="cli.unspecified")
conversation_id: ContextVar[str | None] = ContextVar("model_conversation_id", default=None)
PENDING_REVIEW_AFTER = timedelta(hours=1)


class UsageRecordingError(LLMError, RuntimeError):
    """调用账本不可写；call_id 可用于排查可能已发生的模型消耗。"""

    def __init__(self, stage: str, call_id: str):
        self.stage = stage
        self.call_id = call_id
        super().__init__(f"模型调用记录{stage}失败（调用 ID：{call_id}）；请核对服务商用量后再重试")


def _connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.execute("""CREATE TABLE IF NOT EXISTS model_calls (
        call_id TEXT PRIMARY KEY, request_id TEXT NOT NULL, user_id TEXT,
        purpose TEXT NOT NULL, provider TEXT NOT NULL, requested_model TEXT NOT NULL,
        response_model TEXT, started_at TEXT NOT NULL, duration_ms REAL,
        status TEXT NOT NULL, error_type TEXT, input_tokens INTEGER,
        output_tokens INTEGER, total_tokens INTEGER, usage_details TEXT
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS model_calls_request ON model_calls(request_id)")
    if "conversation_id" not in {row[1] for row in db.execute("PRAGMA table_info(model_calls)")}:
        try:
            db.execute("ALTER TABLE model_calls ADD COLUMN conversation_id TEXT")
        except sqlite3.OperationalError:
            if "conversation_id" not in {row[1] for row in db.execute("PRAGMA table_info(model_calls)")}:
                raise
    db.execute("CREATE INDEX IF NOT EXISTS model_calls_conversation ON model_calls(conversation_id)")
    return db


def start_call(provider, model, db_path=None):
    call_id = uuid4().hex
    try:
        with closing(_connect(db_path or DB_PATH)) as db, db:
            db.execute("""INSERT INTO model_calls
                (call_id,request_id,purpose,provider,requested_model,started_at,status,conversation_id)
                VALUES (?,?,?,?,?,?,?,?)""", (call_id, request_id.get() or uuid4().hex,
                purpose.get(), provider, model, datetime.now(timezone.utc).isoformat(), "pending", conversation_id.get()))
    except (sqlite3.Error, OSError) as exc:
        raise UsageRecordingError("开始", call_id) from exc
    return call_id


def _count(value):
    return value if type(value) is int and value >= 0 else None


def finish_call(call_id, duration_ms, status, response=None, error_type=None, db_path=None):
    usage = getattr(response, "usage", None)
    raw = usage.model_dump() if usage is not None and hasattr(usage, "model_dump") else {}
    # 只保留已知用量字段中的非负整数，不持久化服务商任意扩展文本。
    allowed = ("prompt_tokens", "completion_tokens", "total_tokens",
               "prompt_cache_hit_tokens", "prompt_cache_miss_tokens")
    details = {key: _count(raw[key]) for key in allowed if key in raw}
    for key in ("prompt_tokens_details", "completion_tokens_details"):
        if isinstance(raw.get(key), dict):
            details[key] = {k: _count(v) for k, v in raw[key].items() if _count(v) is not None}
    try:
        with closing(_connect(db_path or DB_PATH)) as db, db:
            cursor = db.execute("""UPDATE model_calls SET duration_ms=?,status=?,response_model=?,
                error_type=?,input_tokens=?,output_tokens=?,total_tokens=?,usage_details=?
                WHERE call_id=? AND status='pending'""", (duration_ms, status, getattr(response, "model", None),
                error_type, _count(raw.get("prompt_tokens")), _count(raw.get("completion_tokens")),
                _count(raw.get("total_tokens")), json.dumps(details), call_id))
            if cursor.rowcount != 1:
                raise UsageRecordingError("完成", call_id)
    except (sqlite3.Error, OSError) as exc:
        raise UsageRecordingError("完成", call_id) from exc


def _flag_old_pending(items, now=None):
    threshold = (now or datetime.now(timezone.utc)) - PENDING_REVIEW_AFTER
    for item in items:
        item["requires_reconciliation"] = (
            item["status"] == "pending" and datetime.fromisoformat(item["started_at"]) <= threshold
        )
    return items


def list_calls(request=None, limit=100, db_path=None):
    """本地服务函数查询；尚未开放无鉴权的HTTP账本接口。"""
    if not 1 <= limit <= 1000:
        raise ValueError("limit 必须在1至1000之间")
    with closing(_connect(db_path or DB_PATH)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""SELECT * FROM model_calls WHERE (? IS NULL OR request_id=?)
            ORDER BY started_at,call_id LIMIT ?""", (request, request, limit)).fetchall()
    result = _flag_old_pending([dict(row) for row in rows])
    for item in result:
        item["usage_details"] = json.loads(item["usage_details"]) if item["usage_details"] else None
    return result


def conversation_usage(identifier, db_path=None):
    threshold = (datetime.now(timezone.utc) - PENDING_REVIEW_AFTER).isoformat()
    with closing(_connect(db_path or DB_PATH)) as db:
        db.row_factory = sqlite3.Row
        summary = dict(db.execute("""SELECT COUNT(*) AS calls,
            COALESCE(SUM(input_tokens),0) AS input_tokens,
            COALESCE(SUM(output_tokens),0) AS output_tokens,
            COALESCE(SUM(CASE WHEN input_tokens IS NULL OR output_tokens IS NULL THEN 1 ELSE 0 END),0) AS unknown_calls,
            COALESCE(SUM(CASE WHEN status='pending' AND started_at<=? THEN 1 ELSE 0 END),0) AS reconciliation_calls
            FROM model_calls WHERE conversation_id=?""", (threshold, identifier)).fetchone())
        rows = db.execute("SELECT * FROM model_calls WHERE conversation_id=? ORDER BY started_at DESC,call_id DESC LIMIT 100",
                          (identifier,)).fetchall()
    calls = _flag_old_pending([dict(row) for row in rows])
    for item in calls:
        item["usage_details"] = json.loads(item["usage_details"]) if item["usage_details"] else None
    return {"summary": summary, "calls": calls, "truncated": summary["calls"] > len(calls)}
