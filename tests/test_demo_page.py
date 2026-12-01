"""The public talk deck (specs/025-demo-site) carries only what the audience saw: no notes, presenter tools or private values."""

import re
from pathlib import Path

PAGE = (Path(__file__).parent.parent / "demo" / "index.html").read_text()


def test_no_presenter_parts():
    for leak in ('class="notes"', "<aside", "openSpeaker", "qr-speaker", "data-min=", 'id="black"'):
        assert leak not in PAGE, leak


def test_no_private_values():
    assert "356926350661" not in PAGE  # the AWS account id
    # Base64 images make random matches likely only for long digit runs, so search the text outside data URIs.
    text = re.sub(r"data:[^\"')]+", "", PAGE)
    assert not re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", text), "email address"
    assert not re.search(r"AKIA[0-9A-Z]{16}|lambda-url|cloudfront\.net", text)


def test_previous_next_only():
    assert 'aria-label="Previous slide"' in PAGE and 'aria-label="Next slide"' in PAGE
