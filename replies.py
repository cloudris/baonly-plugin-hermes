"""组装中文回复。输入已经按当前聊天的策略清理。"""
from __future__ import annotations

from .modules.api.client import is_event_id
from .modules.api.mapping import MARKER_LABELS
from .settings import PLACEHOLDER
from .utils.text import yuan

STATUS = {"upcoming": "即将举办", "ongoing": "进行中", "past": "已结束", "all": "全部"}
ALIASES = {label: key for key, label in STATUS.items()}
ALIASES.update({"即将举行": "upcoming", "即将开始": "upcoming", "近期": "upcoming"})
SALE = {
    "onsale": "售票中", "selling": "售票中", "available": "可购票", "open": "开放购票",
    "presale": "预售中", "soldout": "已售罄", "offline": "线下购票", "free": "免费",
    "closed": "已停售", "ended": "已结束", "notsale": "暂未开售", "upcoming": "即将开售",
    "notstarted": "尚未开售", "unavailable": "暂无可售票", "pending": "待定",
}


def help_reply(cfg, scope):
    main, short = cfg.main_command, cfg.shortcut_command
    lines = [
        "蔚蓝档案同人展查询",
        f"/{short} [城市]　查看近期活动，每页最多 8 场",
        f"/{main} query [状态] [城市] [页码]　查询活动",
        "状态可选：即将举办、进行中、已结束、全部。默认查询即将举办的活动。",
        f"/{main} detail <ID 或关键词>　查看场馆、票价和购票信息",
        f"搜索形似 ID 的关键词时加 q:，例如 /{main} detail q:ONLY",
        f"/{main} help　显示帮助",
        "",
        f"示例：/{main} query 即将举办 深圳市",
        f"　　　/{main} detail 广州 蔚蓝档案",
        "也可用“查询”“详情”“帮助”代替对应的英文子指令。日期按北京时间显示。",
    ]
    if cfg.links(scope):
        label = "插件源码（占位地址，待配置）" if cfg.source_url == PLACEHOLDER else "插件源码"
        lines.append(f"{label}：{cfg.source_url}")
    elif scope != "private" and cfg.show_links_in_private:
        lines.append(f"插件源码：请私聊发送 /{main} help 获取源码地址")
    else:
        lines.append("插件源码：请向服务提供者索取当前版本的源码。")
    return "\n".join(lines)


def _sale(value):
    if not isinstance(value, str):
        return ""
    if any("\u3400" <= ch <= "\u9fff" for ch in value):
        return value[:36]
    return SALE.get(value.lower().replace("_", "").replace("-", "").replace(" ", ""), "")


def _price(event):
    if event.get("priceLabel"):
        return str(event["priceLabel"])[:48]
    low = yuan(event.get("priceLowCents"))
    high = yuan(event.get("priceHighCents"))
    if low and high and low != high:
        return f"{low} 至 {high}"
    return low or high


def _summary(event):
    title = str(event.get("title") or "活动名称待定")[:90]
    state = str(event.get("state") or "")
    status = STATUS.get(state, MARKER_LABELS.get(state, "状态待定"))
    markers = event.get("markers") or []
    if not isinstance(markers, list):
        markers = str(markers).split("、")
    flags = [MARKER_LABELS.get(str(item), "") for item in markers]
    first = " · ".join(dict.fromkeys(filter(None, [title, status, *flags])))
    when = str(event.get("timeText") or "时间待定")[:60]
    where = " ".join(str(event.get(k) or "")[:60] for k in ("city", "venueName")).strip()
    terms = [when, where or "场地待定", _price(event), _sale(event.get("saleFlag"))]
    return first + "\n" + " · ".join(filter(None, terms))


def _hint(cfg, scope, key="<ID>"):
    if scope != "private" and cfg.show_links_in_private:
        return f"私聊发送 /{cfg.main_command} detail {key} 获取链接"
    return "当前会话已关闭链接显示。"


def list_reply(data, cfg, scope):
    events = data["events"]
    if not events:
        return f"本页没有符合条件的活动。请更换城市或发送 /{cfg.main_command} query 全部。"
    page = int(data.get("page") or 1)
    pages = int(data.get("pageCount") or 0)
    page_info = f"第 {page} 页" + (f"，共 {pages} 页" if pages > 0 else "")
    blocks = [f"蔚蓝档案同人展 · {page_info} · 北京时间"]
    for event in events:
        key = str(event.get("id", ""))
        label = f"活动 ID：{key}" if is_event_id(key) else "活动 ID 待定"
        blocks.append(f"{_summary(event)}\n{label}")
    if cfg.links(scope):
        blocks.append(f"发送 /{cfg.main_command} detail <ID> 查看详情和购票链接")
    else:
        blocks.append(_hint(cfg, scope))
    return "\n\n".join(blocks)


def detail_reply(event, cfg, scope):
    lines = [_summary(event)]
    key = str(event.get("id", ""))
    if is_event_id(key):
        lines.append(f"活动 ID：{key}")
    for label, field in (("地址", "address"), ("主办方", "organizer")):
        if value := event.get(field):
            lines.append(f"{label}：{str(value)[:120]}")
    for ticket in event.get("tickets", [])[:6]:
        price = ticket.get("priceLabel") or yuan(ticket.get("priceCents"))
        info = [str(ticket.get("name") or "门票")[:64], str(price or "")[:48], _sale(ticket.get("saleFlag"))]
        lines.append(" · ".join(filter(None, info)))
    if desc := event.get("description"):
        lines.append(f"简介：{str(desc)[:350]}")
    if cfg.links(scope):
        if link := event.get("eventUrl"):
            lines.append("活动页面：" + link)
        if link := event.get("mobileTicketUrl") or event.get("pcTicketUrl"):
            lines.append("购票链接：" + link)
    else:
        lines.append(_hint(cfg, scope, key if is_event_id(key) else "<ID>"))
    return "\n".join(lines)
