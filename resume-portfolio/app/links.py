"""Safe link classification shared by the HTML preview and the PDF export."""
import re
from urllib.parse import urlparse
from markupsafe import Markup, escape
EMAIL = re.compile(r"^[^@\s<>\"'()]+@[^@\s<>\"'()]+\.[A-Za-z]{2,}$")
HOST = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}(?::\d{1,5})?(?:[/?#]\S*)?$", re.I)
PHONE = re.compile(r"^\+?[\d\s().-]{5,25}$")
FREE_URL = re.compile(r"https?://[^\s<>\"]+", re.I)
def link_uri(value, slot=None):
    """Return a safe mailto:, tel: or http(s) URI for value, or None.
    slot: 'email' (mailto only), 'phone' (tel only), 'link' (email or URL), 'url' (http/https only), 'location' (never), None (any)."""
    s = (value or "").strip()
    if not s or len(s) > 2000 or slot == "location": return None
    if slot in (None, "email", "link"):
        addr = s[7:] if s.lower().startswith("mailto:") else s
        if EMAIL.match(addr): return "mailto:" + addr
    if slot == "email": return None
    if slot in (None, "phone") and PHONE.match(s):
        digits = re.sub(r"\D", "", s)
        if 5 <= len(digits) <= 15: return "tel:" + ("+" if s.startswith("+") else "") + digits
    if slot == "phone": return None
    if re.match(r"^https?://", s, re.I):
        p = urlparse(s)
        return s if p.hostname and not re.search(r"[\s\x00-\x1f]", s) else None
    if HOST.match(s): return "https://" + s
    return None
def split_urls(text):
    """Yield (chunk, uri) pairs; uri is None for plain text. Only http(s) URLs inside free text are linked."""
    text, pos = text or "", 0
    for m in FREE_URL.finditer(text):
        url = m.group(0).rstrip(".,;:!?)]}'")
        uri = link_uri(url)
        if not uri or not uri.lower().startswith("http"): continue
        if m.start() > pos: yield text[pos:m.start()], None
        yield url, uri; pos = m.start() + len(url)
    if pos < len(text): yield text[pos:], None
def linkify(text):
    """Jinja filter: escape text and turn http(s) URLs into anchors."""
    out = []
    for chunk, uri in split_urls(text):
        out.append(f'<a href="{escape(uri)}" target="_blank" rel="noopener noreferrer">{escape(chunk)}</a>' if uri else str(escape(chunk)))
    return Markup("".join(out))
