# 微信公众号文章归档：技术调研

调研日期：2026-07-30

## 1. 结论摘要

这个任务在技术上可实现。对于公开、无需登录的单篇公众号文章，可以从文章页面中提取标题、公众号名称、发布时间和正文 DOM，再把正文中的懒加载图片下载到本地，最后将清洗后的 HTML 转换为 Markdown。

建议第一版做成本地 CLI，而不是公开在线服务：

- 输入只有一条用户主动提供的文章链接；
- 一次只处理一篇文章；
- 不发现、不遍历公众号历史文章；
- 遇到验证码、频率限制、登录或付费提示立即停止，不尝试绕过；
- 默认采用“全部成功才发布结果”的原子化输出。

这个建议同时考虑了工程复杂度、内容版权和平台访问边界。

## 2. 实测结果

本次使用一条公开的 `https://mp.weixin.qq.com/s/...` 文章进行只读验证，得到以下结果：

| 项目 | 观察结果 |
| --- | --- |
| 页面响应 | 普通浏览器请求可返回 `200` 和完整 HTML |
| 标题 | 可从 `#activity-name` 获取，`meta[property="og:title"]` 可作为回退 |
| 公众号名称 | 可从 `#js_name` 获取，页面脚本中的 `nickname` 可作为受控回退 |
| 正文 | 位于 `#js_content` |
| 发布时间 | 页面脚本中存在 Unix 时间戳 `ct`；必须用受限正则提取，不执行脚本 |
| 正文图片 | 图片常把真实地址放在 `data-src`，而不是 `src` |
| 图片下载 | `mmbiz.qpic.cn` 返回真实 `Content-Type`，实测 GIF 可成功下载 |
| 动态加载 | 样本正文已在初始 HTML 内，但不能假设所有文章永远如此 |

这些选择器是对当前页面结构的工程观察，不是微信提供的稳定 API。实现必须使用多级回退和结构校验，并通过测试样本监控页面结构变化。

## 3. 页面特征与处理重点

### 3.1 链接形式

常见入口包括：

```text
https://mp.weixin.qq.com/s/短标识
https://mp.weixin.qq.com/s?__biz=...&mid=...&idx=...&sn=...
```

分享链接还可能携带 `scene`、`subscene`、`clicktime`、`enterid`、`exportkey`、`pass_ticket` 等参数。程序日志和 Markdown 元数据不应原样保存潜在的临时或敏感参数，只保存清理后的规范化来源链接。

### 3.2 正文 HTML

公众号编辑器大量使用 `section`、`span` 和内联样式。仅调用通用 HTML-to-Markdown 库会遇到以下问题：

- 相邻 `section` 可能被拼接成同一段；
- 视觉上的粗体、删除线或缩进可能只存在于 `style`；
- 空段落、装饰节点和公众号名片可能产生噪音；
- 懒加载图片的 `src` 可能只是空白占位图；
- 二维码、表情图片和推荐卡片不一定属于正文插图。

因此需要先做“微信 DOM 规范化”，再进行通用 Markdown 转换。

### 3.3 图片

正文图片应按 DOM 顺序编号。地址优先级：

1. `data-src`
2. `data-original`
3. 非占位的 `src`

文件扩展名不能只相信 URL。应优先使用响应的 `Content-Type`，再用文件签名校验；URL 中的 `wx_fmt` 只能作为提示。相同内容可通过 SHA-256 去重，但 Markdown 中的出现顺序不能改变。

### 3.4 不可访问状态

页面可能返回 HTTP 200，但正文实际是：

- 访问环境异常或操作频繁；
- 文章已被发布者删除；
- 内容违规不可查看；
- 需要登录、验证或付费；
- 文章仅能在特定客户端打开。

获取器必须同时检查最终 URL、页面标题、已知提示文案和 `#js_content` 的有效文本长度。不能只依赖 HTTP 状态码。

## 4. 方案比较

| 方案 | 优点 | 缺点 | 适用场景 |
| --- | --- | --- | --- |
| HTTP 客户端 + HTML 解析 | 轻量、快、易测试；当前样本可用 | 页面结构或交付方式变化时可能失效 | 本地单篇 MVP 的快速路径 |
| Playwright 读取渲染后 DOM | 能执行正常页面脚本并读取最终 DOM | 安装体积和运行成本更高；仍不能绕过验证和授权限制 | HTTP 页面缺少正文时的回退 |
| 浏览器扩展/手动点击采集 | 使用用户当前可见页面，适合个人工具 | 开发和分发更复杂；不再是纯粹“一条命令” | 强调用户在场和合规边界的版本 |
| 第三方公众号采集 API | 接入快 | 稳定性、隐私、费用和授权均依赖第三方 | 不建议作为核心依赖 |

