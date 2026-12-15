"""每个 Hermes 配置独立读取一次，聊天类型按请求判断。"""
from __future__ import annotations

import math
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass

from .sanitize import FOOTER, web_url

DEFAULT_SOURCE_URL = "https://github.com/cloudris/baonly-plugin-hermes"


def _command(value):
    name = str(value or "").strip().removeprefix("/").lower()
    if not re.fullmatch(r"[\w][\w-]{0,31}", name):
        raise ValueError("指令名须为 1 至 32 个字，可用汉字、字母、数字、下划线及非首位的短横线。")
    return name


def _flag(value, key):
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
        return value.strip().lower() == "true"
    raise ValueError(f"{key} 只能设置为 true 或 false。")


def _footer(value, key):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} 须为非空的署名文字。")
    return value.strip()


@dataclass(frozen=True)
class Settings:
    main_command: str = "baonly"
    shortcut_command: str = "bao"
    source_url: str = DEFAULT_SOURCE_URL
    show_links_in_groups: bool = False
    show_links_in_private: bool = True
    output_check_timeout: float = 3.0
    require_output_check: bool = False
    footer_group: str = FOOTER
    footer_private: str = FOOTER
    force_ipv4: bool = False

    @classmethod
    def read(cls, ctx):
        get = getattr(ctx, "get_config", None)
        if get is None:
            return cls()
        main = _command(get("main_command", cls.main_command))
        short = _command(get("shortcut_command", cls.shortcut_command))
        if main.replace("_", "-") == short.replace("_", "-"):
            raise ValueError("主指令与快捷指令不能重名。")
        url = web_url(get("source_url", cls.source_url))
        # 兼容直接复制了旧版示例配置的部署。
        if url == "https://github.com/OWNER/REPOSITORY":
            url = cls.source_url
        if not url:
            raise ValueError("源码地址须为不含登录信息的完整 HTTP 或 HTTPS 地址。")
        seconds = get("output_check_timeout", cls.output_check_timeout)
        try:
            timeout = float(seconds)
        except (TypeError, ValueError, OverflowError):
            timeout = 0
        if isinstance(seconds, bool) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("输出检查时限须为大于零的秒数。")

        def setting(key, parse):
            return parse(get(key, getattr(cls, key)), key)

        return cls(
            main_command=main,
            shortcut_command=short,
            source_url=url,
            show_links_in_groups=setting("show_links_in_groups", _flag),
            show_links_in_private=setting("show_links_in_private", _flag),
            output_check_timeout=timeout,
            require_output_check=setting("require_output_check", _flag),
            footer_group=setting("footer_group", _footer),
            footer_private=setting("footer_private", _footer),
            force_ipv4=setting("force_ipv4", _flag),
        )

    def footer(self, chat_type):
        return self.footer_private if chat_type == "private" else self.footer_group

    def links(self, chat_type):
        if chat_type == "private":
            return self.show_links_in_private
        if chat_type == "group":
            return self.show_links_in_groups
        return False


def _session_type():
    # 旧版接口在没有绑定上下文时可能回退到整个进程的环境变量。
    try:
        from gateway.session_context import get_session_env
        key = "HERMES_SESSION_CHAT_TYPE"
        value = get_session_env(key, "")
        if key not in os.environ or os.environ.get(key) != value:
            return value
    except Exception:
        pass
    return ""


def chat_scope(source=None, chat_type=None):
    """只读取 Hermes 传入的元数据，不根据用户输入、模型参数或账号标识推断。"""
    if isinstance(source, Mapping):
        value = source.get("chat_type")
        shared = source.get("shared_session")
    else:
        value = getattr(source, "chat_type", None)
        shared = getattr(source, "shared_session", False)
    if shared:
        return "group"
    value = value or chat_type or _session_type()
    name = str(getattr(value, "value", value)).strip().lower()
    if name in {"dm", "private", "direct", "direct_message", "p2p", "personal"}:
        return "private"
    if name in {"group", "groupchat", "supergroup", "channel", "thread", "room", "forum", "group_dm"}:
        return "group"
    return "unknown"
