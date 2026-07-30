# 公众号文章归档工具：开发设计

版本：0.2.0
日期：2026-07-30

实现状态：M0～M2 已完成；M3 的显式 Playwright 回退入口已实现，浏览器依赖默认不安装、不启用。

## 1. 产品定义

### 1.1 用户故事

作为内容归档者，我希望输入一条我有权访问和保存的公众号文章链接，得到一个包含 Markdown 正文和所有正文插图的文件夹，以便离线阅读、整理或导入知识库。

### 1.2 成功标准

对于一篇受支持的公开文章，运行：

```bash
wxmd "https://mp.weixin.qq.com/s/ARTICLE_ID"
```

程序应：

1. 校验并规范化链接；
2. 获取并确认页面是正常文章；
3. 提取元数据和正文；
4. 下载正文插图；
5. 把图片链接替换为本地相对路径；
6. 生成格式清晰的 `article.md`；
7. 原子化发布最终目录；
8. 输出最终目录的绝对路径和摘要。

### 1.3 非目标

- 公众号发现、搜索或历史文章遍历；
- 批量、定时或分布式采集；
- 登录态托管、验证码识别、代理池或限制绕过；
- 评论、阅读数、点赞数等动态数据；
- 像素级还原原文样式；
- 视频、音频和交互卡片的完整离线化。

## 2. 输出契约

### 2.1 目录命名

```text
{发布日期或unknown}-{安全标题}-{规范化URL哈希前8位}/
```

规则：

- Unicode 标题保留中文；
- `/\:*?"<>|`、控制字符和连续空白替换为 `-`；
- 去除首尾点号、空格和连字符；
- 标题部分最多 80 个 Unicode 字符；
- URL 哈希避免同名文章冲突；
- 同一规范化 URL 默认命中已有产物，不静默覆盖；`--force` 才重新生成。

### 2.2 固定结构

```text
文章目录/
├── article.md
└── images/
    ├── 001-<sha256前8位>.<ext>
    └── 002-<sha256前8位>.<ext>
```

无图片文章也保留空的 `images/` 目录，保证输出结构稳定。

### 2.3 Markdown 格式

```markdown
---
title: "文章标题"
account: "公众号名称"
published_at: "2026-01-01T08:00:00+08:00"
source_url: "https://mp.weixin.qq.com/s/ARTICLE_ID"
archived_at: "2026-07-30T12:00:00Z"
image_count: 2
---

# 文章标题

正文第一段。

![原图 alt 或“插图 1”](images/001-2f9c32a1.gif)
```

约束：

- UTF-8，无 BOM；
- 换行符统一为 LF；
- 图片路径只使用 `/`；
- 来源链接使用清理后的规范化 URL；
- YAML 字符串必须正确转义；
- 正文末尾仅保留一个换行；
- 正文内不保留远程图片 URL，除非未来显式提供 `--allow-partial`。

## 3. 总体架构

```mermaid
flowchart LR
    A["CLI 输入 URL"] --> B["URL 校验与规范化"]
    B --> C["文章获取器"]
    C -->|静态 HTML 正常| D["微信页面解析器"]
    C -->|正常页面但正文缺失| E["Playwright 回退"]
    E --> D
    C -->|验证、删除、登录或付费| X["明确失败，不绕过"]
    D --> F["DOM 清洗与语义规范化"]
    F --> G["图片计划与安全下载"]
    G --> H["本地图片路径回写"]
    H --> I["Markdown 转换与校验"]
    I --> J["临时目录"]
    J -->|全部校验通过| K["原子重命名为最终目录"]
```

核心原则是“获取、解析、下载、渲染、发布”分层。解析器只接收 HTML，不直接联网；图片下载器只接收已经过校验的图片计划。这样可以使用本地固定样本完成绝大多数测试。

## 4. 建议代码结构

```text
wechat-article-archiver/
├── pyproject.toml
├── README.md
├── src/
│   └── wechat_archiver/
│       ├── __init__.py
│       ├── cli.py
│       ├── config.py
│       ├── errors.py
│       ├── models.py
│       ├── url_policy.py
│       ├── fetchers/
│       │   ├── http.py
│       │   └── browser.py
│       ├── parsing/
│       │   ├── wechat.py
│       │   ├── normalize.py
│       │   └── markdown.py
│       ├── images/
│       │   ├── discover.py
│       │   ├── download.py
│       │   └── formats.py
│       └── output.py
└── tests/
    ├── fixtures/
    ├── unit/
    └── integration/
```

