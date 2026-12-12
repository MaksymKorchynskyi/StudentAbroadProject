import re

from django import template
from django.utils.html import conditional_escape
from django.utils.safestring import mark_safe

register = template.Library()


@register.filter(needs_autoescape=True)
def highlight(text, query, autoescape=True):
    """Escape ``text`` and wrap every case-insensitive match of ``query`` in <mark>.

    The result is safe HTML: all user text is escaped, only our own <mark> tags
    are raw. Use ``|force_escape`` after it when the result goes into an HTML
    attribute that the language switcher later puts back with innerHTML
    (``data-i18n-html``).
    """
    escape = conditional_escape if autoescape else (lambda value: value)
    text = "" if text is None else str(text)
    query = "" if query is None else str(query).strip()
    if not query:
        return mark_safe(escape(text))
    parts, last = [], 0
    for match in re.finditer(re.escape(query), text, flags=re.IGNORECASE):
        parts.append(escape(text[last:match.start()]))
        parts.append(f'<mark class="search-highlight">{escape(match.group(0))}</mark>')
        last = match.end()
    parts.append(escape(text[last:]))
    return mark_safe("".join(parts))


@register.filter
def uk_plural(number, forms):
    """Ukrainian plural form: ``{{ n|uk_plural:"програму,програми,програм" }}``."""
    one, few, many = forms.split(",")
    n = abs(int(number))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many
