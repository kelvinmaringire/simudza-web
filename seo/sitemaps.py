"""
Which registry URLs search engines are invited to index.

The sitemap is a surface on the same querysets the public listings use, not a
second opinion about visibility. ``visible_in_search()`` is the rule, not
``served()``: a listing that has gone a year without re-verification, or whose
company is marked discontinued, still renders with a notice but is deliberately
absent from site search, so inviting a crawler to index it would contradict the
registry's own rule.

Every ``location()`` here returns a site-relative path. Django's sitemap views
prefix the request's own scheme and host, which keeps the sitemap, robots.txt,
llms.txt and every canonical tag agreeing on one origin. Wagtail's own page
sitemap is deliberately not used: it builds absolute URLs from the Wagtail
``Site`` row, which this project created as ``localhost`` and never updated, so
it would publish ``http://localhost/`` URLs in production.

Sections sit behind a sitemap index so the files stay small as the registry
grows and a crawler can re-fetch only the part that changed.
"""

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

# One sitemap file holds at most this many URLs; the index paginates the rest.
# Well under the 50,000 protocol limit so each file stays quick to fetch.
URLS_PER_SITEMAP = 5000


class _RegistrySitemap(Sitemap):
    """A sitemap over registry rows, with a cheap index lastmod."""

    limit = URLS_PER_SITEMAP

    def lastmod(self, obj):
        return obj.updated_at

    def get_latest_lastmod(self):
        # Django's default builds the whole list in Python to take a max, once
        # per section every time the index is fetched. One ordered query does.
        return (
            self.items()
            .order_by("-updated_at")
            .values_list("updated_at", flat=True)
            .first()
        )


class StaticViewSitemap(Sitemap):
    """The listing pages, which are views rather than CMS pages or records."""

    changefreq = "daily"
    priority = 0.9
    limit = URLS_PER_SITEMAP

    def items(self):
        from marketplace.availability import is_marketplace_enabled

        names = ["businesses:index", "directory:index"]
        if is_marketplace_enabled():
            # The marketplace 404s while its master switch is off.
            names.append("marketplace:index")
        return names

    def location(self, item):
        return reverse(item)


class WagtailPageSitemap(Sitemap):
    """
    Live, public CMS pages.

    A page opts out by returning nothing from ``get_sitemap_urls()`` — the hook
    Wagtail defines for exactly this — which is how the directory and
    marketplace CMS pages, whose ``serve()`` only redirects, keep themselves out.
    """

    changefreq = "monthly"
    priority = 0.5
    limit = URLS_PER_SITEMAP

    def items(self):
        from wagtail.models import Site

        site = (
            Site.objects.filter(is_default_site=True)
            .select_related("root_page")
            .first()
        )
        if site is None:
            return []
        pages = (
            site.root_page.get_descendants(inclusive=True)
            .live()
            .public()
            .order_by("path")
            .defer_streamfields()
            .specific()
        )
        return [page for page in pages if page.get_sitemap_urls()]

    def location(self, page):
        # The path within the site; Django adds the request's origin.
        return page.get_url_parts()[2]

    def lastmod(self, page):
        return page.last_published_at or page.latest_revision_created_at


class BusinessSitemap(_RegistrySitemap):
    changefreq = "weekly"
    priority = 0.7

    def items(self):
        from businesses.models import Business

        # Slugs may be blank, and a blank slug has no page to point at.
        return (
            Business.objects.visible_in_search()
            .exclude(slug="")
            .only("slug", "updated_at")
            .order_by("pk")
        )


class ProductSitemap(_RegistrySitemap):
    """Directory product pages, the canonical home of a product."""

    changefreq = "weekly"
    priority = 0.6

    def items(self):
        from products.models import Product

        return (
            Product.objects.publicly_listed()
            .only("slug", "updated_at")
            .order_by("pk")
        )


class MarketplaceProductSitemap(_RegistrySitemap):
    """
    Shop pages, which exist only for products that can be bought now.

    Listed alongside the directory product page rather than instead of it: the
    two are near-duplicates but not duplicates, and each declares itself
    canonical (see ``seo/meta.py``). ``get_marketplace_products()`` already
    drops products with no sellable variant, which are the ones whose shop URL
    redirects away.
    """

    changefreq = "daily"
    priority = 0.6

    def items(self):
        from marketplace.availability import is_marketplace_enabled
        from marketplace.services import get_marketplace_products
        from products.models import Product

        if not is_marketplace_enabled():
            return Product.objects.none()
        return get_marketplace_products().visible_in_search().order_by("pk")

    def location(self, obj):
        return obj.get_marketplace_url()


SITEMAPS = {
    "pages": WagtailPageSitemap,
    "static": StaticViewSitemap,
    "businesses": BusinessSitemap,
    "products": ProductSitemap,
    "marketplace": MarketplaceProductSitemap,
}