## 5. 中间数据模型

实现时可以用 dataclass；如果后续增加 Web API，再换成或补充 Pydantic 模型。

```python
@dataclass(frozen=True)
class ArticleMetadata:
    title: str
    account: str | None
    published_at: datetime | None
    source_url: str


@dataclass
class ImageAsset:
    order: int
    source_url: str
    alt: str
    local_name: str | None = None
    media_type: str | None = None
    sha256: str | None = None
    size_bytes: int | None = None


@dataclass
class ParsedArticle:
    metadata: ArticleMetadata
    content_html: str
    images: list[ImageAsset]
```

## 6. 详细处理流程

### 6.1 URL 校验与规范化

允许的文章 URL：

- scheme 必须是 `https`；
- hostname 必须严格等于 `mp.weixin.qq.com`；
- 不允许 username、password 或显式非 443 端口；
- path 必须为 `/s` 或以 `/s/` 开头；
- fragment 删除；
- 短链接 `/s/<id>` 删除所有追踪 query；
- 旧式 `/s?...` 只保留识别文章所需的 `__biz`、`mid`、`idx`、`sn` 等参数；
- query 参数按固定顺序重新编码，生成规范化 URL。

HTTP 重定向不应自动无限跟随。每跳最多 5 次，每次都重新执行相同的 scheme、端口、DNS/IP 和主机校验。若跳转到验证页面，可由状态识别器报告，不把它当成正常文章。

### 6.2 页面获取

HTTP 快速路径：

- 连接超时 10 秒，读取超时 20 秒，总超时 30 秒；
- 最大 HTML 5 MiB；超过限制立即中止；
- 只接受 `text/html`；
- 使用一个复用的 `httpx.AsyncClient`；
- 不持久化用户 Cookie；
- 失败重试最多 1 次，仅限连接重置或 5xx，不重试 4xx；
- 对同一主机并发为 1，并设置最小请求间隔。

Playwright 回退只在用户显式传入 `--browser-fallback`，并且页面被判断为正常文章入口但静态 HTML 缺少正文时触发。默认关闭，避免额外的文章页面请求。遇到验证码、登录、删除、违规、付费或频控状态时不得用浏览器继续尝试绕过。

浏览器上下文采用非持久化配置，用完关闭。读取：

- 最终 URL；
- 页面标题；
- `#activity-name`；
- `#js_name`；
- `#js_content` 的 `innerHTML`；
- 页面中必要的公开元数据。

### 6.3 页面状态识别

状态识别优先于正文解析。建议错误类型：

| 错误码 | 含义 |
| --- | --- |
| `INVALID_URL` | URL 语法或安全策略不通过 |
| `UNSUPPORTED_URL` | 不是受支持的公众号文章链接 |
| `FETCH_TIMEOUT` | 页面或资源超时 |
| `FETCH_REJECTED` | HTTP 状态或内容类型不允许 |
| `VERIFICATION_REQUIRED` | 页面要求验证或提示环境异常 |
| `RATE_LIMITED` | 页面提示访问频繁 |
| `LOGIN_REQUIRED` | 需要登录或客户端访问 |
| `PAYWALLED` | 付费内容 |
| `ARTICLE_UNAVAILABLE` | 已删除、违规或不可见 |
| `ARTICLE_STRUCTURE_CHANGED` | 找不到可信的文章结构 |
| `IMAGE_DOWNLOAD_FAILED` | 至少一张正文图片无法安全下载 |
| `OUTPUT_FAILED` | 文件写入、校验或发布失败 |

错误消息应面向普通用户说明下一步，不输出堆栈；`--verbose` 才输出诊断信息。

### 6.4 元数据提取

按以下优先级提取：

标题：

1. `#activity-name` 的可见文本；
2. `meta[property="og:title"]`；
3. 页面 `<title>` 去除平台后缀。

公众号名称：

1. `#js_name` 的可见文本；
2. 受限匹配页面脚本中的 `nickname` 字面量。

发布时间：

1. 页面公开的机器可读时间字段；
2. 页面显示时间；
3. 受限匹配脚本中的整数 `ct` 并按 Unix 秒转换。

