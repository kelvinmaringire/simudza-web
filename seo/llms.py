"""
The registry described for an AI assistant reading it cold.

``llms.txt`` is an orientation: what Simudza is, what each section holds, what a
verification level means, and where the machine-readable indexes are.
``llms-full.txt`` adds the listings themselves, so an assistant can answer "which
Zimbabwean company makes X" without crawling thousands of pages.

Both read the registry through ``visible_in_search()`` — the same rule as the
public listings — and both respect the site-wide switches in Simudza settings. If
staff have hidden verification levels or product types from the public site, this
file does not publish them either; one switch, every surface.

The full file is capped. A registry that outgrows the caps is better served by
``sitemap.xml``, which the truncation note points at, than by a response that
grows without limit. The rendered text is cached in Django's default local-memory
cache (per process, as ``simudza/utils/throttle.py`` already notes) because a
crawler may fetch it repeatedly and it costs a few thousand rows to build.
"""

from __future__ import annotations

from django.core.cache import cache
from django.urls import reverse
from django.utils.text import Truncator

from businesses.verification.levels import HIDE_AFTER_DAYS, level_legend

from .discovery import absolute, site_identity

# Caps on the full listing. Passed as arguments so tests can exercise truncation
# without creating thousands of rows.
MAX_BUSINESSES = 1000
MAX_PRODUCTS = 2000

# How much of a listing's own description to quote per entry.
SUMMARY_CHARS = 200

CACHE_SECONDS = 3600
CACHE_VERSION = "v1"


def _switches():
    from home.models import product_types_visible, verification_levels_visible

    return verification_levels_visible(), product_types_visible()


def _counts():
    from businesses.models import Business
    from products.models import Product

    return (
        Business.objects.visible_in_search().exclude(slug="").count(),
        Product.objects.visible_in_search().count(),
    )


def _summary(text: str) -> str:
    return Truncator(" ".join((text or "").split())).chars(SUMMARY_CHARS)


def _entry(name: str, url: str, facts: list[str], summary: str) -> str:
    """One llms.txt list item: a link, then what we know about it."""
    notes = ". ".join([fact for fact in facts if fact])
    if summary:
        notes = f"{notes}. {summary}" if notes else summary
    return f"- [{name}]({url}): {notes}" if notes else f"- [{name}]({url})"


def _header(request) -> list[str]:
    identity = site_identity(request)
    businesses, products = _counts()
    return [
        f"# {identity.name}",
        "",
        f"> {identity.description}",
        "",
        (
            f"{identity.name} is a registry first and a website second: "
            f"{businesses} companies and {products} products are listed and "
            "browsable right now. Listings are re-confirmed by their owners or "
            f"by staff; one that goes {HIDE_AFTER_DAYS} days without "
            "re-confirmation, or whose company stops trading, drops out of the "
            "directory and out of these files."
        ),
        "",
    ]


def _browse_section(request, show_product_types: bool) -> list[str]:
    lines = [
        "## Browse",
        "",
        _entry(
            "Company directory",
            absolute(request, reverse("businesses:index")),
            ["Every listed company, filterable by type and verification level"],
            "",
        ),
        _entry(
            "Product directory",
            absolute(request, reverse("directory:index")),
            ["Every listed product, filterable by category and origin"],
            "",
        ),
    ]

    from marketplace.availability import is_marketplace_enabled

    if is_marketplace_enabled():
        lines.append(
            _entry(
                "Marketplace",
                absolute(request, reverse("marketplace:index")),
                ["The products that can be bought on the site right now"],
                "",
            )
        )

    if show_product_types:
        classification_url = _classification_url(request)
        if classification_url:
            lines.append(
                _entry(
                    "How products are classified",
                    classification_url,
                    [
                        "What Made in Zimbabwe, Grown in Zimbabwe and Packaged "
                        "in Zimbabwe mean here"
                    ],
                    "",
                )
            )

    lines.append("")
    return lines


def _classification_url(request):
    """
    The classification page's URL, built from the request like every other URL
    here. Not ``get_full_url()``: that prefixes the Wagtail Site row's own
    hostname, which this project never updated from ``localhost``.
    """
    try:
        from products.models import ProductClassificationPage

        page = ProductClassificationPage.objects.live().public().first()
        if page is None:
            return None
        path = page.get_url_parts()[2]
        return absolute(request, path) if path else None
    except Exception:
        return None


def _levels_section() -> list[str]:
    lines = ["## What verification levels mean", ""]
    for meta in level_legend():
        lines.append(f"- **{meta.label}**: {meta.description}")
    lines.append("")
    return lines


