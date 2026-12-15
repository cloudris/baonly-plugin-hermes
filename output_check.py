"""输出检查约定见 README。只在最终内容组装完毕后进行发现，不缓存放行结果。"""
from __future__ import annotations

import asyncio
import contextvars
import inspect
import json
import logging
import threading
import time
from concurrent.futures import Future
from importlib import metadata

ENTRY_GROUP = "hermes_agent.output_checks"
TOOL = "output_check"
_LOG = logging.getLogger(__name__)
# 同步检查不能强制中断。限制并发，避免不返回的提供者耗尽网关线程。
_SLOTS = threading.BoundedSemaphore(16)


def providers():
    return metadata.entry_points(group=ENTRY_GROUP)


def _tool_allows(ctx, payload) -> bool | None:
    """未注册时返回 None，已注册但没有明确放行时返回 False。"""
    dispatch = getattr(ctx, "dispatch_tool", None)
    if dispatch is None:
        return None
    from tools.registry import registry

    # 只发现当前配置或全局注册的工具，排除聊天临时创建的同名工具。
    entry = registry.get_entry(TOOL, scope=registry.current_scope_key())
    if entry is None:
        return None
    result = dispatch(TOOL, dict(payload))
    if isinstance(result, str):
        result = json.loads(result)
    return isinstance(result, dict) and result.get("allow") is True and "error" not in result


async def _await_result(value, seconds):
    return await asyncio.wait_for(value, max(0.0, seconds))


def _verify(ctx, payload, until, require_output_check):
    tool = _tool_allows(ctx, payload)
    if tool is False or time.monotonic() >= until:
        return False
    found = tool is True
    for entry in providers():
        found = True
        if time.monotonic() >= until:
            return False
        check = entry.load()
        if time.monotonic() >= until:
            return False
        verdict = check(**payload)
        if inspect.isawaitable(verdict):
            verdict = asyncio.run(_await_result(verdict, until - time.monotonic()))
        if verdict is not True:
            return False
    if time.monotonic() >= until:
        return False
    if require_output_check and not found:
        _LOG.warning("未发现输出检查提供者")
        return False
    return True


async def allowed(ctx, text, chat_type, kind, timeout, *, require_output_check=False):
    """发现、加载、同步和异步检查共用一个期限。超时后不再使用任何迟到结果。"""
    payload = {"text": text, "chat_type": chat_type, "kind": kind}
    until = time.monotonic() + timeout
    future = Future()
    context = contextvars.copy_context()

    def work():
        try:
            if not future.set_running_or_notify_cancel():
                return
            try:
                verdict = context.run(_verify, ctx, payload, until, require_output_check)
            except BaseException:
                # 隔离提供者的异常与取消。不得将原文或异常详情写入回复和日志。
                verdict = False
            future.set_result(verdict)
        finally:
            _SLOTS.release()

    while not _SLOTS.acquire(blocking=False):
        if time.monotonic() >= until:
            return False
        await asyncio.sleep(min(0.01, max(0, until - time.monotonic())))
    try:
        threading.Thread(target=work, daemon=True).start()
    except Exception:
        _SLOTS.release()
        return False
    try:
        decision = await asyncio.wait_for(asyncio.wrap_future(future), until - time.monotonic())
        return decision is True and time.monotonic() < until
    except Exception:
        return False
