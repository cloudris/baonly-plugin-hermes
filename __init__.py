"""蔚蓝档案同人展查询。许可及变更信息见 LICENSE 和 NOTICE.md。"""
from __future__ import annotations

import asyncio
import json
import os
import socket

import httpx

from . import output_check
from .modules.api import ApiError, BaonlyClient, EventNotFound, is_event_id
from .modules.api.mapping import map_detail
from .modules.api.query import STATUSES
from .modules.events import EventCatalog
from .replies import ALIASES, detail_reply, help_reply, list_reply
from .sanitize import clean_result, event_link
from .schema import DETAIL, QUERY
from .settings import Settings, chat_scope

__version__ = "0.2.2"
_NO_MATCH = "没有找到匹配的活动"
_BAD_DATA = "查询参数或返回的数据格式异常，请检查输入后重试。"


async def lookup(kind, args, *, force_ipv4=False):
    token = os.getenv("BAONLY_API_KEY", "").strip()
    if not token or not token.isascii() or not token.isprintable() or " " in token:
        raise ApiError("尚未配置有效的查询密钥。请管理员在网关中设置 BAONLY_API_KEY。")
    headers = {"x-api-key": token, "User-Agent": f"Hermes-BAOnly/{__version__}"}
    options = {}
    if force_ipv4:
        options["transport"] = httpx.AsyncHTTPTransport(local_address="0.0.0.0")
    async with httpx.AsyncClient(headers=headers, timeout=12, follow_redirects=False, **options) as http:
        catalog = EventCatalog(BaonlyClient(http), default_page_size=8)
        if kind == "query":
            if args.get("status", "upcoming") not in STATUSES:
                raise ApiError("请选择活动状态：即将举办、进行中、已结束或全部。")
            params = {k: v for k, v in args.items() if k in QUERY["parameters"]["properties"]}
            if params.get("status") in ("past", "all"):
                params["include_past"] = True
            if not 1 <= int(params.get("page_size", 8)) <= 20:
                raise ApiError("每页可查询 1 至 20 场活动。")
            if not 1 <= int(params.get("page", 1)) <= 999999:
                raise ApiError("页码须为 1 至 999999 之间的整数。")
            result = await catalog.query(catalog.build_query(params))
            for event in result["events"]:
                event["eventUrl"] = event_link(event)
            return result
        if kind == "detail":
            key = str(args.get("event_id") or "").strip()
            if not is_event_id(key):
                raise ApiError("请使用活动列表中显示的准确活动 ID。")
            event = await catalog.detail(key)
        else:
            data = await catalog.resolve(args["keyword"])
            if data is None:
                raise ApiError(_NO_MATCH)
            event = map_detail(data)
        event["eventUrl"] = event_link(event)
        return event


async def run(kind, args, *, force_ipv4=False):
    try:
        return await asyncio.wait_for(lookup(kind, args, force_ipv4=force_ipv4), timeout=25)
    except EventNotFound:
        return {"error": "没有找到该活动，请核对活动 ID。"}
    except ApiError as exc:
        return {"error": str(exc)}
    except (httpx.TimeoutException, asyncio.TimeoutError):
        return {"error": "活动查询超时，请稍后重试。"}
    except (httpx.ConnectError, socket.gaierror):
        return {"error": "无法通过 IPv4 连接查询站" if force_ipv4 else "暂时无法连接查询站，请稍后重试。"}
    except httpx.HTTPError:
        return {"error": "暂时无法连接查询站，请稍后重试。"}
    except Exception:
        return {"error": _BAD_DATA}


def _parse(raw_args, cfg):
    parts = (raw_args or "").strip().split(maxsplit=1)
    verb = parts[0].lower() if parts else "help"
    tail = parts[1].strip() if len(parts) > 1 else ""
    if verb in ("query", "查询"):
        words = tail.split()
        first = words[0].lower() if words else ""
        status = ALIASES.get(first, first)
        if status in STATUSES:
            words.pop(0)
        else:
            status = "upcoming"
        page = words.pop() if words and words[-1].lstrip("-").isdecimal() else "1"
        if len(page) > 6 or not 1 <= int(page) <= 999999:
            raise ApiError("页码须为 1 至 999999 之间的整数。")
        return "query", {"status": status, "city": " ".join(words), "page": int(page)}
    if verb in ("detail", "详情"):
        if not tail or len(tail) > 200:
            raise ApiError(f"用法：/{cfg.main_command} detail <活动 ID 或关键词>，最多 200 个字。")
        return "resolve", {"keyword": tail}
    return "help", {}


