"""对接口数据和搜索回显做内置清理。仅从明确的链接字段生成网址。"""
from __future__ import annotations

import html
import re
import unicodedata
from urllib.parse import urlsplit

from .modules.api.client import ORIGIN, is_event_id

FOOTER = "数据来源：www.baonly.cn"
_WEB = re.compile(
    r"(?:(?:[a-z][a-z0-9+.-]{0,30}\s*:\s*)?//|(?:https?|ftps?|file|mailto|javascript|data|tg)\s*:|www\.)"
    r"[^\s<>，。！？、；（）【】]*"
    r"|(?:[\w-]{1,63}\.){1,12}(?:[a-z]{2,63}|xn--[\w-]+|中国|公司|网络|网址|在线|中文网|香港|台湾)"
    r"(?::\d+)?(?:[/?#][^\s<>，。！？、；（）【】]*)?"
    r"|(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?:[/?#][^\s<>，。！？、；（）【】]*)?",
    re.I,
)
_CONTROLS = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
_FORMAT = str.maketrans({"@": "＠", "/": "／", "\\": "＼", "<": "＜", ">": "＞",
                        "!": "！", "[": "［", "]": "］", chr(96): "｀"})


def plain(value, limit=4000):
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return ""
    text = unicodedata.normalize("NFKC", html.unescape(str(value)[:16000]))
    text = _CONTROLS.sub("", " ".join(text.split()))
    text = re.sub(r"(?i)数据来源\s*:\s*www\.baonly\.cn", "", text)
    text = re.sub(r"(?i)media\s*:", "", text)
    text = re.sub(r"(?i)<[^<>]{1,512}>", "", text)
    text = re.sub(r"!?\[([^\[\]\n]{0,256})\]\([^)\n]*\)", r"\1", text)
    text = _WEB.sub("", text)
    return " ".join(text.split()).translate(_FORMAT)[:limit]


def web_url(value, *, relative=False):
    if not isinstance(value, str):
        return ""
    url = value.strip()
    if relative and url.startswith("/") and not url.startswith("//"):
        url = ORIGIN + url
    if (len(url) > 2048 or _CONTROLS.search(url)
            or re.search(r"""[\s\\<>"'\[\]]|(?i:media:)""", url)):
        return ""
    try:
        parsed = urlsplit(url)
        if (parsed.scheme not in {"https", "http"} or not parsed.hostname
                or parsed.username is not None or parsed.port == 0):
            return ""
    except ValueError:
        return ""
    return url


def event_link(event):
    key = str(event.get("id", ""))
    return f"{ORIGIN}/event/{key}" if is_event_id(key) else ""


def _clean(value, links, depth=0):
    if depth > 8:
        return None
    if isinstance(value, dict):
        data = {}
        for key, item in value.items():
            if not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z_]\w{0,63}", key):
                continue
            if key.lower().endswith(("url", "href", "link", "src")):
                if links and (url := web_url(item, relative=True)):
                    data[key] = url
                continue
            if key == "detailImages":
                if links and isinstance(item, list):
                    data[key] = [url for entry in item[:50] if
                                 (url := web_url(entry.get("url") if isinstance(entry, dict) else entry,
                                                 relative=True))]
                continue
            data[key] = _clean(item, links, depth + 1)
        return data
    if isinstance(value, list):
        return [_clean(item, links, depth + 1) for item in value[:200]]
    if isinstance(value, str):
        return plain(value)
    return value


def clean_result(data, links):
    """指令与工具共享相同的清理规则，先清理原始数据，再添加可信的指令与署名。"""
    if "error" in data:
        # 错误只取自本插件的固定文案，绝不转述远端响应或异常原文。
        return {"error": data["error"]}
    return _clean(data, links)
