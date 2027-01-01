import pytest

from radar.core.normalizer import extract_repo, normalize_repo, strip_html
from radar.sources.v2ex import parse_atom


@pytest.mark.parametrize(
    ("text", "url", "expected"),
    [
        ("看看 https://github.com/astral-sh/uv 这个工具", "", "astral-sh/uv"),
        ("推荐 openai/codex 这个开源项目", "", "openai/codex"),
        ("路径 /usr/local/bin/python 和 node_modules/foo/bar", "", None),
        ("见 https://www.v2ex.com/t/1269213", "", None),
        ("README.md 与 index.html 不是仓库", "", None),
    ],
)
def test_extract_repo(text, url, expected):
    got, _ = extract_repo(text, url)
    assert got == expected


def test_normalize_repo_strips_git_suffix():
    assert normalize_repo("Astral-Sh", "uv.git") == "Astral-Sh/uv"
    assert normalize_repo("usr", "bin") is None


def test_strip_html():
    assert strip_html("<p>Hello <b>world</b> &amp; friends</p>") == "Hello world & friends"


def test_parse_atom_uses_safe_parser():
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry><title>开源工具 X</title>
      <link href="https://www.v2ex.com/t/1" />
      <id>tag:v2ex,2027-01-01:/t/1</id>
      <published>2027-01-01T00:00:00Z</published>
      <content>https://github.com/astral-sh/uv</content></entry>
    </feed>"""
    items = parse_atom(xml)
    assert len(items) == 1
    assert items[0].repo == "astral-sh/uv"
    assert items[0].source == "v2ex"


def test_parse_atom_rejects_doctype():
    xml = """<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>
    <feed xmlns="http://www.w3.org/2005/Atom"><entry><title>&xxe;</title></entry></feed>"""
    from defusedxml.common import EntitiesForbidden

    with pytest.raises(EntitiesForbidden):
        parse_atom(xml)
