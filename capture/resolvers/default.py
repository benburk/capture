"""Plain pages, archive.today snapshots, and path-identity platforms."""

import re
from pathlib import Path
from urllib.parse import urlparse

from capture.resolvers import base
from capture.resolvers.base import Resolution
from capture.resolvers.pdf import pdf_resolution

ARCHIVE_HOSTS = {"archive.is", "archive.ph", "archive.today", "archive.md"}

# Platforms hosting many authors under one domain, with the author or
# publication as the first path segment: fold it into the folder name
# the way youtube does with @handles.
PATH_IDENTITY_HOSTS = {"medium.com", "buttondown.com"}


def resolve_default(url: str) -> Resolution:
    """Plain pages, plus archive.today snapshots resolved to their
    original identity. Archive.today challenges browsers with a
    captcha, so the plain fetch is the best artifact we can get there."""
    try:
        html = base.fetch_html(url)
    except base.FetchError as error:
        if not error.refused:
            raise  # 404s and server errors stay fatal (miraheze)
        # Sites that refuse plain clients may serve real browsers
        # (quarter--mile.com 429s curl): let the browser supply
        # everything, including metadata.
        return Resolution(source=url, content=url)
    if html.startswith("%PDF-"):
        # The URL serves a PDF without saying so in its path.
        if resolution := pdf_resolution(url):
            return resolution
    source = original_url(url, html)
    return Resolution(
        source=source,
        content=url,
        domain=path_identity_domain(source),
        html=html,
        archive=url if source != url else None,
        use_browser=source == url,
    )


def resolve_local_html(path: Path, origin: str | None = None) -> Resolution:
    """Ingest a page the user saved with SingleFile from their own
    browser, for pages that only a person gets through: archive.is
    serves every automated client a captcha. The saved page names the
    URL it came from; an archive.today snapshot's canonical link names
    both the snapshot and the original, which becomes the identity
    unless origin says otherwise."""
    html = path.read_text()
    archived = re.search(
        r'rel="canonical" href="(https?://archive\.\w+/[^"/]+/(https?://[^"]+))"', html
    )
    saved = re.search(r"<!--\s*Page saved with SingleFile\s+url: (\S+)", html)
    snapshot = archived.group(1) if archived else None
    if snapshot:
        # archive.today stamps each page it serves with the viewer's
        # user agent and public IP address, which is no part of the page.
        html = re.sub(
            r"<!--\s*[0-9a-f]{32}\s[^<>]*?\d{1,3}(?:\.\d{1,3}){3}\s*-->",
            "",
            html,
            count=1,
        )
        # Its header describes the snapshot, not the page: its dates are
        # the archiving day (a WSJ snapshot filed under 2023-08-19) and
        # its og/twitter titles are cut at 80 characters with an
        # ellipsis. Drop them so the article's own date and title win.
        html = re.sub(
            r'<meta [^>]*itemprop="date(?:Created|Modified)"[^>]*>'
            r'|<time itemprop="pubdate"[^>]*>'
            r'|<meta property="(?:og|twitter|article):[^"]*"[^>]*>',
            "",
            html,
        )
    page = archived.group(2) if archived else saved.group(1) if saved else ""
    source = origin or page
    return Resolution(
        source=source,
        content=str(path),
        domain=path_identity_domain(source) if source else "html",
        html=html,
        archive=snapshot,
        use_browser=False,
        browser_archive=True,
    )


def original_url(url: str, html: str) -> str:
    """The archived page's source URL, for archive.today snapshots."""
    if urlparse(url).netloc.removeprefix("www.") not in ARCHIVE_HOSTS:
        return url
    match = re.search(
        r'rel="canonical" href="https?://archive\.\w+/[^"/]+/(https?://[^"]+)"', html
    )
    return match.group(1) if match else url


def path_identity_domain(url: str) -> str | None:
    parsed = urlparse(url)
    host = parsed.netloc.removeprefix("www.")
    segments = [s for s in parsed.path.split("/") if s]
    if host in PATH_IDENTITY_HOSTS and len(segments) >= 2:
        return f"{host} - {segments[0]}"
    return None
