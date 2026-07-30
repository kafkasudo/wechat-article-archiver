# wxmd：公众号文章归档 CLI

[![CI](https://github.com/kafkasudo/wechat-article-archiver/actions/workflows/ci.yml/badge.svg)](https://github.com/kafkasudo/wechat-article-archiver/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

输入一条公开的微信公众号文章链接，将正文转换为 Markdown，并把正文插图下载到本地。最终产物是一个可独立移动、离线阅读的文件夹。

当前版本：`0.2.0`。项目采用 [MIT License](LICENSE)，欢迎使用、修改和贡献。

> Archive a user-provided public WeChat article as Markdown and local images.

## 功能特点

- 一条命令归档单篇公开公众号文章；
- 提取标题、公众号名称、发布时间、正文和插图；
- 图片保存到本地，并改写为 Markdown 相对路径；
- 支持 JPEG、PNG、GIF、WebP 和 AVIF；
- 相同图片按 SHA-256 内容哈希去重；
- 命中已有归档时不再请求平台；
- 所有步骤成功后才发布最终目录，失败不留下半成品；
- 默认输出到 `~/Downloads/wxmd`；
- 支持 macOS、Linux 和 Python 3.9～3.14；
- 提供 wheel、source distribution、测试和 GitHub Actions。

## 快速开始

安装完成后，只需要：

```bash
wxmd "https://mp.weixin.qq.com/s/ARTICLE_ID"
```

成功输出示例：

```text
已归档：文章标题
公众号：示例公众号
图片：9 张
目录：/Users/example/Downloads/wxmd/20260101-文章标题-a1b2c3d4
```

## 安装

需要 Python 3.9 或更高版本。

### 从源码安装独立 CLI

下载或克隆项目后：

```bash
git clone https://github.com/kafkasudo/wechat-article-archiver.git
cd wechat-article-archiver
./scripts/install-cli.sh
```

安装器会：

- 在 `~/.local/share/wxmd/venv` 创建独立 Python 环境；
- 将当前项目安装到该环境；
- 在 PATH 中可写的目录创建 `wxmd` 命令；
- 不覆盖不属于本项目的同名命令；
- 不修改 `.zshrc`。

更新全局 CLI 时，在项目目录重新运行同一安装命令即可。

### 使用 pipx

已经安装 `pipx` 的用户可以在项目根目录运行：

```bash
pipx install .
```

也可以直接从 GitHub 安装：

```bash
pipx install git+https://github.com/kafkasudo/wechat-article-archiver.git
```

项目正式发布到 PyPI 后，可使用：

```bash
pipx install wechat-article-archiver
```

> 当前仓库已具备发行包配置，但本步骤仍需要维护者实际创建 PyPI 项目并发布版本。

### 开发环境

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[dev]'
```

项目同时提供 `wxmd` 和 `wechat-archive` 两个等价入口，推荐使用较短的 `wxmd`。

如果需要显式启用浏览器回退：

```bash
python -m pip install 'wechat-article-archiver[browser]'
playwright install chromium
```

浏览器回退默认关闭，因为它会额外加载一次文章页面。

## 使用

归档一篇文章：

```bash
wxmd "https://mp.weixin.qq.com/s/ARTICLE_ID"
```

默认输出到 `~/Downloads/wxmd/`。

再次输入同一规范化链接时，会直接返回已有目录，不请求平台。确实需要重新生成时：

```bash
wxmd "https://mp.weixin.qq.com/s/ARTICLE_ID" --force
```

只有在静态页面被判断为正常入口但找不到正文时，才建议人工决定是否额外尝试一次浏览器加载：

```bash
wxmd "https://mp.weixin.qq.com/s/ARTICLE_ID" \
  --browser-fallback
```

临时指定其他输出目录：

```bash
wxmd "https://mp.weixin.qq.com/s/ARTICLE_ID" --output ./my-archives
```

长期修改默认目录：

```bash
export WXMD_OUTPUT_DIR="$HOME/Documents/公众号归档"
```

查看帮助和版本：

```bash
wxmd --help
wxmd --version
```

### CLI 参数

| 参数 | 说明 |
| --- | --- |
| `URL` | 必填，公开的 `mp.weixin.qq.com/s` 文章链接 |
| `-o, --output PATH` | 临时指定输出根目录 |
| `--force` | 忽略同链接的本地缓存并重新生成 |
| `--browser-fallback` | 静态正文缺失时额外进行一次浏览器加载 |
| `--verbose` | 显示脱敏后的诊断详情 |
| `--version` | 显示版本 |
| `--help` | 显示帮助 |

卸载全局短命令：

```bash
unlink /opt/homebrew/bin/wxmd
```

若安装器选择了其他命令目录，请以 `command -v wxmd` 的结果为准。独立运行环境位于 `~/.local/share/wxmd/venv`，确认不再需要后可单独移除。

预期输出：

```text
~/Downloads/wxmd/
└── 20260101-文章标题-a1b2c3d4/
    ├── article.md
    └── images/
        ├── 001-2f9c32a1.gif
        └── 002-b147c091.jpeg
```

`article.md` 中使用相对路径引用图片，因此整个文章目录可以直接复制、压缩或导入 Obsidian、Typora 等 Markdown 工具。

生成的 Markdown 包含 YAML front matter：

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

正文内容。

![插图 1](images/001-2f9c32a1.png)
```

## 降低平台封控风险

程序采用保守请求策略：

- 用户每次只能主动提交一篇文章；
- 先检查本地缓存，命中时为零平台请求；
- 正文页面默认只请求一次，不自动重试；
- 图片 CDN 并发限制为 2；
- 浏览器回退默认关闭；
- 遇到 HTTP 429、验证、登录、付费、删除或频控提示立即停止；
- 不包含代理池、Cookie 池、验证码识别、账号轮换和批量发现。

这些措施用于减少不必要请求，不保证平台永远不会调整页面结构或访问策略。

## 支持范围

支持：

- 用户主动提交的单篇、公开、无需登录的 `mp.weixin.qq.com` 文章；
- 标题、公众号名称、发布时间、来源链接和正文；
- JPEG、PNG、GIF、WebP 等常见正文图片；
- 段落、标题、粗体、斜体、列表、引用、链接、代码块和基础表格；
- 下载失败时给出明确错误，不留下半成品目录。

暂不支持：

- 公众号历史文章列表或批量抓取；
- 登录、验证码、访问频率限制的绕过；
- 已删除、违规不可见、付费或其他无权访问的文章；
- 视频、音频、小程序卡片和公众号名片的离线还原；
- 还原公众号原文的像素级排版。

## 工作流程

```mermaid
flowchart LR
    A["输入单篇链接"] --> B["URL 安全校验"]
    B --> C["检查本地缓存"]
    C -->|命中| H["返回 Downloads 中的归档"]
    C -->|未命中| D["单次获取文章页面"]
    D --> E["解析并清洗正文"]
    E --> F["低并发下载与校验图片"]
    F --> G["生成并校验 Markdown"]
    G --> H
```

核心代码按获取、解析、图片、Markdown 和输出分层。解析器可以使用脱敏 HTML fixture 离线测试，CI 不会自动访问真实公众号页面。

## 重要使用边界

本项目定位为本地、低频、用户主动触发的个人归档工具。使用者应只归档自己拥有或已获授权使用的内容，并遵守平台规则、著作权和个人信息保护要求。

微信公众平台当前的 `robots.txt` 对文章路径未开放自动抓取。若要把本工具做成公开 SaaS、多人服务或批量采集系统，应先取得适当授权并重新进行合规评估。详见[调研报告](docs/RESEARCH.md)。

## 文档

- [技术调研与可行性结论](docs/RESEARCH.md)
- [开发设计与实施计划](docs/DEVELOPMENT.md)
- [贡献指南](CONTRIBUTING.md)
- [安全政策](SECURITY.md)
- [更新日志](CHANGELOG.md)

## 项目结构

```text
.
├── src/wechat_archiver/    # 主程序
│   ├── fetchers/           # HTTP 与显式浏览器回退
│   ├── images/             # 图片下载、校验和去重
│   └── parsing/            # 微信 DOM 与 Markdown 转换
├── tests/                  # 离线单元和集成测试
├── scripts/install-cli.sh  # macOS/Linux 独立安装器
├── docs/                   # 调研和开发设计
├── pyproject.toml          # Python 包与工具配置
└── .github/workflows/      # 持续集成
```

## 开发验证

安装开发依赖并运行检查：

```bash
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/ruff format --check .
.venv/bin/ruff check .
.venv/bin/pytest -q
.venv/bin/python -m build
.venv/bin/twine check dist/*
```

GitHub Actions 会在 Python 3.9、3.11、3.13 和 3.14 上运行测试，并验证 wheel 与 source distribution。

当前测试覆盖默认 Downloads 目录、URL 安全策略、限频停止、DOM 解析、图片签名与去重、Markdown、本地缓存、CLI 退出码和无图片端到端归档。

## 构建发行包

```bash
.venv/bin/python -m build
.venv/bin/twine check dist/*
```

产物：

```text
dist/
├── wechat_article_archiver-0.2.0-py3-none-any.whl
└── wechat_article_archiver-0.2.0.tar.gz
```

上传 PyPI 前需要维护者注册对应项目，并配置 PyPI API token 或 Trusted Publishing。项目不会自动上传发行包。

## 参与贡献

欢迎提交 Issue 和 Pull Request。开始前请阅读：

- [贡献指南](CONTRIBUTING.md)
- [安全政策](SECURITY.md)

特别欢迎以下贡献：

- 经授权、脱敏的页面结构 fixture；
- 对复杂表格、纯图片文章和特殊编辑器样式的兼容；
- 更清晰的错误信息和跨平台安装体验；
- 文档、测试和国际化。

不接受用于绕过验证码、登录、付费、频控或其他平台限制的功能。

## 后续计划

1. 增加更多经脱敏的真实结构 fixture；
2. 完善复杂表格、纯图片文章和特殊编辑器样式；
3. 在获得授权的文章上进行更多低频人工验收；
4. CLI 稳定后再考虑仅绑定本机的网页界面。

## License

[MIT](LICENSE) © 2026 wxmd contributors
