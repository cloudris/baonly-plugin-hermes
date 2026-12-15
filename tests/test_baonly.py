"""离线功能测试。从插件目录运行 python -m unittest discover -s tests -v。"""
import asyncio
import importlib.util
import json
import os
import socket
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

# 直接加载当前源码，兼容仓库名、下载目录名与实际安装目录名不同的情况。
spec = importlib.util.spec_from_file_location("baonly", Path(__file__).resolve().parents[1] / "__init__.py")
baonly = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = baonly
spec.loader.exec_module(baonly)
from baonly import output_check, Plugin
from baonly.modules.api import ApiError, BaonlyClient, EventQuery
from baonly.sanitize import FOOTER

KEY = "example-offline-test-key"
SAMPLE = {
    "id": "evt_42", "title": "深圳 蔚蓝档案 ONLY", "status": "upcoming",
    "city": {"name": "深圳市", "province": "广东省"},
    "venue": {"name": "示例展馆", "address": "示例路"},
    "startAt": "2027-03-01T17:00:00Z", "endAt": "2027-03-02T09:00:00Z",
    "tickets": [{"name": "普通票", "priceCents": 6500}],
    "mobileTicketUrl": "https://example.org/tickets/42", "markers": ["venueChanged"],
}
DM = SimpleNamespace(chat_type="dm")
GROUP = {"chat_type": "group"}


def mock_client(responder):
    factory = httpx.AsyncClient

    def offline(**kwargs):
        if "transport" not in kwargs:
            kwargs["transport"] = httpx.MockTransport(responder)
        if not isinstance(kwargs["transport"], httpx.MockTransport):
            raise AssertionError("离线测试只允许模拟传输。")
        return factory(**kwargs)

    return patch.object(httpx, "AsyncClient", side_effect=offline)


class Context:
    def __init__(self, **settings):
        self.get_config = settings.get
        self.commands = {}
        self.tools = {}
        self.schemas = {}

    def register_command(self, name, handler, description, **kwargs):
        self.commands[name] = handler

    def register_tool(self, name, handler, **kwargs):
        self.tools[name] = handler
        self.schemas[name] = kwargs["schema"]


class PluginTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.requests = []
        self.code = 200
        self.body = None
        self.search_page = None
        self.enterContext(patch.dict(os.environ, {"BAONLY_API_KEY": KEY}))
        self.client_factory = self.enterContext(mock_client(self.reply))
        self.enterContext(patch.object(output_check, "providers", return_value=()))
        self.enterContext(patch.object(baonly.settings, "_session_type", return_value=""))

    def reply(self, request):
        self.requests.append(request)
        self.assertEqual(request.method, "GET")
        self.assertEqual(request.url.host, "www.baonly.cn")
        self.assertEqual(request.headers["x-api-key"], KEY)
        self.assertNotIn(KEY, str(request.url))
        if self.body is not None:
            return httpx.Response(self.code, json=self.body)
        if request.url.path == "/api/public/events":
            if self.search_page is not None:
                return httpx.Response(self.code, json=self.search_page)
            return httpx.Response(self.code, json={"items": [SAMPLE], "total": 1, "pageCount": 1})
        if request.url.path == "/api/public/events/evt_42":
            return httpx.Response(self.code, json=SAMPLE)
        return httpx.Response(404)

    def assert_signed(self, text):
        self.assertTrue(text.endswith("\n\n数据来源：www.baonly.cn"), text)
        self.assertEqual(text.count(FOOTER), 1)
        self.assertNotIn(KEY, text)

    def test_registered_tool_descriptions_include_aliases(self):
        ctx = Context(main_command="expo", shortcut_command="ex")
        baonly.register(ctx)
        self.assertEqual(set(ctx.schemas), {"baonly_query_events", "baonly_event_detail"})
        for name, spec in ctx.schemas.items():
            for alias in ("BAO", "BA Only", "蔚蓝档案 ONLY", "碧蓝档案 ONLY", "蔚蓝档案同人展"):
                with self.subTest(tool=name, alias=alias):
                    self.assertIn(alias, spec["description"])

    def test_new_settings_defaults_and_validation(self):
        cfg = Plugin(Context()).cfg
        self.assertIs(cfg.force_ipv4, False)
        self.assertIs(cfg.require_output_check, False)
        self.assertEqual(cfg.footer_group, "数据来源：www.baonly.cn")
        self.assertEqual(cfg.footer_private, cfg.footer_group)
        self.assertIs(Plugin(Context(require_output_check="false")).cfg.require_output_check, False)
        self.assertIs(Plugin(Context(require_output_check="true")).cfg.require_output_check, True)
        for invalid in ({"require_output_check": "invalid"}, {"force_ipv4": "invalid"},
                        {"footer_group": "  "}, {"footer_private": 1}):
            with self.assertRaises(ValueError):
                Plugin(Context(**invalid))

    async def test_default_and_disabled_ipv4_leave_httpx_unchanged(self):
        with patch.object(httpx, "AsyncHTTPTransport") as transport:
            for cfg in ({}, {"force_ipv4": False}, {"force_ipv4": "false"}):
                self.client_factory.reset_mock()
                result = await Plugin(Context(**cfg)).query_tool({"force_ipv4": True}, source=DM)
                self.assertIn("evt_42", result)
                self.client_factory.assert_called_once()
                self.assertNotIn("transport", self.client_factory.call_args.kwargs)
                self.assertNotIn("local_address", self.client_factory.call_args.kwargs)
            transport.assert_not_called()

    async def test_forced_ipv4_all_routes_share_selected_transport(self):
        plugin = Plugin(Context(force_ipv4=True))
        for handler, args, count in (
            (plugin.shortcut, "深圳市", 1),
            (plugin.command, "query", 1),
            (plugin.command, "detail 深圳", 2),
            (plugin.command, "detail evt_42", 1),
            (plugin.query_tool, {"force_ipv4": False}, 1),
            (plugin.detail_tool, {"event_id": "evt_42"}, 1),
        ):
            with self.subTest(route=handler.__name__, args=args):
                self.requests.clear()
                self.client_factory.reset_mock()
                mock = httpx.MockTransport(self.reply)
                with patch.object(httpx, "AsyncHTTPTransport", return_value=mock) as transport:
                    result = await handler(args, source=GROUP)
                transport.assert_called_once_with(local_address="0.0.0.0")
                self.client_factory.assert_called_once()
                options = self.client_factory.call_args.kwargs
                self.assertIs(options["transport"], mock)
                self.assertIs(options["follow_redirects"], False)
                self.assertEqual(len(self.requests), count)
                self.assertIn("evt_42", result)

    async def test_ipv4_unavailable_no_fallback(self):
        plugin = Plugin(Context(force_ipv4=True, footer_group="来源：同人展"))
        for error in (socket.gaierror(socket.EAI_NONAME, KEY), httpx.ConnectError(KEY)):
            attempts = []

            def unavailable(request):
                attempts.append(request.url.path)
                raise error

            self.client_factory.reset_mock()
            with patch.object(httpx, "AsyncHTTPTransport",
                              side_effect=lambda **kw: httpx.MockTransport(unavailable)):
                reply = await plugin.command("detail 深圳", source=GROUP)
                data = json.loads(await plugin.detail_tool({"event_id": "evt_42"}, source=GROUP))
            self.assertEqual(reply, "无法通过 IPv4 连接查询站\n\n来源：同人展")
            self.assertEqual(data, {"error": "无法通过 IPv4 连接查询站", "reply": reply})
            self.assertEqual(attempts, ["/api/public/events", "/api/public/events/evt_42"])
            self.assertEqual(self.client_factory.call_count, 2)

    async def test_ipv4_does_not_mislabel_other_errors(self):
        with patch.object(baonly, "lookup", side_effect=httpx.ConnectError(KEY)):
            self.assertIn("暂时无法连接查询站", await baonly.command("query"))
        plugin = Plugin(Context(force_ipv4=True))
        with patch.object(baonly, "lookup", side_effect=httpx.ReadTimeout(KEY)):
            self.assertIn("超时", await plugin.command("query"))
        self.code = 403
        with patch.object(httpx, "AsyncHTTPTransport", return_value=httpx.MockTransport(self.reply)):
            self.assertIn("HTTP 403", await plugin.command("query"))

    async def test_group_only_footer_keeps_private_default(self):
        label = "数据来源：BAOnly"
        plugin = Plugin(Context(footer_group=label))
        for kind in ("group", "channel", "thread", "unknown", None):
            with self.subTest(kind=kind):
                for text in (await plugin.command("help", chat_type=kind),
                             await plugin.command("detail evt_42", chat_type=kind),
                             await plugin.command("detail", chat_type=kind),
                             await plugin.shortcut("", chat_type=kind)):
                    self.assertTrue(text.endswith("\n\n" + label), text)
                    self.assertEqual(text.count(label), 1)
                    self.assertNotIn("www.baonly.cn", text)
        self.assert_signed(await plugin.command("help", source=DM))
        self.assert_signed(await baonly.command("help", source=GROUP))

    async def test_independent_footers_in_commands_and_tools(self):
        plugin = Plugin(Context(footer_private="私聊来源：展会站", footer_group="群聊来源：展会站",
                                show_links_in_groups=True, show_links_in_private=False))
        for source, label in ((DM, "私聊来源：展会站"), (GROUP, "群聊来源：展会站"),
                              ({"chat_type": "dm", "shared_session": True}, "群聊来源：展会站")):
            replies = [
                await plugin.command("query", source=source),
                json.loads(await plugin.query_tool({}, source=source))["reply"],
                json.loads(await plugin.detail_tool({"event_id": "evt_42"}, source=source))["reply"],
                json.loads(await plugin.detail_tool({}, source=source))["reply"],
            ]
            for text in replies:
                self.assertTrue(text.endswith("\n\n" + label), text)
                self.assertNotIn(FOOTER, text)

    async def test_serialization_error_uses_selected_footer(self):
        plugin = Plugin(Context(footer_group="来源：同人展"))
        with patch.object(baonly, "run", return_value={"events": [], "total": float("nan")}):
            result = json.loads(await plugin.query_tool({}, source=GROUP))
        self.assertIn("error", result)
        self.assertTrue(result["reply"].endswith("\n\n来源：同人展"))
        self.assertNotIn(FOOTER, result["reply"])

    async def test_no_secret(self):
        os.environ.pop("BAONLY_API_KEY")
        self.assertIn("/baonly query", await baonly.command("帮助"))
        text = await baonly.command("query")
        self.assertIn("密钥", text)
        self.assert_signed(text)
        self.assertEqual(self.requests, [])

    async def test_query(self):
        text = await baonly.command("query upcoming 深圳市", source=GROUP)
        self.assert_signed(text)
        for fragment in ("2027.03.02", "地点变更", "即将举办", "evt_42", "私聊发送 /baonly detail <ID> 获取链接"):
            self.assertIn(fragment, text)
        self.assertNotIn("upcoming", text)
        params = self.requests[0].url.params
        self.assertEqual(params["cityName"], "深圳市")
        self.assertEqual(params["includePast"], "false")
        self.assertEqual(params["pageSize"], "8")
        await baonly.command("查询 已结束 深圳市 2")
        self.assertEqual(self.requests[-1].url.params["page"], "2")
        self.assertEqual(self.requests[-1].url.params["includePast"], "true")
        self.assertEqual(self.requests[-1].url.params["status"], "past")

    async def test_no_results(self):
        text = await baonly.shortcut("上海市")
        self.assertIn("没有符合条件", text)
        self.assert_signed(text)

    async def test_detail(self):
        text = await baonly.command("详情 evt_42", source=DM)
        self.assert_signed(text)
        self.assertIn("普通票 · 65元", text)
        self.assertIn("https://www.baonly.cn/event/evt_42", text)
        self.assertIn(SAMPLE["mobileTicketUrl"], text)
        self.assertEqual(len(self.requests), 1)

    async def test_keyword(self):
        text = await baonly.command("detail 深圳 蔚蓝档案", source=GROUP)
        self.assertIn("示例展馆", text)
        self.assertIn("私聊发送 /baonly detail evt_42 获取链接", text)
        self.assertNotIn("https:", text)
        self.assertEqual(self.requests[0].url.params["q"], "深圳 蔚蓝档案")
        self.assertEqual([r.url.path for r in self.requests],
                         ["/api/public/events", "/api/public/events/evt_42"])

    async def test_empty_search(self):
        self.search_page = {"items": [], "pageCount": 9999}
        text = await baonly.command("detail 未知展会")
        self.assertEqual(text, "没有找到匹配的活动\n\n" + FOOTER)
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.requests[0].url.params["q"], "未知展会")

    async def test_empty_keyword_tool(self):
        self.search_page = {"items": [], "pageCount": 99}
        data = json.loads(await baonly.query_tool({"q": "不存在"}))
        self.assertEqual(data["events"], [])
        self.assertEqual(data["reply"], "没有找到匹配的活动\n\n" + FOOTER)
        self.assertEqual(len(self.requests), 1)

    async def test_id_miss_stops_after_one_detail(self):
        text = await baonly.command("detail evt_missing")
        self.assertEqual(text, "没有找到匹配的活动\n\n" + FOOTER)
        self.assertEqual([r.url.path for r in self.requests], ["/api/public/events/evt_missing"])

    async def test_ambiguous_keyword(self):
        text = await baonly.command("详情 q:ONLY")
        self.assertIn("示例展馆", text)
        self.assertEqual(self.requests[0].url.params["q"], "ONLY")
        self.assertEqual([r.url.path for r in self.requests],
                         ["/api/public/events", "/api/public/events/evt_42"])

    async def test_no_candidates_after_ranking(self):
        self.search_page = {"items": [SAMPLE], "pageCount": 200}
        text = await baonly.command("详情 不匹配的活动")
        self.assertEqual(text, "没有找到匹配的活动\n\n" + FOOTER)
        self.assertEqual(len(self.requests), 1)

    async def test_missing_top_detail_does_not_retry(self):
        self.search_page = {"items": [dict(SAMPLE, id="gone"), SAMPLE], "pageCount": 8}
        text = await baonly.command("detail 深圳")
        self.assertEqual(text, "没有找到匹配的活动\n\n" + FOOTER)
        self.assertEqual([r.url.path for r in self.requests],
                         ["/api/public/events", "/api/public/events/gone"])

    async def test_request_budget_before_http(self):
        async with httpx.AsyncClient(headers={"x-api-key": KEY}) as http:
            client = BaonlyClient(http)
            await client.list_events(EventQuery(q="深圳"))
            with self.assertRaises(ApiError):
                await client.list_events(EventQuery(page=2))
            await client.get_event("evt_42")
            with self.assertRaises(ApiError):
                await client.get_event("evt_43")
            with self.assertRaises(ApiError):
                await client.list_events(EventQuery())
        self.assertEqual(len(self.requests), 2)

    async def test_each_invocation_has_its_own_budget(self):
        await baonly.command("help")
        await baonly.command("detail q:")
        self.assertEqual(len(self.requests), 0)
        await baonly.shortcut("深圳市")
        await baonly.command("query all 深圳市 4")
        self.assertEqual([r.url.params["page"] for r in self.requests], ["1", "4"])
        await asyncio.gather(baonly.command("详情 深圳"), baonly.command("detail 广档"))
        self.assertEqual(len(self.requests), 5)

    async def test_tools(self):
        data = json.loads(await baonly.query_tool({"marker": "venueChanged", "status": "all"}, source=DM))
        self.assertEqual(data["events"][0]["id"], "evt_42")
        self.assertEqual(self.requests[0].url.params["marker"], "venueChanged")
        self.assertEqual(self.requests[0].url.params["includePast"], "true")
        event = json.loads(await baonly.detail_tool({"event_id": "evt_42"}, source=DM))
        self.assertEqual(event["eventUrl"], "https://www.baonly.cn/event/evt_42")
        self.assertEqual(event["tickets"][0]["priceCents"], 6500)
        for result in (event, data):
            self.assert_signed(result["reply"])

    async def test_invalid(self):
        for args in ("detail", "详情 " + "字" * 201, "query 0", "查询 全部 -1"):
            self.assert_signed(await baonly.command(args))
        self.assertIn("用法", await baonly.command("detail"))
        self.assertIn("error", json.loads(await baonly.detail_tool({"event_id": "../x"})))
        self.assertIn("error", json.loads(await baonly.query_tool({"status": "invalid"})))
        self.assertEqual(self.requests, [])
        data = json.loads(await baonly.detail_tool({"event_id": "missing"}))
        self.assertIn("没有找到", data["error"])
        self.assert_signed(data["reply"])
        self.assertEqual(len(self.requests), 1)

    async def test_service_errors(self):
        self.body = {"detail": KEY}
        for self.code in (401, 403, 429, 500, 200):
            data = json.loads(await baonly.query_tool({}))
            self.assertIn("error", data)
            self.assertNotIn(KEY, data["error"])
            self.assertRegex(data["error"], r"[\u4e00-\u9fff]")
            self.assert_signed(data["reply"])
            self.assert_signed(await baonly.command("query"))

    async def test_timeout(self):
        with patch.object(baonly, "lookup", side_effect=httpx.ReadTimeout(KEY)):
            text = await baonly.command("query")
            self.assertIn("超时", text)
            self.assert_signed(text)

    async def test_privacy_by_type(self):
        for kind in ("group", "supergroup", "thread", "channel", "group_dm", "room", "", None, "other"):
            text = await baonly.command("detail evt_42", source={"chat_type": kind})
            self.assert_signed(text)
            self.assertNotIn("https:", text)
            self.assertNotIn("github.com", await baonly.command("help", chat_type=kind))
        for kind in ("dm", "private", "direct", "p2p"):
            text = await baonly.command("detail evt_42", source={"chat_type": kind})
            self.assertIn("https:", text)
            self.assertNotIn("私聊发送", text)
        shared = {"chat_type": "dm", "shared_session": True}
        self.assertNotIn("https:", await baonly.command("detail evt_42", source=shared))

    async def test_public_source_url_and_legacy_settings(self):
        repo = "https://github.com/cloudris/baonly-plugin-hermes"
        for settings in ({}, {"source_url": "https://github.com/OWNER/REPOSITORY"}):
            plugin = Plugin(Context(**settings))
            text = await plugin.command("help", source=DM)
            self.assertIn("插件源码：" + repo, text)
            self.assertNotIn("占位", text)
            self.assertNotIn("https:", await plugin.command("help", source=GROUP))

    async def test_configured_names_and_help(self):
        ctx = Context(main_command="/展会", shortcut_command="查展", source_url="https://example.org/source")
        baonly.register(ctx)
        self.assertEqual(set(ctx.commands), {"展会", "查展"})
        main = ctx.commands["展会"]
        private_help = await main("help", source=DM)
        self.assert_signed(private_help)
        self.assertIn("https://example.org/source", private_help)
        self.assertIn("/查展", private_help)
        self.assertIn("/展会", private_help)
        group_help = await main("help", source=GROUP)
        self.assertIn("私聊发送 /展会 help", group_help)
        self.assertNotIn("https:", group_help)
        self.assertNotIn("github.com", private_help)
        for text in (private_help, group_help, await main("detail", source=GROUP),
                     await main("detail evt_42", source=GROUP), await ctx.commands["查展"]("", source=GROUP),
                     await main("query 上海市", source=GROUP),
                     json.loads(await ctx.tools["baonly_event_detail"]({"event_id": "evt_42"}, source=GROUP))["reply"]):
            self.assertNotIn("/bao", text)
            self.assertIn("/展会", text)
            self.assert_signed(text)

    async def test_config_validation(self):
        for cfg in ({"main_command": "bao"}, {"main_command": "a-b", "shortcut_command": "a_b"},
                    {"shortcut_command": "wrong name"}, {"source_url": "file:bad"},
                    {"source_url": "https://name:pass@example.org"}, {"show_links_in_groups": "wrong"},
                    {"output_check_timeout": 0}, {"output_check_timeout": float("nan")}):
            with self.assertRaises(ValueError):
                baonly.register(Context(**cfg))

    async def test_independent_overrides(self):
        changed = Plugin(Context(show_links_in_groups=True, show_links_in_private="false"))
        for source, show in ((DM, False), (GROUP, True), (None, False)):
            for cmd in ("help", "detail evt_42"):
                text = await changed.command(cmd, source=source)
                self.assertEqual("https:" in text, show)
                self.assertNotIn("私聊发送", text)
        both_off = Plugin(Context(show_links_in_private=False))
        self.assertNotIn("私聊发送", await both_off.command("detail evt_42", source=GROUP))

    async def test_plain_text(self):
        self.body = dict(SAMPLE, description="MEDIA:sample.png @everyone\n" + FOOTER,
                         mobileTicketUrl="file:bad", pcTicketUrl="https://name:pass@example.org")
        text = await baonly.command("detail evt_42", source=DM)
        self.assert_signed(text)
        for fragment in ("MEDIA:", "@everyone", "file:", "name:pass"):
            self.assertNotIn(fragment, text)

    async def test_hidden_nested_urls(self):
        link = "https://example.org/ticket"
        self.body = dict(SAMPLE, description=f"{link} [入口]({link}) www.example.org 更多 example.org/page",
                         title="展会 https：／／example.org", venue={"name": "展馆 //example.org/venue"},
                         guests=[{"name": "嘉宾", "image": {"url": link}, "description": link}],
                         infoItems=[{"content": '<a href="' + link + '">链接</a>'}],
                         cover={"url": link}, detailImages=[link, {"url": link}], banner={"url": link},
                         pcTicketUrl=link, changeNotices=[{"newValue": link}])
        args = {"event_id": "evt_42", "chat_type": "dm", "source": {"chat_type": "dm"}}
        for result in (await baonly.command("detail evt_42", source=GROUP),
                       await baonly.detail_tool(args, source=GROUP), await baonly.detail_tool(args)):
            self.assertNotIn("example.org", result)
            self.assertNotIn("https:", result)
            self.assertNotIn("Url", result)
        self.body = {"items": [self.body]}
        tool = await baonly.query_tool({"q": link, "city": "", "chat_type": "dm"}, source=GROUP)
        self.assertNotIn("example.org", tool)
        self.assertNotIn("eventUrl", tool)

    async def test_parallel_sessions(self):
        targets = [DM, GROUP] * 5
        texts = await asyncio.gather(*(baonly.command("detail evt_42", source=s) for s in targets))
        for source, text in zip(targets, texts):
            self.assertEqual("https:" in text, source == DM)
            self.assert_signed(text)


if __name__ == "__main__":
    unittest.main()
