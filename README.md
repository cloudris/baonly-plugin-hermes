# BAOnly 同人展查询 · Hermes Agent 插件 v0.2.2

[English](#english) · [配置](#配置) · [输出检查](#输出检查) · [许可证](LICENSE) · [来源与变更](NOTICE.md)

本项目将 [VanillaNahida/astrbot_plugin_baonly](https://github.com/VanillaNahida/astrbot_plugin_baonly) 移植到 Hermes Agent。原作者和所用版本见 [NOTICE.md](NOTICE.md)。

输入 `/bao 深圳市` 查看近期展会，再用 `/baonly detail <ID>` 查询场馆、票档和购票信息。将 `<ID>` 换成列表中的活动 ID。直接指令不调用模型。自然语言查询使用两个只读工具。此版本提供文字和链接，不含截图或变更推送。

列表和详情工具的描述都包含 **BAO、BA Only、蔚蓝档案 ONLY、碧蓝档案 ONLY、蔚蓝档案同人展**，帮助模型识别“深圳最近有什么 BAO？”等自然语言问题。这些别称不会额外注册斜杠指令。

## 安装与升级

1. 向 BAOnly 申请接口密钥，将运行 Hermes 网关的公网出口 IP 加入白名单。在对应配置的 `.env` 文件中设置 `BAONLY_API_KEY=你的密钥`。勿在聊天、源码或版本库中填写真实密钥。
2. [下载仓库源码](https://github.com/cloudris/baonly-plugin-hermes/archive/refs/heads/main.zip)并解压，将直接包含 `plugin.yaml` 的目录命名为 `baonly`，放到当前 Hermes 配置的 `plugins` 目录下。确认结构为 `plugins/baonly/plugin.yaml`。升级时先备份旧目录，在原位置换用新版目录。原有密钥、配置和工具名沿用。
3. 按需合并下方设置，确认 `source_url` 指向当前运行版本的完整源码。运行 `hermes plugins enable baonly`，按部署方式重启对应网关，通过 `hermes plugins list` 查看加载状态。插件依赖 `httpx`，版本范围见清单。
4. 在群聊和私聊分别发送 `/baonly help` 核对链接显示，再用 `/baonly query 即将举办 深圳市` 验证接口访问。若聊天平台限制了工具集，按需为该平台启用 `baonly` 工具集。

## 配置

在当前配置的 `config.yaml` 中合并以下字段。已有的 `plugins` 和 `entries` 节点只需补充缺少的内容。修改后重启对应网关。设置按 Hermes 配置分别读取。

```yaml
plugins:
  entries:
    baonly:
      settings:
        main_command: baonly
        shortcut_command: bao
        source_url: "https://github.com/cloudris/baonly-plugin-hermes"
        show_links_in_groups: false
        show_links_in_private: true
        footer_group: "数据来源：www.baonly.cn"
        footer_private: "数据来源：www.baonly.cn"
        require_output_check: false
        output_check_timeout: 3.0
        force_ipv4: false
```

| 配置项 | 含义 |
| --- | --- |
| `main_command` | 主指令名。改成 `expo` 后用 `/expo detail <ID>`，帮助和提示同步更新。 |
| `shortcut_command` | 快捷指令名。改成 `ex` 后用 `/ex 深圳市`。 |
| `source_url` | 允许链接时在帮助中显示的源码地址，默认指向本仓库。修改插件后请指向修改版的完整源码。 |
| `show_links_in_groups` | 群聊、频道、讨论串的链接开关，默认关闭。 |
| `show_links_in_private` | 私聊的链接开关，默认开启。 |
| `footer_group` | 群聊、频道、讨论串及未知聊天类型的署名，默认“数据来源：www.baonly.cn”。 |
| `footer_private` | 私聊署名，默认“数据来源：www.baonly.cn”。 |
| `require_output_check` | 默认 `false`。设为 `true` 时必须发现至少一个输出检查提供者。 |
| `output_check_timeout` | 从发现到全部检查结束的总时限，单位为秒。须为正数，默认 3 秒。 |
| `force_ipv4` | 默认 `false`。设为 `true` 时，所有 BAOnly 请求仅使用 IPv4。 |

两个指令名须不同，可以省略开头的 `/`。名称长度为 1 至 32 个字，可用汉字、字母、数字、下划线和非首位短横线。英文字母转为小写。请避开平台保留名称及已有指令。部分平台仅接受英文小写字母、数字和下划线。改名后只注册新名称，插件标识、设置路径和工具名保持不变。

### IPv4 白名单

查询站按 IP 白名单授权时，**如果只登记了网关的公网 IPv4 地址，请开启 `force_ipv4: true`**。开启后，列表、搜索和详情请求共用本次调用的 IPv4 传输，绑定本地地址 `0.0.0.0`。该值是本地绑定参数，白名单应填写实际公网出口 IP。

如果域名没有 IPv4 地址或 IPv4 连接失败，插件提示“无法通过 IPv4 连接查询站”，不会改用 IPv6 重试。关闭时沿用 httpx 默认连接方式。启用自定义传输时，httpx 不会自动使用环境变量中的代理。依赖代理的部署请先核对实际出口。

## 指令

| 示例 | 作用 |
| --- | --- |
| `/bao` | 近期活动，每页最多 8 场 |
| `/baonly 查询 即将举办 深圳市` | 指定城市的活动 |
| `/baonly query all 广州市 2` | 广州全部活动的第 2 页 |
| `/baonly 详情 广州 蔚蓝档案` | 按关键词查找最匹配的一场 |
| `/baonly detail <ID>` | 按 ID 精确查询，未找到时直接结束 |
| `/baonly detail q:ONLY` | 把形似 ID 的内容作为关键词搜索 |
| `/baonly 帮助` 或 `/baonly help` | 帮助和源码获取方式 |

状态支持“即将举办”“进行中”“已结束”“全部”，兼容 `upcoming`、`ongoing`、`past`、`all`。日期按北京时间显示。查询站返回的活动原名、嘉宾姓名等沿用原文。HTTP 401 或 403 时请检查密钥和网关出口 IP，查询过于频繁时请稍后重试。

### 每条指令的请求次数

每条指令或单次工具调用最多请求 BAOnly 两次。帮助无需请求，列表只请求指定页，按 ID 查询只请求一次详情。关键词查询只搜索一页，命中后只取最匹配的一场详情。服务器返回空列表时，插件立即回复“没有找到匹配的活动”并保留数据来源署名。不会自动翻页、拉取全量活动或重试已失效的详情。

仅含英文字母、数字、下划线和短横线且不超过 64 位的单个字符串会按 ID 处理。若要用这类内容搜索，请在关键词前加 `q:`。

## 链接与署名

- 两种署名均为非空文字，独立于链接开关。帮助、列表、详情、错误提示及工具的 `reply` 均使用对应署名。只有明确识别为私聊时才使用 `footer_private`。
- 部分平台会将裸域名识别为链接并拦截整条消息。可只将 `footer_group` 改成 `"数据来源：BAOnly"`，让私聊继续显示默认域名。关闭群聊链接不会自动改写署名。
- 链接关闭时隐藏活动页、购票页、图片和源码地址，同时清理来自简介、票档和嵌套字段的链接。默认在群聊详情中给出带实际 ID 的私聊指令，在群聊帮助中提示私聊获取源码。若私聊也关闭链接，则改为提示联系服务提供者获取源码。无法确定聊天类型时隐藏链接。
- `baonly_query_events` 和 `baonly_event_detail` 保留结构化字段，同时提供带署名的中文 `reply`。聊天类型仅取自 Hermes 上下文。插件检查指令文本及传给模型的完整工具结果。模型后续自行撰写的回答不由插件直接发送。需要逐字一致时请使用斜杠指令或原样展示 `reply`。

## 输出检查

**已部署输出检查的环境建议开启 `require_output_check: true`**，防止升级、切换 Python 环境或变更进程隔离设置后，检查提供者悄然失效。插件每次先清理数据、应用链接开关并添加署名，再检查下方两个入口，无需填写外部插件名。

- 如果两个入口都没有发现提供者，默认使用内置清理结果。开启必需检查后，指令不发送消息，工具返回 `{}`，警告日志只记录“未发现输出检查提供者”，不附带回复内容、请求参数或会话信息。
- 如果发现一个或多个提供者，无论开关如何设置，都必须全部明确放行。必需检查只要求至少一个提供者可用，不检查特定提供者是否仍在运行。

检查输入仅含以下三个字段。

| 字段 | 内容 |
| --- | --- |
| `text` | 指令的最终完整文本，或工具将返回的完整 JSON 字符串 |
| `chat_type` | `private`、`group` 或 `unknown` |
| `kind` | `command` 或 `tool` |

1. **同进程 Hermes 工具**。外部代码可用 `ctx.register_tool` 在当前配置中注册名为 `output_check` 的通用工具。三个入参均为字符串。处理函数返回 JSON 字符串 `{"allow":true}` 表示放行。拒绝时返回 `{"allow":false}`。不需要此工具时无需注册。
2. **Python 入口点**。在执行本插件的 Python 环境中安装提供者，在其 `pyproject.toml` 中声明下列入口点。入口点名称可自定，右侧为模块和函数。函数可同步或异步，接受三个同名关键字参数，只有布尔值 `True` 放行。若 Hermes 将插件放入独立进程，请在该进程的环境内提供入口点，其他进程的工具注册表不可见。

```toml
[project.entry-points."hermes_agent.output_checks"]
default = "checks:check"
```

`checks.py` 的最小示例会拒绝空内容。请替换为部署所需的检查逻辑。

```python
def check(*, text, chat_type, kind):
    return bool(text.strip())
```

所有已发现的提供者都必须明确放行。发现、加载或调用失败，响应格式无效，拒绝或超过总时限时，指令静默结束，工具只返回 `{}`。不会另发未经检查的拒绝消息。超时的同步检查可能仍在后台结束，迟到的结果会被丢弃。请只接入可信提供者。

## 源码和测试

按 [AGPL 第 13 条](LICENSE#L540) 向远程用户提供运行版本的对应源码。默认的 `source_url` 指向[本仓库](https://github.com/cloudris/baonly-plugin-hermes)。若固定在某次提交，可使用该提交的永久链接。若自行修改，请将其改为包含这些修改的公开源码地址。上线前请确认所有用户都能免费获取完整源码，并为无法私聊的用户另设可访问的获取途径。许可与变更记录见 [LICENSE](LICENSE) 和 [NOTICE.md](NOTICE.md)。

在插件目录使用 Python 3.11 或更高版本和 `httpx` 运行 `python -m unittest discover -s tests -v`。测试使用模拟接口，无需真实密钥或聊天账号。参考 [Hermes 插件指南](https://hermesagent.com/docs/developer-guide/plugins)。

## English

BAOnly for Hermes Agent 0.2.2 is a port of [VanillaNahida/astrbot_plugin_baonly](https://github.com/VanillaNahida/astrbot_plugin_baonly). It looks up Blue Archive fan conventions, venues, ticket tiers and event changes through text commands and two read-only tools. It does not include screenshots or change notifications.

Both tool descriptions include **BAO, BA Only, 蔚蓝档案 ONLY, 碧蓝档案 ONLY, and 蔚蓝档案同人展** to help the model recognize natural-language requests. These names do not register additional slash commands.

### Install or upgrade

1. Request an API key from BAOnly and have the gateway's public outbound IP allowlisted. Set `BAONLY_API_KEY` privately in the active Hermes profile's `.env` file. Keep your key out of chat and version control.
2. [Download the source](https://github.com/cloudris/baonly-plugin-hermes/archive/refs/heads/main.zip) and extract it. Rename the folder containing `plugin.yaml` to `baonly` and place it in that profile's `plugins` directory. Check that `plugins/baonly/plugin.yaml` exists. When upgrading, back up the old folder and replace it with the new one. Keep the existing API key and settings. The manifest declares the supported `httpx` versions.
3. Merge the settings you need into the active profile's `config.yaml`. Check that `source_url` points to the complete source for the version you deploy. Run `hermes plugins enable baonly` and restart the gateway. Check `hermes plugins list`. If your platform restricts toolsets, enable the `baonly` toolset for natural-language queries.
4. Try `/baonly help` in a group and a private chat, then `/baonly query upcoming 深圳市` to verify API access. For HTTP 401 or 403, check the key and outbound IP. Wait before retrying a rate-limited request.

### Settings

```yaml
plugins:
  entries:
    baonly:
      settings:
        main_command: baonly
        shortcut_command: bao
        source_url: "https://github.com/cloudris/baonly-plugin-hermes"
        show_links_in_groups: false
        show_links_in_private: true
        footer_group: "数据来源：www.baonly.cn"
        footer_private: "数据来源：www.baonly.cn"
        require_output_check: false
        output_check_timeout: 3.0
        force_ipv4: false
```

| Setting | Behavior |
| --- | --- |
| `main_command` | Main command. Setting it to `expo` changes the command to `/expo` throughout help, usage and private-chat hints. |
| `shortcut_command` | List shortcut. For example, set it to `ex` to use `/ex 深圳市`. |
| `source_url` | Public HTTP or HTTPS URL for this deployment's complete source, shown wherever links are enabled. |
| `show_links_in_groups` | Controls links in groups, channels and threads. Off by default. |
| `show_links_in_private` | Controls private-chat links. On by default. |
| `footer_group` | Attribution for groups, channels, threads and unknown chat types. Defaults to “数据来源：www.baonly.cn”. |
| `footer_private` | Attribution for private chats. Defaults to “数据来源：www.baonly.cn”. |
| `require_output_check` | Defaults to `false`. When enabled, at least one output check provider must be present. |
| `output_check_timeout` | Total positive time budget in seconds for discovery and all checks, default 3 seconds. |
| `force_ipv4` | Defaults to `false`. Enable to use only IPv4 for every BAOnly API request. |

Restart the gateway after changing settings. The two names must be distinct. Names accept 1–32 letters, digits, underscores and noninitial hyphens. Chinese characters are supported when the platform allows them. For broad compatibility, use lowercase ASCII letters, digits and underscores. A leading slash is optional. Only the configured names get registered. Plugin identity, settings path and tool names stay the same.

### IPv4 allowlisting

**Set `force_ipv4: true` if BAOnly authorizes your gateway by IP and only its public IPv4 address is allowlisted.** All list, search and detail requests in a single invocation share an IPv4 transport. Its local bind address is `0.0.0.0`. Register the gateway's actual public outbound address with BAOnly.

If the hostname has no IPv4 address or the IPv4 connection fails, the plugin reports “无法通过 IPv4 连接查询站” without retrying over IPv6. Turning the option off preserves the default httpx connection behavior. With an explicit transport, httpx does not automatically apply environment proxy settings. Check the outbound address if your deployment relies on a proxy.

### Using the bot

| Example | Result |
| --- | --- |
| `/bao` | Up to eight upcoming events per page |
| `/baonly query upcoming 深圳市` | Upcoming events in Shenzhen |
| `/baonly query all 广州市 2` | Page two of all Guangzhou events |
| `/baonly detail 广州 蔚蓝档案` | Best matching event by keywords |
| `/baonly detail <ID>` | Replace `<ID>` with a listed event ID for an exact lookup. A missing ID ends the request. |
| `/baonly detail q:ONLY` | Force a keyword search for a term that looks like an ID. |
| `/baonly help` | Help and source access |

Replies are in Chinese. The original event names and contributor names are preserved. Supported statuses are `upcoming`, `ongoing`, `past` and `all`. Dates use UTC+8. Chinese subcommands and statuses are listed in the Chinese guide above.

Each command or individual tool call makes at most two BAOnly API requests. Help makes none. List queries request only the specified page. An ID lookup makes one detail request. Keyword search requests one page, then fetches details only for the top match. Empty searches immediately return “没有找到匹配的活动” with attribution. The plugin never scans other pages or retries a missing event. Single strings of 1–64 ASCII letters, digits, underscores or hyphens are treated as IDs. Prefix those terms with `q:` to search by keyword.

Both footers accept nonempty text. Help, lists, details, errors and the tool's `reply` field use `footer_private` only for confirmed private chats. All other chats use `footer_group`. Some platforms treat a bare domain as a link and reject the entire message. Set `footer_group: "数据来源：BAOnly"` to remove the domain from group attribution while keeping the default private footer.

Link settings do not rewrite either footer. With links disabled, the plugin removes event, ticket, image and repository URLs, including links embedded in nested data. Group replies normally direct the user to ask privately. If private links are off, help directs users to the service operator. Unrecognized chat types hide links.

The tools `baonly_query_events` and `baonly_event_detail` retain structured data and include a Chinese `reply` field with attribution. Chat type comes from Hermes metadata. The plugin checks its command replies and the full tool result sent to the model. A later message drafted by the model is outside this plugin's delivery path. Use slash commands or display `reply` verbatim when exact output matters.

### Output checks

**Enable `require_output_check: true` if your deployment uses output checks.** This prevents an upgrade, Python environment change or process isolation change from silently leaving the deployment without a provider. Each invocation cleans external data, applies the link policy, adds the selected footer and checks both extension points.

- If neither source supplies a provider, the default is to use the built-in cleanup alone. With required checks enabled, commands send nothing and tools return `{}`. The warning contains only “未发现输出检查提供者”, with no message content, arguments or session details.
- If providers are present, all must explicitly approve regardless of this setting. The setting requires at least one provider and does not pin a particular provider.

Both interfaces receive three strings.

| Field | Value |
| --- | --- |
| `text` | The entire command reply or the exact serialized JSON tool result |
| `chat_type` | `private`, `group` or `unknown` |
| `kind` | `command` or `tool` |

1. An external component in the same Hermes process can register a tool named `output_check` through `ctx.register_tool` in the active profile. Its handler accepts the three fields and returns a JSON string. Use `{"allow":true}` to approve or `{"allow":false}` to deny.
2. Python providers may register under the `hermes_agent.output_checks` entry-point group in the provider's `pyproject.toml`. The sample below resolves to a function in `checks.py`. The function accepts three keyword arguments and may be synchronous or asynchronous. Only the boolean `True` passes. With isolated plugin processes, install the provider in the Python environment running this plugin. A tool registry in another process is invisible.

```toml
[project.entry-points."hermes_agent.output_checks"]
default = "checks:check"
```

```python
def check(*, text, chat_type, kind):
    return bool(text.strip())
```

The example rejects empty output. Replace it with your policy. All discovered providers must approve. A denial, invalid result, exception during discovery, loading or invocation, or timeout suppresses the command reply. Blocked tools return only `{}`. No unchecked fallback message is sent. Timed-out synchronous checks may finish in the background. Late results are discarded. Only register providers you trust.

### Source and tests

The default `source_url` points to [this repository](https://github.com/cloudris/baonly-plugin-hermes). Use a commit permalink for a pinned deployment. If you modify the plugin, link to the complete source including your changes. Verify that all remote users can obtain the corresponding source for the running version at no charge, including users who cannot start a private chat. See [AGPL section 13](LICENSE#L540) and [NOTICE.md](NOTICE.md).

Run `python -m unittest discover -s tests -v` from the extracted plugin directory with Python 3.11+ and `httpx`. Tests use synthetic data without a live API key or chat account. See the [Hermes developer guide](https://hermesagent.com/docs/developer-guide/plugins).
