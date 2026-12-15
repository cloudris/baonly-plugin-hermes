"""验证先清理、后检查，以及拒绝时不回传内容。"""
import asyncio
import json
import os
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_baonly import Context, DM, GROUP, SAMPLE, KEY, FOOTER, Plugin, baonly, mock_client, output_check


def entry(fn):
    return SimpleNamespace(load=lambda: fn)


class CheckTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.checks = self.enterContext(patch.object(output_check, "providers", return_value=()))
        self.enterContext(patch.object(baonly.settings, "_session_type", return_value=""))
        self.enterContext(patch.dict(os.environ, {"BAONLY_API_KEY": KEY}))
        self.enterContext(mock_client(lambda request: self.fail("输出检查测试不应请求查询站。")))
        self.plugin = Plugin(Context())

    async def test_optional_without_providers(self):
        with self.assertNoLogs(output_check.__name__, level="WARNING"):
            self.assertIn(FOOTER, await self.plugin.command("help", source=DM))
            result = await self.plugin.detail_tool({}, source=GROUP)
            self.assertIn("reply", json.loads(result))

    async def test_required_without_providers_logs_only_fixed_message(self):
        plugin = Plugin(Context(require_output_check=True, footer_group="不应记录的署名"))
        with self.assertLogs(output_check.__name__, level="WARNING") as logs:
            with patch.object(baonly, "run", return_value={"error": "不应记录的内容"}):
                self.assertIsNone(await plugin.command("help", source=DM))
                self.assertIsNone(await plugin.command("detail 私密关键词", source=GROUP))
                self.assertIsNone(await plugin.shortcut("", source=GROUP))
                self.assertEqual(await plugin.query_tool({}, source=GROUP), "{}")
                self.assertEqual(await plugin.detail_tool({"event_id": "evt_42"}, source=DM), "{}")
        self.assertEqual([r.getMessage() for r in logs.records], ["未发现输出检查提供者"] * 5)
        self.assertTrue(all(not r.args and not r.exc_info for r in logs.records))

    async def test_required_entry_point_and_removal(self):
        plugin = Plugin(Context(require_output_check=True, footer_group="来源：同人展"))
        seen = []
        self.checks.return_value = (entry(lambda **payload: seen.append(payload["text"]) or True),)
        with self.assertNoLogs(output_check.__name__, level="WARNING"):
            text = await plugin.command("help", source=GROUP)
            result = await plugin.detail_tool({}, source=GROUP)
        self.assertTrue(text.endswith("\n\n来源：同人展"))
        self.assertTrue(json.loads(result)["reply"].endswith("\n\n来源：同人展"))
        self.assertEqual(seen, [text, result])
        self.checks.return_value = ()
        with self.assertLogs(output_check.__name__, level="WARNING") as logs:
            self.assertIsNone(await plugin.command("help", source=GROUP))
        self.assertEqual([r.getMessage() for r in logs.records], ["未发现输出检查提供者"])

    async def test_required_tool_alone_or_with_other_providers(self):
        plugin = Plugin(Context(require_output_check=True))
        with self.assertNoLogs(output_check.__name__, level="WARNING"):
            with patch.object(output_check, "_tool_allows", return_value=True):
                self.assertIn(FOOTER, await plugin.command("help", source=DM))
                self.checks.return_value = (entry(lambda **kw: False),)
                self.assertIsNone(await plugin.command("help", source=DM))
            self.checks.return_value = (entry(lambda **kw: True),)
            with patch.object(output_check, "_tool_allows", return_value=False):
                self.assertEqual(await plugin.detail_tool({}, source=DM), "{}")

    async def test_no_missing_provider_warning_for_denial_or_failure(self):
        plugin = Plugin(Context(require_output_check=True))
        with self.assertNoLogs(output_check.__name__, level="WARNING"):
            self.checks.return_value = (entry(lambda **kw: False),)
            self.assertIsNone(await plugin.command("help"))
            self.checks.side_effect = RuntimeError("发现失败")
            self.assertIsNone(await plugin.command("help"))

    async def test_final_payload_and_dynamic_discovery(self):
        recorded = []

        def accept(**payload):
            recorded.append(payload)
            return True

        async def accept_async(**payload):
            await asyncio.sleep(0)
            recorded.append(payload)
            return True

        self.assertIn(FOOTER, await self.plugin.command("help", source=DM))
        self.checks.return_value = (entry(accept), entry(accept_async))
        text = await self.plugin.command("help", source=GROUP)
        self.assertEqual(recorded, [{"text": text, "kind": "command", "chat_type": "group"}] * 2)
        self.assertIn(FOOTER, text)
        self.assertNotIn("https:", text)
        self.checks.return_value = (entry(lambda **kw: False),)
        self.assertIsNone(await self.plugin.command("help"))
        self.checks.return_value = ()
        self.assertIn(FOOTER, await self.plugin.command("help"))
        self.assertEqual(self.checks.call_count, 4)

    async def test_only_explicit_true(self):
        for result in (False, None, "true", "拒绝", 1, {"allow": True}):
            self.checks.return_value = (entry(lambda **kw: True), entry(lambda **kw: result))
            self.assertIsNone(await self.plugin.command("help", source=DM))

    async def test_all_routes(self):
        records = []

        def deny(**kw):
            records.append(kw)
            return False

        self.checks.return_value = (entry(deny),)
        data = dict(SAMPLE, eventUrl="https://example.org/event", description="https://example.org/info")
        with patch.object(baonly, "run", return_value=data):
            self.assertIsNone(await self.plugin.command("detail evt_42", source=GROUP))
            self.assertEqual(await self.plugin.detail_tool({"event_id": "evt_42"}, source=GROUP), "{}")
        with patch.object(baonly, "run", return_value={"events": [data], "page": 1}):
            self.assertIsNone(await self.plugin.command("query", source=GROUP))
            self.assertIsNone(await self.plugin.shortcut("", source=GROUP))
            self.assertEqual(await self.plugin.query_tool({}, source=GROUP), "{}")
        self.assertIsNone(await self.plugin.command("detail", source=GROUP))
        self.assertIsNone(await self.plugin.command("help", source=GROUP))
        os.environ.pop("BAONLY_API_KEY")
        self.assertIsNone(await self.plugin.shortcut("", source=GROUP))
        self.assertEqual(len(records), 8)
        for record in records:
            self.assertNotIn("example.org", record["text"])
            self.assertNotIn(KEY, record["text"])
            self.assertIn(FOOTER, record["text"])

    async def test_tool_payload_checked_verbatim(self):
        records = []
        self.checks.return_value = (entry(lambda **kw: records.append(kw) or True),)
        with patch.object(baonly, "run", return_value={"error": "示例错误"}):
            value = await self.plugin.query_tool({}, source=DM)
        self.assertTrue(json.loads(value)["reply"].endswith(FOOTER))
        self.assertEqual(records, [{"text": value, "kind": "tool", "chat_type": "private"}])

    async def test_exceptions(self):
        def fail(**kw):
            raise RuntimeError("内部异常")

        async def cancel(**kw):
            raise asyncio.CancelledError()

        for item in (entry(fail), entry(cancel), SimpleNamespace(load=fail), entry(None)):
            self.checks.return_value = (item,)
            self.assertIsNone(await self.plugin.command("help"))
        self.checks.side_effect = RuntimeError("发现失败")
        self.assertIsNone(await self.plugin.command("help"))

    async def test_sync_timeout(self):
        stop = threading.Event()
        try:
            self.checks.return_value = (entry(lambda **kw: stop.wait(2)),)
            quick = Plugin(Context(output_check_timeout=0.05))
            start = time.monotonic()
            self.assertIsNone(await quick.command("help"))
            self.assertLess(time.monotonic() - start, 1)
        finally:
            stop.set()

    async def test_async_timeout(self):
        async def slow(**kw):
            await asyncio.sleep(2)
            return True

        self.checks.return_value = (entry(slow),)
        quick = Plugin(Context(output_check_timeout=0.05))
        self.assertIsNone(await quick.command("help"))

    async def test_discovery_timeout(self):
        self.checks.side_effect = lambda: time.sleep(0.2) or ()
        self.assertIsNone(await Plugin(Context(output_check_timeout=0.04)).command("help"))

    async def test_one_deadline(self):
        def slow(**kw):
            time.sleep(0.08)
            return True

        self.checks.return_value = (entry(slow), entry(slow))
        self.assertIsNone(await Plugin(Context(output_check_timeout=0.12)).command("help"))


if __name__ == "__main__":
    unittest.main()
