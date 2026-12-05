"""
Site-wide metadata every page's ``<head>`` needs.

Deliberately named ``default_page_meta`` rather than ``page_meta``: Django pushes
context-processor output *above* a view's own context, so a processor publishing
``page_meta`` would silently override every view that builds its own. The head
partial falls back to this default instead.
"""

from . import settings as seo_settings
from .discovery import site_identity
from .meta import default_meta


def page_meta(request):
    identity = site_identity(request)
    return {
        "default_page_meta": default_meta(request),
        "seo_site_name": identity.name,
        "seo_theme_color": identity.theme_color,
        "seo_twitter_site": seo_settings.twitter_site(request),
    }
