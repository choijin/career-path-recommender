"""Shared text, HTML, and URL normalization helpers for source records."""

from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit


class _DescriptionParser(HTMLParser):
    """Keep readable text and section breaks, discarding executable markup."""

    block_tags = {
        "br",
        "div",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "li",
        "p",
        "section",
        "table",
        "tr",
        "ul",
        "ol",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text_parts: list[str] = []
        self.ignored_tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self.ignored_tags.append(tag)
        elif not self.ignored_tags and tag in self.block_tags:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.ignored_tags:
            self.ignored_tags.remove(tag)
        elif not self.ignored_tags and tag in self.block_tags:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.ignored_tags:
            self.text_parts.append(data)


def normalize_html(value: str) -> str:
    """Decode Greenhouse's escaped HTML and retain plain-text paragraphs."""
    # Greenhouse can return HTML entities encoded a second time in JSON content.
    decoded_text = unescape(unescape(value))
    parser = _DescriptionParser()
    parser.feed(decoded_text)
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.text_parts).splitlines())
    return "\n".join(line for line in lines if line)


def normalize_url(value: str) -> str:
    """Accept ordinary source links without credentials or unsafe schemes."""
    if any(character.isspace() or ord(character) < 32 for character in value):
        raise ValueError("Source URL contains whitespace or control characters")
    parsed_url = urlsplit(value)
    if (
        parsed_url.scheme.lower() not in {"http", "https"}
        or not parsed_url.hostname
        or parsed_url.username is not None
        or parsed_url.password is not None
    ):
        raise ValueError("Source URL must be an HTTP(S) link without credentials")
    # Accessing port also rejects malformed or out-of-range port numbers.
    _ = parsed_url.port
    return urlunsplit(
        (
            parsed_url.scheme.lower(),
            parsed_url.netloc.lower(),
            parsed_url.path,
            parsed_url.query,
            "",
        )
    )


def normalize_plain_text(value: str) -> str:
    """Clean whitespace while preserving paragraph boundaries and literal characters."""
    return "\n".join(" ".join(line.split()) for line in value.splitlines() if line.strip())
