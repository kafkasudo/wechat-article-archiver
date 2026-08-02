import pytest

from wechat_archiver.errors import ArchiveError, ErrorCode
from wechat_archiver.url_policy import normalize_article_url, normalize_image_url

ARTICLE_HOSTS = ("mp.weixin.qq.com",)
IMAGE_HOSTS = ("mmbiz.qpic.cn", "mmbiz.qlogo.cn", "mmecoa.qpic.cn")


def test_normalizes_short_article_and_drops_tracking_query():
    result = normalize_article_url(
        " https://mp.weixin.qq.com/s/Abc_123-x?scene=1#fragment ",
        ARTICLE_HOSTS,
    )
    assert result == "https://mp.weixin.qq.com/s/Abc_123-x"


def test_normalizes_legacy_article_and_keeps_only_identity_fields():
    result = normalize_article_url(
        "https://mp.weixin.qq.com/s?scene=1&mid=2&__biz=abc&idx=1&sn=xyz&pass_ticket=no",
        ARTICLE_HOSTS,
    )
    assert result == "https://mp.weixin.qq.com/s?__biz=abc&mid=2&idx=1&sn=xyz"


@pytest.mark.parametrize(
    "url",
    [
        "http://mp.weixin.qq.com/s/abc",
        "https://mp.weixin.qq.com:444/s/abc",
        "https://mp.weixin.qq.com.evil.example/s/abc",
        "https://user:pass@mp.weixin.qq.com/s/abc",
        "https://mp.weixin.qq.com/cgi-bin/home",
    ],
)
def test_rejects_unsafe_or_unsupported_article_urls(url):
    with pytest.raises(ArchiveError):
        normalize_article_url(url, ARTICLE_HOSTS)


def test_rejects_external_image_host():
    with pytest.raises(ArchiveError) as error:
        normalize_image_url(
            "https://example.com/image.png",
            "https://mp.weixin.qq.com/s/abc",
            IMAGE_HOSTS,
        )
    assert error.value.code == ErrorCode.UNSUPPORTED_URL


def test_normalizes_mmecoa_wechat_image_host():
    result = normalize_image_url(
        "https://mmecoa.qpic.cn/mmecoa_png/example/640?from=appmsg",
        "https://mp.weixin.qq.com/s/abc",
        IMAGE_HOSTS,
    )
    assert result == "https://mmecoa.qpic.cn/mmecoa_png/example/640?from=appmsg"
