from pathlib import Path

import pytest

import wechat_archiver.archive as archive_module
from wechat_archiver.archive import archive_article
from wechat_archiver.config import Settings
from wechat_archiver.models import FetchResult

TEXT_ARTICLE_HTML = """
<html>
  <body>
    <h1 id="activity-name">缓存测试文章</h1>
    <a id="js_name">测试号</a>
    <div id="js_content">
      <p>这是一段足够长、可以完成归档测试的正文内容。</p>
    </div>
    <script>var ct = "1704067200";</script>
  </body>
</html>
"""


@pytest.mark.asyncio
async def test_end_to_end_text_article_then_uses_cache(monkeypatch, tmp_path: Path):
    calls = 0

    async def fake_fetch(url, settings):
        nonlocal calls
        calls += 1
        return FetchResult(html=TEXT_ARTICLE_HTML, final_url=url)

    monkeypatch.setattr(archive_module, "fetch_article_html", fake_fetch)
    settings = Settings(verify_public_dns=False)
    url = "https://mp.weixin.qq.com/s/cache-test"

    first = await archive_article(url, tmp_path / "output", settings=settings)
    second = await archive_article(url, tmp_path / "output", settings=settings)

    assert calls == 1
    assert first.cached is False
    assert second.cached is True
    assert first.path == second.path
    assert (first.path / "article.md").is_file()
    assert (first.path / "images").is_dir()
    assert list((first.path / "images").iterdir()) == []
