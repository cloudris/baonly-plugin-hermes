# Source and license

This is an unofficial Hermes Agent port of [astrbot_plugin_baonly v2.1.3](https://github.com/VanillaNahida/astrbot_plugin_baonly/tree/84143ac781c1a40a42ea2cbdabbaa35bbd17ddec) by 香草味的纳西妲喵 (VanillaNahida) and 丐陌nya~ (Gaimoydev). The source snapshot is commit `84143ac781c1a40a42ea2cbdabbaa35bbd17ddec`.

The port is distributed as Python source under the GNU Affero General Public License version 3. See [LICENSE](LICENSE) for the complete license and warranty disclaimer.

## Changes made 2026-12-14

The Hermes entry point, tool schemas, text replies, tests and manifest are new. The adapted HTTP client in `modules/api/client.py` uses a fresh connection pool per invocation, a fixed BAOnly origin and bounded search. The query, mapping, search, error, catalog and utility modules come from the upstream project. The AstrBot runtime, renderer, push service and administration pages are omitted.

For a network deployment, make the corresponding source for your running version available to its users under the included license. Keep this notice and the license with any shared copies.

## 0.2.0 · 2026-12-14

此版本将插件回复和错误提示改为中文，加入数据来源署名、源码地址配置、按聊天类型显示链接、可配置指令名及发送前输出检查。保留上游来源说明和许可证。

This release adds Chinese replies and errors, attribution, a configurable source URL, link controls by chat type, configurable commands and output checks before delivery. The upstream attribution and license are preserved.

## 0.2.1 · 2026-12-14

关键词搜索仅使用服务器返回的第一页。每次调用最多发出一次列表或搜索请求和一次详情请求。移除了未命中后的全量查询，新增 `q:` 前缀以明确指定关键词。

Keyword searches use only the first page of results. Each invocation allows at most one list or search request and one detail request. This release removes the full-catalog fallback and adds the explicit `q:` keyword prefix.

## 0.2.2 · 2026-12-14

新增 `require_output_check` 和 `force_ipv4`，默认均关闭。群聊和私聊可分别设置署名。两个工具的描述均增加了五个常见别称。

This release adds optional provider enforcement and IPv4-only connections. Both are off by default. Group and private chats have separate attribution settings. Both tool descriptions now include five common aliases.

Upstream copyright notice from the original license file

    Copyright (C) 2022-2099 AstrBot Plugin Authors

## Repository publication · 2026-12-14

帮助中的默认源码地址指向公开仓库。旧版示例中的占位地址会自动使用新默认值，已自定义的源码地址继续生效。测试可直接从仓库根目录运行。

The help text links to the public repository by default. The earlier example placeholder now resolves to that same address. Custom source links are preserved. Tests can run directly from the repository root.
