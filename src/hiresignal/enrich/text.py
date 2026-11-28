"""HTML -> clean text. Job descriptions arrive as (sometimes double-escaped) HTML."""

from __future__ import annotations

import html
import re

from selectolax.lexbor import LexborHTMLParser as HTMLParser

_WS = re.compile(r"[ \t ]+")
_NL = re.compile(r"\n{3,}")
_BLOCK_TAGS = ("p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "ul", "ol")


def html_to_text(raw: str | None) -> str:
    if not raw:
        return ""
    s = raw
    # Greenhouse double-escapes (&lt;p&gt;); unescape until stable (max 3 rounds).
    for _ in range(3):
        un = html.unescape(s)
        if un == s:
            break
        s = un
    if "<" not in s:
        return _tidy(s)
    tree = HTMLParser(s)
    for tag in ("script", "style"):
        for node in tree.css(tag):
            node.decompose()
    # Insert newlines around block elements so bullets don't glue together.
    for tag in _BLOCK_TAGS:
        for node in tree.css(tag):
            if tag == "li":
                node.insert_before("\n• ")
            else:
                node.insert_before("\n")
            node.insert_after("\n")
    text = tree.body.text(separator="") if tree.body else tree.text(separator="")
    return _tidy(text)


def _tidy(text: str) -> str:
    text = html.unescape(text)
    lines = [_WS.sub(" ", ln).strip() for ln in text.splitlines()]
    text = "\n".join(lines)
    return _NL.sub("\n\n", text).strip()