class Plugin:
    def __init__(self, ctx=None):
        self.ctx = ctx
        self.cfg = Settings.read(ctx)

    async def _prepare(self, kind, args, scope):
        if kind == "help":
            return {}, help_reply(self.cfg, scope)
        result = await run(kind, args, force_ipv4=self.cfg.force_ipv4)
        data = clean_result(result, self.cfg.links(scope))
        if "error" in data:
            return data, data["error"]
        if kind == "query" and str(args.get("q") or "").strip() and not data["events"]:
            return data, _NO_MATCH
        render = list_reply if kind == "query" else detail_reply
        return data, render(data, self.cfg, scope)

    async def _deliver(self, kind, args, source, chat_type, *, tool=False):
        # 只有这个出口可以把内容交给 Hermes。所有本地错误也须通过相同的检查。
        scope = "unknown"
        try:
            scope = chat_scope(source, chat_type)
            if kind == "command":
                kind, args = _parse(args, self.cfg)
            data, text = await self._prepare(kind, args, scope)
        except ApiError as exc:
            text = str(exc)
            data = {"error": text}
        except Exception:
            text = _BAD_DATA
            data = {"error": text}

        footer = self.cfg.footer(scope)
        reply = f"{text.rstrip()}\n\n{footer}"
        payload = reply
        if tool:
            try:
                payload = json.dumps({**data, "reply": reply}, ensure_ascii=False, allow_nan=False)
            except (ValueError, TypeError, OverflowError):
                payload = json.dumps({"error": _BAD_DATA, "reply": f"{_BAD_DATA}\n\n{footer}"}, ensure_ascii=False)
        try:
            approved = await output_check.allowed(
                self.ctx, payload, scope, "tool" if tool else "command", self.cfg.output_check_timeout,
                require_output_check=self.cfg.require_output_check,
            )
        except Exception:
            approved = False
        if approved is True:
            return payload
        # 空对象满足工具协议，不含被拦截的内容。指令返回空值表示不发送。
        return "{}" if tool else None

    async def command(self, raw_args="", *, source=None, chat_type=None):
        return await self._deliver("command", raw_args, source, chat_type)

    async def shortcut(self, raw_args="", *, source=None, chat_type=None):
        return await self.command("query " + (raw_args or ""), source=source, chat_type=chat_type)

    async def query_tool(self, args, *, source=None, chat_type=None, **kwargs):
        return await self._deliver("query", args, source, chat_type, tool=True)

    async def detail_tool(self, args, *, source=None, chat_type=None, **kwargs):
        return await self._deliver("detail", args, source, chat_type, tool=True)


def register(ctx):
    plugin = Plugin(ctx)
    ctx.register_command(plugin.cfg.main_command, plugin.command, "查询蔚蓝档案同人展和购票信息",
                         args_hint="帮助 | 查询 [状态] [城市] [页码] | 详情 <活动 ID 或关键词>")
    ctx.register_command(plugin.cfg.shortcut_command, plugin.shortcut, "查看近期蔚蓝档案同人展", args_hint="[城市]")
    for spec, handler in ((QUERY, plugin.query_tool), (DETAIL, plugin.detail_tool)):
        ctx.register_tool(name=spec["name"], toolset="baonly", schema=spec,
                          handler=handler, is_async=True, requires_env=["BAONLY_API_KEY"])


# 兼容直接调用原有的四个 Python 入口。网关注册时始终创建独立实例。
_default = Plugin()
command = _default.command
shortcut = _default.shortcut
query_tool = _default.query_tool
detail_tool = _default.detail_tool
