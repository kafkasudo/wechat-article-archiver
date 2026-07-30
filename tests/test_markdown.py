from datetime import datetime, timezone

from wechat_archiver.models import ArticleMetadata, ImageAsset, ParsedArticle
from wechat_archiver.parsing.markdown import render_markdown


def test_renders_front_matter_and_local_image_reference():
    asset = ImageAsset(
        order=1,
        marker="1",
        source_url="https://mmbiz.qpic.cn/demo/640",
        alt="示意图",
        local_name="001-abcdef12.png",
    )
    article = ParsedArticle(
        metadata=ArticleMetadata(
            title="标题",
            account="账号",
            published_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source_url="https://mp.weixin.qq.com/s/abc",
        ),
        content_html='<p>正文</p><img alt="示意图" data-archive-image="1"/>',
        images=[asset],
    )

    result = render_markdown(article, datetime(2026, 7, 30, tzinfo=timezone.utc))
    assert 'title: "标题"' in result
    assert "# 标题" in result
    assert "![示意图](images/001-abcdef12.png)" in result
    assert "mmbiz.qpic.cn" not in result


def test_removes_empty_wechat_breaks_without_breaking_bold_text():
    article = ParsedArticle(
        metadata=ArticleMetadata(
            title="标题",
            account=None,
            published_at=None,
            source_url="https://mp.weixin.qq.com/s/abc",
        ),
        content_html="<p><strong>加粗内容<br></strong></p><p><br></p><p>下一段</p>",
        images=[],
    )

    result = render_markdown(article, datetime(2026, 7, 30, tzinfo=timezone.utc))
    assert "**加粗内容**" in result
    assert "\\**" not in result
    assert "\n\\\n" not in result
