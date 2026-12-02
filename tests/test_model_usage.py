import unittest
import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core import model_usage
from core.llm_client import OpenAICompatibleClient
from core.exceptions import LLMError


class ModelUsageTests(unittest.TestCase):
    def test_conversation_summary_isolated_and_unknown_preserved(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "usage.db"
            token = model_usage.conversation_id.set("chat-one")
            try:
                identifier = model_usage.start_call("test", "model", path)
                model_usage.finish_call(identifier, 5, "failed", db_path=path)
            finally:
                model_usage.conversation_id.reset(token)
            model_usage.start_call("test", "legacy", path)
            result = model_usage.conversation_usage("chat-one", path)
            self.assertEqual(result["summary"]["calls"], 1)
            self.assertEqual(result["summary"]["unknown_calls"], 1)
            self.assertIsNone(result["calls"][0]["input_tokens"])
            self.assertEqual(model_usage.conversation_usage("other", path)["summary"]["calls"], 0)

    def test_web_context_headers_and_cleanup(self):
        import api
        async def run():
            async def next_request(request):
                self.assertIsNotNone(model_usage.request_id.get())
                self.assertEqual(model_usage.purpose.get(), "planning")
                return SimpleNamespace(headers={})
            response = await api.model_request_context(
                SimpleNamespace(url=SimpleNamespace(path="/api/plans")), next_request)
            self.assertEqual(len(response.headers["X-Request-ID"]), 32)
            self.assertIsNone(model_usage.request_id.get())
            self.assertEqual(model_usage.purpose.get(), "cli.unspecified")
        asyncio.run(run())

    def test_success_failure_missing_usage_and_repeated_calls(self):
        with TemporaryDirectory() as directory, patch.object(model_usage, "DB_PATH", Path(directory) / "usage.db"):
            client = OpenAICompatibleClient("test-model", "dummy", "https://example.invalid", provider="test")
            usage = Mock()
            usage.model_dump.return_value = {"prompt_tokens": 10, "completion_tokens": 4,
                "total_tokens": 14, "prompt_tokens_details": {"cached_tokens": 6}, "secret": "omit"}
            success = SimpleNamespace(usage=usage, model="actual-model",
                choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))])
            empty = SimpleNamespace(usage=usage, model="actual-model", choices=[])
            client.client.chat.completions.create = Mock(side_effect=[success, empty, RuntimeError("sensitive text")])
            token = model_usage.request_id.set("request-1")
            try:
                self.assertEqual(client.generate([], "prompt"), "ok")
                with self.assertRaises(LLMError):
                    client.generate([], "prompt")
                with self.assertRaises(RuntimeError):
                    client.generate([], "prompt")
            finally:
                model_usage.request_id.reset(token)
            rows = model_usage.list_calls("request-1")
            self.assertEqual(len(rows), 3)
            self.assertEqual([r["status"] for r in rows], ["succeeded", "failed", "failed"])
            self.assertEqual(rows[1]["input_tokens"], 10)
            self.assertIsNone(rows[2]["input_tokens"])
            self.assertEqual(rows[0]["usage_details"]["prompt_tokens_details"]["cached_tokens"], 6)
            self.assertNotIn("sensitive", str(rows))
            self.assertNotIn("secret", str(rows))
            self.assertTrue(all(r["duration_ms"] >= 0 for r in rows))

    def test_thread_context_isolation_and_pending_persistence(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "usage.db"
            # 初始化后并发写入，各线程独立请求上下文。
            model_usage.list_calls(db_path=path)
            def record(identifier):
                token = model_usage.request_id.set(identifier)
                try:
                    return model_usage.start_call("provider", "model", path)
                finally:
                    model_usage.request_id.reset(token)
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(record, ["one", "two"]))
            for identifier in ("one", "two"):
                rows = model_usage.list_calls(identifier, db_path=path)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["status"], "pending")
                self.assertIsNone(rows[0]["user_id"])

    def test_recording_start_failure_prevents_untracked_provider_call(self):
        client = OpenAICompatibleClient("test-model", "dummy", "https://example.invalid", provider="test")
        client.client.chat.completions.create = Mock()
        with patch.object(model_usage, "_connect", side_effect=sqlite3.OperationalError("disk unavailable")):
            with self.assertRaises(model_usage.UsageRecordingError) as caught:
                client.generate([], "prompt")
        self.assertEqual(caught.exception.stage, "开始")
        client.client.chat.completions.create.assert_not_called()

    def test_missing_finish_row_is_reported_for_reconciliation(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "usage.db"
            with self.assertRaises(model_usage.UsageRecordingError) as caught:
                model_usage.finish_call("missing-call", 5, "succeeded", db_path=path)
            self.assertEqual(caught.exception.call_id, "missing-call")
            self.assertEqual(caught.exception.stage, "完成")

    def test_finish_write_failure_identifies_possible_provider_charge(self):
        with TemporaryDirectory() as directory, patch.object(model_usage, "DB_PATH", Path(directory) / "usage.db"):
            client = OpenAICompatibleClient("test-model", "dummy", "https://example.invalid", provider="test")
            client.client.chat.completions.create = Mock(return_value=SimpleNamespace(
                usage=None, model="test-model", choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))]))
            connect = model_usage._connect
            calls = 0
            def fail_second_connect(path):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise sqlite3.OperationalError("disk unavailable")
                return connect(path)
            with patch.object(model_usage, "_connect", side_effect=fail_second_connect):
                with self.assertRaises(model_usage.UsageRecordingError) as caught:
                    client.generate([], "prompt")
            self.assertEqual(caught.exception.stage, "完成")
            client.client.chat.completions.create.assert_called_once()
            self.assertEqual(model_usage.list_calls(db_path=Path(directory) / "usage.db")[0]["status"], "pending")

    def test_old_pending_is_flagged_without_claiming_it_failed(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "usage.db"
            token = model_usage.conversation_id.set("chat-one")
            try:
                old_call = model_usage.start_call("test", "model", path)
                recent_call = model_usage.start_call("test", "model", path)
            finally:
                model_usage.conversation_id.reset(token)
            with closing(model_usage._connect(path)) as db, db:
                db.execute("UPDATE model_calls SET started_at=? WHERE call_id=?", (
                    (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(), old_call))
            result = model_usage.conversation_usage("chat-one", path)
            self.assertEqual(result["summary"]["reconciliation_calls"], 1)
            by_id = {row["call_id"]: row for row in result["calls"]}
            self.assertTrue(by_id[old_call]["requires_reconciliation"])
            self.assertFalse(by_id[recent_call]["requires_reconciliation"])
            self.assertEqual(by_id[old_call]["status"], "pending")
