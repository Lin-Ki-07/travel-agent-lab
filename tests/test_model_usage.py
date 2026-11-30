import unittest
import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core import model_usage
from core.llm_client import OpenAICompatibleClient
from core.exceptions import LLMError


class ModelUsageTests(unittest.TestCase):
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
