"""只读活动接口，版本信息见 NOTICE.md。"""
from __future__ import annotations

import re
from typing import Any

import httpx

from .errors import ApiError, EventNotFound
from .query import EventQuery

ORIGIN = "https://www.baonly.cn"
API_BASE = ORIGIN + "/api/public"


def is_event_id(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value))


class BaonlyClient:
    """每条指令使用独立实例，一次列表或搜索之后至多查询一次详情。"""

    def __init__(self, http: httpx.AsyncClient):
        self.http = http
        self._sent: set[str] = set()

    async def list_events(self, query: EventQuery) -> dict[str, Any]:
        data = await self._get("/events", params=query.to_params())
        if not isinstance(data.get("items"), list):
            raise ApiError("查询站返回的活动列表格式异常，请稍后重试。")
        data["items"] = [e for e in data["items"] if isinstance(e, dict)]
        return data

    async def get_event(self, event_id: str) -> dict[str, Any]:
        if not is_event_id(event_id):
            raise EventNotFound(event_id)
        data = await self._get("/events/" + event_id, event_id=event_id)
        if str(data.get("id", "")) != event_id:
            raise ApiError("查询站返回的活动 ID 与请求不符，请重新查询。")
        return data

    async def _get(self, path: str, *, params=None, event_id=None) -> dict[str, Any]:
        # 发送前记录，超时、网络错误及 404 也占用本次请求次数。
        kind = "list" if event_id is None else "detail"
        if "detail" in self._sent or kind in self._sent:
            raise ApiError("已达到本次查询的请求上限。")
        self._sent.add(kind)
        response = await self.http.get(API_BASE + path, params=params)
        code = response.status_code
        if code == 404 and event_id is not None:
            raise EventNotFound(event_id)
        if code in (401, 403):
            raise ApiError(f"查询站拒绝访问（HTTP {code}）。请管理员检查接口密钥和网关出口 IP 白名单。")
        if code == 429:
            raise ApiError("查询过于频繁，请稍后再试。")
        if not response.is_success:
            raise ApiError(f"活动查询失败（HTTP {code}），请稍后重试。")
        try:
            data = response.json()
        except ValueError:
            raise ApiError("无法解析查询站返回的数据，请稍后重试。") from None
        if not isinstance(data, dict):
            raise ApiError("查询站返回的数据格式异常，请稍后重试。")
        return data
