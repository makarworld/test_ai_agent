"""
Page Content Extractor - extracts structured page content via aria_snapshot.

Strategy:
1. Try to extract just the <main> content area (skips header/nav/footer noise)
2. Fall back to <body> with noise cleanup if no <main> found
3. Truncate to 16000 chars (safe for Claude's context window)
"""

from playwright.sync_api import Page
from agent.logger import log_snapshot


def extract_page_content(page: Page, max_chars: int = 16000) -> str:
    """
    Extract structured page content using aria accessibility snapshot.
    Returns a compact representation of interactive elements + text on the page.

    Tries <main> element first for cleaner output, falls back to <body>.
    """
    try:
        url = page.url
        title = page.title()
    except Exception:
        url = "unknown"
        title = "unknown"

    # Try to extract just the main content area (skips header/nav/footer)
    main_snapshot = _try_main_content(page)

    if main_snapshot:
        snapshot = main_snapshot
        content_note = "(main content area)"
    else:
        # Fallback: full body with noise cleanup
        try:
            snapshot = page.locator("body").aria_snapshot()
            snapshot = _clean_snapshot(snapshot)
        except Exception as e:
            # Last resort: plain text content
            try:
                text = page.inner_text("body")
                snapshot = _truncate(text, max_chars)
            except Exception:
                snapshot = f"[Error extracting page content: {e}]"
        content_note = "(full page)"

    # Log the FULL snapshot before truncation (for debugging)
    log_snapshot(url, title, snapshot)

    # Truncate if too long
    snapshot = _truncate(snapshot, max_chars)

    return f"URL: {url}\nTitle: {title}\n\nPage content {content_note}:\n{snapshot}"


def _try_main_content(page: Page) -> str | None:
    """
    Try to extract the main content area using standard HTML5/ARIA landmarks.
    This skips header, navigation, footer, and sidebar noise.

    Uses only standard web selectors (no site-specific hardcoded selectors).
    """
    selectors = [
        "main",
        "[role='main']",
        "#main-content",
        "#content",
    ]
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if locator.is_visible(timeout=500):
                snapshot = locator.aria_snapshot()
                if len(snapshot) > 100:
                    return snapshot
        except Exception:
            continue
    return None


def _clean_snapshot(snapshot: str) -> str:
    """
    Remove common noise lines from aria snapshot (cookie banners, empty containers).
    Uses only generic ARIA patterns, not site-specific selectors.
    """
    lines = snapshot.split("\n")
    cleaned = []
    skip_patterns = ["banner", "cookies", "cookie"]
    for line in lines:
        stripped = line.strip()
        # Skip empty lines and bare list markers
        if stripped in ("", "-"):
            continue
        # Skip cookie/banner related lines
        if any(p in stripped.lower() for p in skip_patterns):
            continue
        cleaned.append(line)
    return "\n".join(cleaned)


def _truncate(text: str, max_chars: int) -> str:
    """Truncate text to max_chars, adding a note if truncated."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n\n... [content truncated due to length]"