不得 `eval()` 或执行从页面中抽出的脚本。标题必须非空且长度合理；正文的去空白文本应达到最低阈值，否则返回结构变化错误。

### 6.5 正文清洗和规范化

操作顺序：

1. 克隆 `#js_content`，避免修改原始解析树；
2. 删除 `script`、`style`、`noscript`、表单、不可见追踪节点；
3. 删除公众号名片、小程序卡片、二维码跳转组件等非正文交互组件；
4. 将微信表情图替换为 `alt` 文本；
5. 将每个正文图片替换为带稳定 `asset_id` 的占位节点；
6. 把块级 `section` 规范化为带明确边界的 `div` 或 `p`；
7. 将可可靠识别的内联样式转为语义标签，例如粗体和删除线；
8. 删除纯装饰的空节点，合并过量空行；
9. 保留链接文本和正常的 `http/https` 目标；
10. 输出供 Markdown 转换器使用的干净 HTML。

不要尝试完整解释所有 CSS。颜色、字号、背景、对齐和复杂布局允许丢失；文本顺序、段落边界、链接和图片顺序必须保留。

### 6.6 图片发现与下载

发现规则：

- 仅遍历清洗前的 `#js_content`；
- `data-src` > `data-original` > `src`；
- 忽略空地址、空白占位图、追踪像素和微信表情；
- `//host/path` 规范化为 `https://host/path`；
- 按 DOM 首次出现顺序分配 `order`；
- 同 URL 先合并请求，下载后再按内容哈希去重。

安全策略：

- 默认只允许 `mmbiz.qpic.cn`、`mmbiz.qlogo.cn` 等代码中明确列出的微信图片 CDN；
- 解析后的目标 IP 不得属于环回、私网、链路本地、保留或组播范围；
- 每次重定向重新校验；
- 并发下载最多 4；
- 单图最大 30 MiB；
- 单篇图片总量最大 200 MiB；
- 最多 200 张图；
- 流式写入临时文件并同步计算 SHA-256；
- 只接受 JPEG、PNG、GIF、WebP 和 AVIF；
- SVG 默认拒绝，后续若支持必须先清洗脚本、外链和事件属性；
- 响应 MIME 与文件签名冲突时以安全校验结果为准，并记录告警。

命名规则：

```text
{DOM顺序三位编号}-{sha256前8位}.{规范扩展名}
```

GIF 和 WebP 应保留原动画，不转换为静态 JPEG。

### 6.7 Markdown 转换

使用 `python-markdownify` 作为基础，但封装项目自定义转换器：

- heading 使用 ATX 风格；
- 列表统一使用 `-`；
- `br` 使用 Markdown 硬换行；
- 表格无表头时可选择首行作为表头；
- 图片占位节点转换为 `![alt](images/文件名)`；
- 微信 `section` 已在前一步规范化；
- 连续 3 个以上空行压缩为 2 个；
- 标题只在 front matter 后生成一次。

转换完成后执行完整性检查：

- 每个 Markdown 本地图片引用都存在；
- 每个下载图片至少被 Markdown 引用一次；
- 所有相对路径都位于文章目录内；
- Markdown 不包含 `mmbiz.qpic.cn` 等远程图片地址；
- 正文非空；
- UTF-8 编解码通过。

### 6.8 原子化输出

在最终输出目录的同一文件系统中创建专用临时目录，例如：

```text
.wechat-archive-tmp-<随机值>/
```

只有当 HTML 解析、全部图片下载、Markdown 生成和完整性检查均通过后，才将临时目录原子重命名为最终目录。失败时删除本次专用临时目录，不影响已有归档。

不得把工作区根目录、用户主目录或未经解析的用户输入作为清理目标。

## 7. CLI 设计

```text
wxmd URL [OPTIONS]

Options:
  -o, --output PATH      输出根目录，默认 ~/Downloads/wxmd
  --force                重新生成已存在的同 URL 归档
  --browser-fallback     允许在正常页面缺正文时额外使用一次 Playwright，默认关闭
  --verbose              输出诊断日志
  --version              显示版本
  --help                 显示帮助
```

成功输出示例：

```text
已归档：文章标题
公众号：示例公众号
图片：12 张
目录：/Users/example/Downloads/wxmd/20260101-文章标题-a1b2c3d4
```

