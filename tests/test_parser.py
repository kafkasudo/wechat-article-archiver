from datetime import datetime

import pytest

from wechat_archiver.config import Settings
from wechat_archiver.errors import ArchiveError, ErrorCode
from wechat_archiver.parsing.wechat import parse_wechat_article

ARTICLE_HTML = """
<!doctype html>
<html>
  <head>
    <meta property="og:title" content="回退标题">
    <title>页面标题</title>
  </head>
  <body>
    <h1 id="activity-name">\u200b测试文章</h1>
    <a id="js_name">测试公众号</a>
    <div id="js_content">
      <section><strong>第一段正文</strong></section>
      <p>第二段正文，包含 <a href="/s/other">一个链接</a>。</p>
      <p><img class="wxw-img" data-src="https://mmbiz.qpic.cn/demo/640?wx_fmt=png"></p>
      <div class="mp_profile_iframe_wrp"><img src="https://mmbiz.qpic.cn/avatar/0"></div>
      <img class="we-emoji" alt="🙂" src="https://mmbiz.qpic.cn/emoji/0">
    </div>
    <script>
      var nickname = htmlDecode("脚本公众号");
      var ct = "1704067200";
    </script>
  </body>
</html>
"""


def test_parses_metadata_content_and_lazy_image():
    article = parse_wechat_article(
        ARTICLE_HTML,
        "https://mp.weixin.qq.com/s/abc",
        Settings(verify_public_dns=False),
    )

    assert article.metadata.title == "测试文章"
    assert article.metadata.account == "测试公众号"
    assert isinstance(article.metadata.published_at, datetime)
    assert len(article.images) == 1
    assert article.images[0].source_url.startswith("https://mmbiz.qpic.cn/demo/")
    assert 'data-archive-image="1"' in article.content_html
    assert "mp_profile_iframe_wrp" not in article.content_html
    assert "🙂" in article.content_html
    assert "https://mmbiz.qpic.cn/demo/" not in article.content_html


def test_detects_rate_limit_page_without_retrying():
    html = "<html><title>提示</title><body>访问过于频繁，请稍后再试</body></html>"
    with pytest.raises(ArchiveError) as error:
        parse_wechat_article(
            html,
            "https://mp.weixin.qq.com/s/abc",
            Settings(verify_public_dns=False),
        )
    assert error.value.code == ErrorCode.RATE_LIMITED


def test_parses_mmecoa_wechat_image():
    html = """
    <html>
      <head><meta property="og:title" content="新图片 CDN"></head>
      <body>
        <div id="js_content">
          <p>正文内容足够长。</p>
          <img data-src="https://mmecoa.qpic.cn/mmecoa_png/example/640?from=appmsg">
        </div>
      </body>
    </html>
    """

    article = parse_wechat_article(
        html,
        "https://mp.weixin.qq.com/s/abc",
        Settings(verify_public_dns=False),
    )

    assert len(article.images) == 1
    assert article.images[0].source_url.startswith("https://mmecoa.qpic.cn/mmecoa_png/")
    assert 'data-archive-image="1"' in article.content_html
