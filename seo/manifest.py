"""
The installable identity of the site: name, colours and icons.

Built as a dictionary rather than rendered from a template, so the response is
valid JSON by construction and a stray newline in an admin field can never break
it.

Icons are the one awkward part. The repo ships only an SVG favicon, and a
manifest whose sole icon is an SVG installs on some phones and is quietly
refused by others. So the SVG is always listed — the manifest is valid and
useful from a fresh install — and staff can upload one square logo in Wagtail
Settings, from which the 192px and 512px PNGs every platform accepts are
rendered. No binary assets in the repo, no second source of truth for the logo.
"""

from __future__ import annotations

from django.templatetags.static import static

from . import settings as seo_settings
from .discovery import absolute, site_identity

# Sizes every platform looks for: the home-screen icon and the splash screen.
ICON_SPECS = (
    ("icon_192", 192),
    ("icon_512", 512),
)

CONTENT_TYPE = "application/manifest+json"


def _rendition_url(request, image, size: int):
    try:
        rendition = image.get_rendition(f"fill-{size}x{size}|format-png")
    except Exception:
        return None
    return absolute(request, rendition.url)


def icons(request) -> list[dict]:
    """
    The icon list: always the scalable favicon, plus any uploaded PNG sizes.

    ``purpose`` is "any maskable" on the uploaded square logos because they are
    square by instruction, so a platform may crop them to its own shape.
    """
    entries = [
        {
            "src": absolute(request, static("assets/favicon.svg")),
            "sizes": "any",
            "type": "image/svg+xml",
            "purpose": "any",
        }
    ]

    configured = seo_settings.get_seo_settings(request)
    if configured is None:
        return entries

    for field_name, size in ICON_SPECS:
        image = getattr(configured, field_name, None)
        if image is None:
            continue
        url = _rendition_url(request, image, size)
        if url:
            entries.append(
                {
                    "src": url,
                    "sizes": f"{size}x{size}",
                    "type": "image/png",
                    "purpose": "any maskable",
                }
            )
    return entries


def build_manifest(request) -> dict:
    """The web app manifest for this site, ready to serialise."""
    identity = site_identity(request)
    return {
        "id": "/",
        "name": identity.name,
        "short_name": identity.short_name,
        "description": identity.description,
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait-primary",
        "lang": "en",
        "dir": "ltr",
        "background_color": identity.background_color,
        "theme_color": identity.theme_color,
        "icons": icons(request),
    }
