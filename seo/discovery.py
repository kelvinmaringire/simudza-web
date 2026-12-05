"""
What the site calls itself, and which of its paths crawlers should leave alone.

Every discovery file needs the same handful of facts: the site's name and
description, a full URL for a site path, and the list of paths that exist for
people who are signed in rather than for search engines. They live here so
robots.txt, llms.txt, security.txt, manifest.json and the page metadata all
answer those questions the same way, and so adding a private URL family is one
edit rather than five.

Absolute URLs are built from the request, like the marketplace's structured data
already does. The project has no ``django.contrib.sites`` and no canonical-domain
setting, and it does not need one: behind Traefik ``SECURE_PROXY_SSL_HEADER``
makes ``request.scheme`` https, while development stays on http, which is correct
for development.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings as django_settings
from django.utils import timezone

from . import settings as seo_settings

# Paths that exist for signed-in people, for forms, or for HTMX fragments. None
# of them is a page a search engine should hold. Order is only for readability.
DISALLOWED_PATHS = (
    # Staff and owner surfaces
    "/admin/",
    "/accounts/",
    "/documents/",
    # Forms and side effects
    "/businesses/submit/",
    "/directory/request/",
    "/reviews/report/",
    # Buying: carts, checkout and someone else's orders
    "/marketplace/cart/",
    "/marketplace/checkout/",
    "/marketplace/orders/",
    # HTMX fragments: listing rows without a surrounding page
    "/businesses/results/",
    "/directory/results/",
    "/marketplace/results/",
    # Wagtail page search, which only covers the handful of CMS pages
    "/search/",
)

# Legacy product URLs that bump a view counter and then redirect to the real
# product page. Separate from the list above because it needs a wildcard.
DISALLOWED_PATTERNS = ("/directory/*/",)

# security.txt must carry an expiry in the future, so it is computed rather than
# stored: a date typed into the admin a year ago would quietly invalidate the file.
SECURITY_TXT_VALID_DAYS = 365


@dataclass(frozen=True)
class SiteIdentity:
    """How the site names and describes itself across the discovery files."""

    name: str
    short_name: str
    description: str
    theme_color: str
    background_color: str


def absolute(request, path: str) -> str:
    """One rule for turning a site path into a full URL."""
    return request.build_absolute_uri(path)


def wagtail_site_name(request=None) -> str:
    """The Wagtail site's own name, falling back to the project setting."""
    try:
        from wagtail.models import Site

        site = Site.find_for_request(request) if request is not None else None
        if site is None:
            site = Site.objects.filter(is_default_site=True).first()
        if site is not None and site.site_name:
            return site.site_name
    except Exception:
        pass
    return getattr(django_settings, "WAGTAIL_SITE_NAME", "") or "Simudza"


def site_identity(request=None) -> SiteIdentity:
    """
    Name, description and colours, preferring what staff set in Wagtail Settings
    and falling back to the site record so every file still reads sensibly on a
    fresh install.
    """
    configured = seo_settings.get_seo_settings(request)
    fallback_name = wagtail_site_name(request)

    name = ((configured.site_name if configured else "") or fallback_name).strip()
    short_name = ((configured.short_name if configured else "") or name).strip()
    description = (configured.site_description if configured else "").strip()
    if not description:
        description = (
            "A registry of Zimbabwean businesses and the products they make, "
            "grow and package."
        )

    return SiteIdentity(
        name=name,
        short_name=short_name[:24],
        description=description,
        theme_color=seo_settings.theme_color(request),
        background_color=seo_settings.background_color(request),
    )


def security_txt_expires(now=None):
    """
    When the published security contact should be reviewed: midnight, a year out.

    Rounded to the start of the day so the file's bytes only change once a day
    and caches are not churned by the second.
    """
    moment = (now or timezone.now()) + timedelta(days=SECURITY_TXT_VALID_DAYS)
    return moment.replace(hour=0, minute=0, second=0, microsecond=0)
