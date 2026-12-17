import boto3
import pytest

from quickread import collect, images

JPEG, PNG, GIF, WEBP = (
    b"\xff\xd8\xff\xe0" + b"x" * 20,
    b"\x89PNG\r\n\x1a\n" + b"x" * 20,
    b"GIF89a" + b"x" * 20,
    b"RIFF\x10\x00\x00\x00WEBPVP8 ",
)
FEED = b"""<?xml version="1.0"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel><title>t</title>
<item><title>Media content wins</title><link>https://n.example/1</link>
  <media:content url="https://cdn.example/1.jpg" medium="image"/><media:thumbnail url="https://cdn.example/1-t.jpg"/></item>
<item><title>Thumbnail only</title><link>https://n.example/2</link><media:thumbnail url="https://cdn.example/2.jpg"/></item>
<item><title>Enclosure</title><link>https://n.example/3</link>
  <enclosure url="https://cdn.example/3.mp3" type="audio/mpeg" length="1"/>
  <enclosure url="https://cdn.example/3.jpg" type="image/jpeg" length="1"/></item>
<item><title>Escaped img in HTML</title><link>https://n.example/4</link>
  <description>&lt;p&gt;&lt;img alt="" src="https://cdn.example/4.jpg?w=1&amp;amp;q=2"&gt;Text&lt;/p&gt;</description></item>
<item><title>Video only</title><link>https://n.example/5</link><media:content url="https://cdn.example/5.mp4" medium="video"/></item>
<item><title>Not a web URL</title><link>https://n.example/6</link><media:thumbnail url="javascript:alert(1)"/></item>
<item><title>Logo one</title><link>https://n.example/7</link><media:thumbnail url="https://cdn.example/logo.png"/></item>
<item><title>Logo two</title><link>https://n.example/8</link><media:thumbnail url="https://cdn.example/logo.png"/></item>
</channel></rss>"""


def test_feed_pictures_in_order_of_preference_and_logos_dropped():
    got = {it["title"]: it["image"] for it in collect.parse_feed(FEED, "f")}
    assert got == {
        "Media content wins": "https://cdn.example/1.jpg",
        "Thumbnail only": "https://cdn.example/2.jpg",
        "Enclosure": "https://cdn.example/3.jpg",
        "Escaped img in HTML": "https://cdn.example/4.jpg?w=1&q=2",
        "Video only": None,
        "Not a web URL": None,
        "Logo one": None,
        "Logo two": None,
    }


@pytest.mark.parametrize(
    "html,want",
    [
        ('<meta property="og:image" content="https://cdn.example/a.jpg">', "https://cdn.example/a.jpg"),
        ("<meta content='/img/b.png' property='og:image' />", "https://n.example/img/b.png"),
        ('<meta name="twitter:image" content="https://cdn.example/c.jpg?a=1&amp;b=2">', "https://cdn.example/c.jpg?a=1&b=2"),
        ('<meta property="og:title" content="x"><meta property="og:image" content="data:image/png;base64,AA">', None),
        ("<p>no meta</p>", None),
    ],
)
def test_og_image(html, want):
    assert images.og_image(html, "https://n.example/story/1") == want


@pytest.mark.parametrize(
    "data,want",
    [
        (JPEG, "jpg"),
        (PNG, "png"),
        (GIF, "gif"),
        (WEBP, "webp"),
        (b"<svg xmlns=...>", None),
        (b"<!doctype html>", None),
        (b"", None),
    ],
)
def test_sniff_accepts_raster_images_only(data, want):
    assert (images.sniff(data) or (None,))[0] == want


@pytest.fixture
def bucket(aws, monkeypatch):
    monkeypatch.setenv("AUDIO_BUCKET", "qr-audio")
    s3 = boto3.client("s3")
    s3.create_bucket(Bucket="qr-audio", CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})
    return s3


def test_attach_stores_feed_picture_then_og_fallback_and_skips_the_rest(bucket, monkeypatch):
    pages = {
        "https://cdn.example/1.jpg": JPEG,
        "https://n.example/2": b'<meta property="og:image" content="https://cdn.example/2.webp">',
        "https://cdn.example/2.webp": WEBP,
        "https://n.example/3": b"<p>no picture</p>",
        "https://cdn.example/4.svg": b"<svg onload=alert(1)>",
    }

    def fetch(url, accept="*/*"):
        if url not in pages:
            raise TimeoutError(url)
        return pages[url]

    monkeypatch.setattr(collect, "fetch", fetch)
    cands = [{"url": "https://n.example/1", "image": "https://cdn.example/1.jpg"}, {"url": "https://n.example/2", "image": None},
             {"url": "https://n.example/3"}, {"url": "https://n.example/4", "image": "https://cdn.example/4.svg"},
             {"url": "https://n.example/5", "image": "https://cdn.example/gone.jpg"}]  # fmt: skip
    items = [{"url": c["url"]} for c in cands]
    assert images.attach(items, cands, "2026-11-27", bucket) == 2
    assert [it.get("image") for it in items] == [
        "images/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/2026-11-27/0.jpg",
        "images/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/2026-11-27/1.webp",
        None,
        None,
        None,
    ]
    obj = bucket.get_object(Bucket="qr-audio", Key="images/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/2026-11-27/1.webp")
    assert obj["ContentType"] == "image/webp" and obj["Body"].read() == WEBP


def test_attach_stops_when_the_budget_is_spent(bucket, monkeypatch):
    monkeypatch.setattr(collect, "fetch", lambda url, accept="*/*": JPEG)
    items = [{"url": "https://n.example/1"}]
    assert (
        images.attach(items, [{"url": "https://n.example/1", "image": "https://cdn.example/1.jpg"}], "d", bucket, budget=-1) == 0
    )
    assert "image" not in items[0]


def test_attach_never_raises_when_storage_fails(monkeypatch):
    monkeypatch.delenv("AUDIO_BUCKET", raising=False)
    monkeypatch.setattr(collect, "fetch", lambda url, accept="*/*": JPEG)
    items = [{"url": "https://n.example/1"}]
    assert images.attach(items, [{"url": "https://n.example/1", "image": "https://cdn.example/1.jpg"}], "d", object()) == 0
