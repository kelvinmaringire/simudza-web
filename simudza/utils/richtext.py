"""Convert between rich text (stored as HTML) and plain text.

Rich text fields hold HTML, but several surfaces need the words on their own:
structured data and meta descriptions, CSV exports, data-quality checks, and
the public textareas owners type into. Both directions live here so every
surface converts the same way.
"""

import html
import re

from django.utils.html import escape, strip_tags

# A paragraph-level block ends a paragraph; a line break or list item ends a line.
_PARAGRAPH_END = re.compile(r"</(?:p|div|h[1-6]|blockquote)>", re.IGNORECASE)
_LINE_END = re.compile(r"</(?:li|tr)>|<br\s*/?>", re.IGNORECASE)
_MARKUP = re.compile(
    r"<(?:p|div|ul|ol|li|h[1-6]|blockquote|br|b|i|em|strong|a|embed|hr)\b",
    re.IGNORECASE,
)
_PARAGRAPH_SPLIT = re.compile(r"\n\s*\n")
_EXTRA_BLANK_LINES = re.compile(r"\n{3,}")


def looks_like_richtext(value):
    """True when the value already carries markup, so it must not be escaped."""
    return bool(value) and bool(_MARKUP.search(value))


def richtext_to_text(value):
    """The words of a rich text value, one block per line."""
    if not value:
        return ""
    text = _PARAGRAPH_END.sub("\n\n", value.replace("\r", ""))
    text = html.unescape(strip_tags(_LINE_END.sub("\n", text)))
    text = "\n".join(line.strip() for line in text.splitlines())
    return _EXTRA_BLANK_LINES.sub("\n\n", text).strip()


def text_to_richtext(value):
    """Wrap plain text (a textarea, an import) as rich text paragraphs."""
    if not value or not value.strip():
        return ""
    value = value.replace("\rn", "\n").replace("\r", "\n")
    if looks_like_richtext(value):
        return value.strip()
    paragraphs = []
    for block in _PARAGRAPH_SPLIT.split(value.strip()):
        block = escape(block.strip()).replace("\n", "<br/>")
        if block:
            paragraphs.append(f"<p>{block}</p>")
    return "".join(paragraphs)
