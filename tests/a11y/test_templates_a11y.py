"""Template-level WCAG 2.2 AA accessibility and CSP compliance tests."""

from html.parser import HTMLParser

import pytest
from httpx import AsyncClient


class _A11yHTMLInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.html_lang: str | None = None
        self.h1_count = 0
        self.landmarks: set[str] = set()
        self.skip_link_found = False
        self.label_fors: set[str] = set()
        self.control_ids: list[str] = []
        self.imgs_missing_alt: int = 0
        self.inline_scripts: int = 0
        self.aria_live_count: int = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if tag == "html":
            self.html_lang = attr_map.get("lang")
        elif tag == "h1":
            self.h1_count += 1
        elif tag in ("header", "nav", "main", "footer"):
            self.landmarks.add(tag)
        elif tag == "a" and attr_map.get("href") == "#main-content":
            self.skip_link_found = True
        elif tag == "label":
            for_val = attr_map.get("for")
            if for_val:
                self.label_fors.add(for_val)
        elif tag in ("input", "select", "textarea"):
            if attr_map.get("type") != "hidden":
                cid = attr_map.get("id") or ""
                self.control_ids.append(cid)
        elif tag == "img":
            if "alt" not in attr_map:
                self.imgs_missing_alt += 1
        elif tag == "script" and not attr_map.get("src"):
            self.inline_scripts += 1

        if "aria-live" in attr_map:
            self.aria_live_count += 1


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/report/new",
        "/dashboard",
        "/matches/sample-match-id",
        "/notifications",
    ],
)
async def test_page_meets_structural_a11y_and_csp(client: AsyncClient, path: str) -> None:
    resp = await client.get(path)
    assert resp.status_code == 200

    inspector = _A11yHTMLInspector()
    inspector.feed(resp.text)

    assert inspector.html_lang == "en"
    assert inspector.skip_link_found is True
    assert inspector.landmarks == {"header", "nav", "main", "footer"}
    assert inspector.h1_count == 1
    assert inspector.imgs_missing_alt == 0
    assert inspector.inline_scripts == 0
    assert inspector.aria_live_count >= 1

    for cid in inspector.control_ids:
        assert cid, f"Form control missing id on {path}"
        assert cid in inspector.label_fors, f"Form control '{cid}' missing <label for> on {path}"
