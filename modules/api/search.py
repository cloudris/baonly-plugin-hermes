from __future__ import annotations

import re
from typing import Any

from .client import BaonlyClient, is_event_id
from .errors import EventNotFound
from .mapping import map_list_item
from .query import EventQuery

_FIELD_WEIGHTS = (
    ("title", 60),
    ("organizer", 45),
    ("city", 35),
    ("province", 30),
    ("venueName", 25),
    ("address", 20),
)
_EXACT_BONUS = 40
_TAG_SCORE = 15
_PER_TOKEN_BONUS = 20
_STATE_BONUS = {"ongoing": 8, "upcoming": 5}


def _tokens(query: str) -> list[str]:
    return [t for t in re.split(r"[\s,，、]+", query.lower()) if t]


def score(event: dict[str, Any], tokens: list[str]) -> int:
    values = {key: str(event.get(key) or "").lower() for key, _ in _FIELD_WEIGHTS}
    tags = " ".join(str(t) for t in event.get("tags") or []).lower()

    matched = total = 0
    for token in tokens:
        best = 0
        for key, weight in _FIELD_WEIGHTS:
            value = values[key]
            if value == token:
                best = max(best, weight + _EXACT_BONUS)
            elif value and token in value:
                best = max(best, weight)
        if not best and token in tags:
            best = _TAG_SCORE
        if best:
            matched += 1
            total += best

    if not matched:
        return 0
    return total + matched * _PER_TOKEN_BONUS + _STATE_BONUS.get(event.get("state") or "", 0)


class EventSearch:
    def __init__(self, client: BaonlyClient):
        self._client = client

    async def resolve(self, query: str) -> dict[str, Any] | None:
        query = (query or "").strip()
        if not query:
            return None

        # 先确定查询方式，同一次指令只允许一次详情请求。
        if is_event_id(query):
            event_id = query
        else:
            # 允许用 q: 明确指定形似 ID 的关键词，例如 q:ONLY。
            if query[:2].lower() == "q:":
                query = query[2:].strip()
            tokens = _tokens(query)
            if not tokens:
                return None
            page = await self._client.list_events(
                EventQuery(q=query, status="all", include_past=True, page_size=50)
            )
            if not page["items"]:
                return None
            best_score, event_id = 0, ""
            for item in page["items"]:
                key = str(item.get("id") or "")
                if not is_event_id(key):
                    continue
                points = score(map_list_item(item), tokens)
                if points > best_score:
                    best_score, event_id = points, key
            if not event_id:
                return None
        try:
            return await self._client.get_event(event_id)
        except EventNotFound:
            return None
