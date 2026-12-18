"""Sanitize HTML produced from operator-authored Markdown.

``markdown2`` passes raw HTML through. Terms are public on ``GET /api/init``,
so the rendered fragment keeps a small set of formatting tags and drops
scripts, event handlers, and non-http links.
"""

import html
from html.parser import HTMLParser


_ALLOWED_TAGS = frozenset({
    'p', 'br', 'strong', 'em', 'ul', 'ol', 'li',
    'h1', 'h2', 'h3', 'h4', 'a', 'code', 'pre', 'blockquote', 'hr',
})
_SKIP_TAGS = frozenset({
    'script', 'style', 'iframe', 'object', 'embed', 'svg', 'math', 'form',
})
_ALLOWED_ATTRS = {
    'a': frozenset({'href', 'title'}),
}


def _safe_href(value):
    text = (value or '').strip()
    lowered = text.lower()
    if lowered.startswith(('https://', 'http://', 'mailto:')):
        return text
    if text.startswith('#') and ' ' not in text and 'javascript:' not in lowered:
        return text
    return None


class _Sanitizer(HTMLParser):
    """Rebuild a fragment, escaping text and dropping disallowed markup."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth or tag not in _ALLOWED_TAGS:
            return
        rendered = []
        allowed = _ALLOWED_ATTRS.get(tag, frozenset())
        for name, value in attrs:
            if not name:
                continue
            name = name.lower()
            if name.startswith('on') or name not in allowed:
                continue
            if name == 'href':
                href = _safe_href(value)
                if href is None:
                    continue
                value = href
            rendered.append(f'{name}="{html.escape(value or "", quote=True)}"')
        attr_text = (' ' + ' '.join(rendered)) if rendered else ''
        self.parts.append(f'<{tag}{attr_text}>')

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in _SKIP_TAGS:
            if self._skip_depth:
                self._skip_depth -= 1
            return
        if self._skip_depth or tag not in _ALLOWED_TAGS:
            return
        self.parts.append(f'</{tag}>')

    def handle_data(self, data):
        if self._skip_depth:
            return
        self.parts.append(html.escape(data))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)


def sanitize_html(value):
    """Return ``value`` with only the allowed tags and safe link hrefs."""
    parser = _Sanitizer()
    parser.feed(value or '')
    parser.close()
    return ''.join(parser.parts)