退出码：

- `0`：成功；
- `2`：输入或 URL 错误；
- `3`：文章不可访问或不受支持；
- `4`：网络或图片失败；
- `5`：解析或页面结构变化；
- `6`：本地输出失败；
- `1`：未分类内部错误。

## 8. 日志与隐私

默认日志只记录：

- 本次任务 ID；
- 规范化且已去敏的 URL；
- 阶段、耗时、图片数量和总字节数；
- 稳定错误码。

不记录：

- 完整分享 query；
- Cookie、请求头中的认证信息；
- 正文全文；
- 图片二进制；
- Playwright 存储状态。

临时 HTML 只在内存中处理。`--verbose` 也不应输出 Cookie 或含临时令牌的 URL。

## 9. 测试策略

### 9.1 固定样本

测试仓库保存经过脱敏和最小化的 HTML fixture，不把完整第三方文章当作测试资产。至少包含：

1. 普通文本 + 多张懒加载图片；
2. 列表、引用、链接、表格和复杂 `section`；
3. GIF、重复图片、微信表情和公众号名片；
4. 已删除页面；
5. 验证或访问频繁页面；
6. DOM 缺失或结构变化页面。

### 9.2 单元测试

- URL 规范化和恶意 URL；
- 标题/作者/时间的多级回退；
- `data-src` 优先级和占位图过滤；
- DOM 清洗后的段落边界；
- Markdown 转义和 YAML 转义；
- MIME、文件签名和扩展名映射；
- SHA-256 去重；
- 目录安全命名；
- 失败后的临时目录清理。

### 9.3 集成测试

使用 HTTP 模拟覆盖：

- 重定向；
- 超时；
- 超大响应；
- MIME 欺骗；
- 图片部分失败；
- 重试规则；
- 全流程目录输出。

真实网络测试默认不在 CI 中运行。开发者显式提供 `WECHAT_ARCHIVER_TEST_URL` 时，才运行单篇、低频、只读的 smoke test。

### 9.4 验收测试

MVP 合并前至少人工验证 5 篇有权使用的不同结构文章：

- 纯文字；
- 多图；
- GIF；
- 含列表/引用/表格；
- 包含公众号卡片或推荐链接。

验收要求：

- 标题、账号、发布时间正确或明确标记未知；
- 正文阅读顺序正确；
- 成功下载的图片数量与 Markdown 引用一致；
- 目录移动后图片仍可显示；
- 无远程正文图片依赖；
- 失败场景无半成品目录；
- 不触发验证绕过或自动高频重试。

## 10. 实施里程碑

### M0：项目骨架

- `pyproject.toml`、包结构、lint、type check、pytest；
- 错误模型、配置和 URL 策略；
- 2～3 个最小化 fixture。

### M1：离线解析闭环

- 元数据和正文解析；
- DOM 清洗；
- 图片计划；
- Markdown 转换；
- 使用本地假图片生成完整输出。

完成标准：完全不联网也能从 fixture 生成验收目录。

### M2：联网单篇 MVP

- HTTP 获取器；
- 图片安全流式下载；
- 原子化输出；
- CLI、用户错误消息和集成测试。

完成标准：对一篇授权的公开文章端到端成功。

### M3：浏览器回退和稳定性

- Playwright 非持久化上下文；
- 正常文章缺少静态正文时回退；
- 限制页面识别；
- 更多结构样本和回归测试。

### M4：可选本地网页

如果 CLI 验证成功，再增加仅绑定 `127.0.0.1` 的本地网页：

- 输入链接；
- 显示阶段和错误；
- 完成后下载 ZIP 或打开输出目录。

这个阶段复用同一归档核心，不在路由层实现抓取逻辑。

## 11. MVP 完成定义

以下条件全部满足才视为第一版完成：

- 文档中的 CLI 可运行；
- 有类型检查、单元测试和集成测试；
- 至少 5 个结构样本通过；
- 受支持文章生成固定目录结构；
- 图片经过大小、主机、MIME 和文件签名校验；
- Markdown 仅引用本地图片；
- 失败不会发布半成品；
- 不包含验证码、登录、代理或频控绕过；
- README 包含安装、使用、限制和合规说明；
- 依赖版本范围已声明，发行包元数据与支持的 Python 版本通过 CI 验证。