推荐结构是：

1. HTTP 快速路径获取页面；
2. 如果拿到了正常文章但缺少可解析正文，仅在用户显式允许时再使用一次 Playwright；
3. 如果页面显示验证、登录、付费、删除或限制提示，直接返回明确错误；
4. 不加入代理池、验证码识别、账号 Cookie 收集等绕过机制。

## 5. 推荐技术栈

第一版使用 Python，原因是 HTML 清洗、Markdown 转换、CLI 和文件处理的生态成熟，代码量较小。

| 能力 | 建议组件 | 用途 |
| --- | --- | --- |
| CLI | Typer | 参数、帮助信息和退出码 |
| HTTP | HTTPX | 页面请求、图片并发流式下载、超时和大小限制 |
| 浏览器回退 | Playwright for Python | 读取正常渲染后的文章 DOM |
| DOM 解析 | Beautiful Soup + lxml | 选择器、节点清洗和结构改写 |
| Markdown | python-markdownify | 基础 HTML-to-Markdown，外加项目自定义转换器 |
| 数据模型 | Python dataclass 或 Pydantic | 文章和图片中间模型 |
| 测试 | pytest + respx | 单元测试、HTTP 模拟和文件输出测试 |

不建议第一版引入数据库、Redis、Celery、Docker 或前后端分离。它们对单机、单篇归档没有必要。

## 6. 合规和风险

### 6.1 平台访问规则

调研时访问的[微信公众平台 robots.txt](https://mp.weixin.qq.com/robots.txt)内容为对根路径 `Disallow: /`，只开放少量列出的路径，文章 `/s` 不在开放列表。robots.txt 不是内容授权，但它清楚表达了平台对自动化访问的偏好。

因此：

- 本项目不应默认部署为公开抓取服务；
- 不应提供批量、定时、历史文章发现或高并发抓取；
- 若组织要正式部署，应由业务方确认授权和合规依据；
- 若要求严格遵循 robots.txt，应改为浏览器扩展或用户手动导入已保存 HTML，而不是由服务端请求文章 URL。

### 6.2 内容权利

[腾讯知识产权平台的协议与规则汇总](https://ipr.tencent.com/policy/content/1)明确强调，传播内容应有合法来源，并且应拥有相应权利或取得必要授权。归档产物可能包含第三方文字、图片和个人信息，使用者需要对后续复制、分享和发布负责。

### 6.3 工程安全

用户输入的是 URL，必须按不可信数据处理：

- 只允许 HTTPS；
- 文章主机严格等于 `mp.weixin.qq.com`；
- 禁止 URL 用户名、密码和非标准端口；
- 每次重定向后重新校验主机；
- 图片只允许受信任的微信图片 CDN 主机；
- 拒绝内网、环回、链路本地和 `file:` 等地址；
- 限制单图大小、总大小、重定向次数、并发数和超时；
- 不执行从 HTML 中提取出的 JavaScript。

Python 官方文档也指出，`urlsplit()`/`urlparse()`只负责拆分 URL，并不会完成安全验证，调用方需要检查 scheme、hostname 和 path 等字段：[urllib.parse URL parsing security](https://docs.python.org/3/library/urllib.parse.html#url-parsing-security)。

## 7. 依赖资料

- [Playwright 页面与导航](https://playwright.dev/python/docs/pages)
- [Playwright 网络事件](https://playwright.dev/python/docs/network)
- [Beautiful Soup 文档](https://www.crummy.com/software/BeautifulSoup/bs4/doc/)
- [HTTPX 异步与流式响应](https://www.python-httpx.org/async/)
- [python-markdownify](https://github.com/matthewwithanm/python-markdownify)

## 8. 开发前已确定与待确定事项

已按以下假设编写开发方案：

- 第一版是本地 CLI；
- 一次输入一个链接；
- 只处理公开、无需登录的单篇文章；
- 最终目录只包含 `article.md` 和 `images/`；
- 图片全部成功才提交最终目录。

后续若目标改为公开网页、桌面应用、浏览器扩展或批量归档，需要重新评估交互方式、权限、任务队列、存储和平台合规。