def _index_section(request, *, include_full: bool) -> list[str]:
    lines = ["## Machine-readable indexes", ""]
    if include_full:
        lines.append(
            _entry(
                "Full registry listing",
                absolute(request, reverse("seo:llms_full")),
                ["Every listed company and product with its URL"],
                "",
            )
        )
    lines.append(
        _entry(
            "Sitemap index",
            absolute(request, reverse("seo:sitemap_index")),
            ["Every indexable URL, split by section"],
            "",
        )
    )
    lines.append("")
    return lines


def build_llms_txt(request) -> str:
    """The short guide: what the registry is and where to look."""
    show_levels, show_product_types = _switches()

    lines = _header(request)
    lines += _browse_section(request, show_product_types)
    if show_levels:
        lines += _levels_section()
    lines += _index_section(request, include_full=True)
    return "\n".join(lines).rstrip() + "\n"


def _business_lines(request, *, show_levels: bool, limit: int) -> list[str]:
    from businesses.models import Business

    queryset = (
        Business.objects.visible_in_search()
        .exclude(slug="")
        .select_related("logo")
        .order_by("name")
    )
    total = queryset.count()

    lines = ["## Companies", ""]
    for business in queryset[:limit]:
        facts = [business.get_business_type_display()]
        if business.town_or_city:
            facts.append(business.town_or_city)
        if show_levels:
            facts.append(business.level_meta.label)
        lines.append(
            _entry(
                business.name,
                absolute(request, business.get_absolute_url()),
                facts,
                _summary(business.description_text),
            )
        )
    lines += _truncation_note(total, limit, "companies", request)
    lines.append("")
    return lines


def _product_lines(
    request,
    *,
    show_levels: bool,
    show_product_types: bool,
    limit: int,
) -> list[str]:
    from products.models import Product

    queryset = (
        Product.objects.visible_in_search()
        .exclude(directory_listing__show_in_directory=False)
        .select_related("business", "category")
        .order_by("name")
    )
    total = queryset.count()

    lines = ["## Products", ""]
    for product in queryset[:limit]:
        facts = []
        if product.business_id:
            facts.append(f"made by {product.business.name}")
        if product.category_id:
            facts.append(product.category.name)
        if show_product_types:
            facts.append(product.get_origin_type_display())
        if show_levels:
            facts.append(product.level_meta.label)
        lines.append(
            _entry(
                product.name,
                absolute(request, product.get_absolute_url()),
                facts,
                _summary(product.short_description or product.description_text),
            )
        )
    lines += _truncation_note(total, limit, "products", request)
    lines.append("")
    return lines


def _marketplace_lines(request, *, limit: int) -> list[str]:
    from marketplace.availability import is_marketplace_enabled
    from marketplace.services import get_marketplace_products

    if not is_marketplace_enabled():
        return []

    queryset = get_marketplace_products().visible_in_search().order_by("name")
    total = queryset.count()
    if not total:
        return []

    lines = ["## Available to buy now", ""]
    for product in queryset[:limit]:
        facts = []
        if product.business_id:
            facts.append(f"made by {product.business.name}")
        if product.category_id:
            facts.append(product.category.name)
        lines.append(
            _entry(
                product.name,
                absolute(request, product.get_marketplace_url()),
                facts,
                "",
            )
        )
    lines += _truncation_note(total, limit, "purchasable products", request)
    lines.append("")
    return lines


def _truncation_note(total: int, limit: int, noun: str, request) -> list[str]:
    if total <= limit:
        return []
    sitemap = absolute(request, reverse("seo:sitemap_index"))
    return [
        "",
        (
            f"Listing {limit} of {total} {noun}. Every URL is in the sitemap "
            f"index at {sitemap}."
        ),
    ]


def build_llms_full_txt(
    request,
    *,
    max_businesses: int = MAX_BUSINESSES,
    max_products: int = MAX_PRODUCTS,
) -> str:
    """The guide plus the listings themselves, capped."""
    show_levels, show_product_types = _switches()

    lines = _header(request)
    lines += _browse_section(request, show_product_types)
    if show_levels:
        lines += _levels_section()
    lines += _business_lines(request, show_levels=show_levels, limit=max_businesses)
    lines += _product_lines(
        request,
        show_levels=show_levels,
        show_product_types=show_product_types,
        limit=max_products,
    )
    lines += _marketplace_lines(request, limit=max_products)
    lines += _index_section(request, include_full=False)
    return "\n".join(lines).rstrip() + "\n"


def cached_llms_full_txt(request) -> str:
    """
    ``llms-full.txt`` for a crawler, built at most once an hour per host.

    The host is part of the key because the file embeds absolute URLs, so a
    development and a production response must never share an entry.
    """
    key = f"seo:llms-full:{CACHE_VERSION}:{request.get_host()}"
    body = cache.get(key)
    if body is None:
        body = build_llms_full_txt(request)
        cache.set(key, body, CACHE_SECONDS)
    return body
