# 贡献指南

感谢你考虑为 wxmd 贡献代码。

## 开发环境

```bash
git clone https://github.com/kafkasudo/wechat-article-archiver.git
cd wechat-article-archiver
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[dev]'
```

提交前运行：

```bash
.venv/bin/ruff format .
.venv/bin/ruff check .
.venv/bin/pytest -q
.venv/bin/python -m build
.venv/bin/twine check dist/*
```

## Pull Request 要求

- 一次 PR 聚焦一个问题；
- 新功能和修复应包含测试；
- 不提交完整第三方公众号文章、Cookie、临时令牌或个人信息；
- 页面 fixture 应最小化、脱敏，并确认有权用于测试；
- 不加入验证码识别、代理池、账号轮换、Cookie 池或频控绕过；
- 遇到平台限制时应停止并返回稳定错误码；
- 更新用户可见行为时同步更新 README 和 CHANGELOG。

## Issue 建议

报告解析问题时，请提供：

- wxmd 版本与操作系统；
- 稳定错误码和脱敏后的日志；
- 页面类型与预期行为；
- 最小化、可合法分享的 HTML 结构。

请勿公开粘贴 Cookie、包含临时令牌的完整分享链接或无权再发布的文章全文。
