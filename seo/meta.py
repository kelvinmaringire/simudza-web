"""
What a page says about itself to search engines and link previews.

Wagtail gives its own pages ``seo_title`` and ``search_description``, but most of
Simudza is plain Django views over registry records — a company page, a product
page, the three listing pages — and those have no ``page`` object at all, so they
were shipping no description, no canonical URL and no link preview.

The fix keeps the rule in Python. A view builds a ``PageMeta`` from the record it
is already showing, using the model properties that exist for exactly this
purpose (``description_text``, documented as "for metadata, exports and checks"),
and the shared head partial renders it. Templates choose nothing.

Canonical URLs matter here more than usual. Both listing pages and detail pages
accept query strings — ``?q=``, ``?category=``, ``?sort=``, ``?page=``,
``?variant=`` — which multiply one page into hundreds of near-identical URLs. A
canonical built from the record's own path collapses them again.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from . import settings as seo_settings
from .discovery import absolute, site_identity

# Open Graph wants a large preview. ``max-`` rather than ``fill-`` so a tall
# product shot or a square logo is scaled, never cropped to something odd.
SOCIAL_RENDITION = "max-1200x630"

SUMMARY_CHARS = 300


@dataclass(frozen=True)
class PageMeta:
    """One page's title, description, preview image and canonical URL."""

    title: str = ""
    description: str = ""
    image_url: str = ""
    canonical: str = ""
    og_type: str = "website"

    def with_canonical(self, canonical: str) -> "PageMeta":
        return replace(self, canonical=canonical)


def _trim(text: str, limit: int = SUMMARY_CHARS) -> str:
    from django.utils.text import Truncator

    return Truncator(" ".join((text or "").split())).chars(limit)


def _image_url(request, image) -> str:
    if image is None:
        return ""
    try:
        return absolute(request, image.get_rendition(SOCIAL_RENDITION).url)
    except Exception:
        return ""


def default_social_image(request) -> str:
    configured = seo_settings.get_seo_settings(request)
    return _image_url(request, getattr(configured, "social_image", None))


def default_meta(request) -> PageMeta:
    """
    Metadata for any page that sets none of its own.

    The canonical is the current path without its query string, which is what
    makes filter and pagination URLs collapse onto the page they vary.
    """
    identity = site_identity(request)
    return PageMeta(
        title=identity.name,
        description=identity.description,
        image_url=default_social_image(request),
        canonical=absolute(request, request.path),
        og_type="website",
    )


def listing_meta(request, *, title: str, description: str) -> PageMeta:
    """A listing page: its own title and blurb, canonical free of filters."""
    return PageMeta(
        title=title,
        description=_trim(description),
        image_url=default_social_image(request),
        canonical=absolute(request, request.path),
        og_type="website",
    )


def business_meta(business, request) -> PageMeta:
    """A company page, described by the registry's own record of it."""
    from home.models import verification_levels_visible

    facts = [business.get_business_type_display()]
    if business.town_or_city:
        facts.append(f"based in {business.town_or_city}")
    if verification_levels_visible(request):
        facts.append(business.level_meta.label)
    fallback = f"{business.name} — {', '.join(facts)}, on {site_identity(request).name}."

    return PageMeta(
        title=business.name,
        description=_trim(business.description_text) or fallback,
        image_url=_image_url(request, business.logo)
        or default_social_image(request),
        canonical=absolute(request, business.get_absolute_url()),
        og_type="website",
    )


def _product_description(product, request) -> str:
    text = _trim(product.short_description or product.description_text)
    if text:
        return text
    maker = product.business.name if product.business_id else None
    if maker:
        return f"{product.name}, made by {maker}. Listed on {site_identity(request).name}."
    return f"{product.name} on {site_identity(request).name}."


def product_meta(product, request) -> PageMeta:
    """The directory product page — the canonical home of a product."""
    return PageMeta(
        title=product.name,
        description=_product_description(product, request),
        image_url=_image_url(request, product.image)
        or default_social_image(request),
        canonical=absolute(request, product.get_absolute_url()),
        og_type="product",
    )


def marketplace_product_meta(product, request) -> PageMeta:
    """
    The shop page for a product.

    It canonicalises to itself, not to the directory page: the two carry
    different content (prices, variants, stock, add-to-cart) and both are worth
    holding. What the canonical does here is strip ``?variant=``.
    """
    return product_meta(product, request).with_canonical(
        absolute(request, product.get_marketplace_url())
    )
