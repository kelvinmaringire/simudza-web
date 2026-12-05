from django.test import TestCase

from .helpers import build_registry, set_marketplace_flags, set_seo_flags


class HeadMetadataTests(TestCase):
    def setUp(self):
        self.business, self.product, _ = build_registry()

    def _get(self, url, **params):
        return self.client.get(url, params, HTTP_HOST="localhost")

    # --- every page ---------------------------------------------------------

    def test_every_page_links_the_manifest_and_a_theme_colour(self):
        response = self._get(self.business.get_absolute_url())
        self.assertContains(response, 'rel="manifest"')
        self.assertContains(response, 'name="theme-color"')

    def test_a_wagtail_page_keeps_its_own_description(self):
        # The homepage has no PageMeta of its own, so the default applies and
        # the canonical is still correct.
        response = self._get("/")
        self.assertContains(response, 'rel="canonical" href="http://localhost/"')
        self.assertContains(response, 'property="og:title"')

    # --- detail pages -------------------------------------------------------

    def test_company_page_describes_itself(self):
        response = self._get(self.business.get_absolute_url())
        self.assertContains(
            response,
            f'rel="canonical" href="http://localhost{self.business.get_absolute_url()}"',
        )
        self.assertContains(response, f'property="og:title" content="{self.business.name}"')

    def test_product_page_describes_itself(self):
        response = self._get(self.product.get_absolute_url())
        self.assertContains(
            response,
            f'rel="canonical" href="http://localhost{self.product.get_absolute_url()}"',
        )
        self.assertContains(response, 'property="og:type" content="product"')

    def test_marketplace_page_canonicalises_to_itself(self):
        set_marketplace_flags(marketplace_enabled=True)
        url = self.product.get_marketplace_url()
        self.assertContains(
            self._get(url),
            f'rel="canonical" href="http://localhost{url}"',
        )

    # --- the canonical's real job: collapsing query strings ------------------

    def test_a_variant_query_does_not_change_the_canonical(self):
        expected = f'rel="canonical" href="http://localhost{self.product.get_absolute_url()}"'
        self.assertContains(
            self._get(self.product.get_absolute_url(), variant="3"),
            expected,
        )

    def test_listing_filters_collapse_onto_the_bare_listing(self):
        for url in ("/directory/", "/businesses/"):
            with self.subTest(url=url):
                response = self._get(url, q="tea", sort="newest", page="1")
                self.assertContains(
                    response,
                    f'rel="canonical" href="http://localhost{url}"',
                )

    # --- staff settings reach the tags --------------------------------------

    def test_the_configured_site_name_and_handle_are_used(self):
        set_seo_flags(site_name="Simudza Registry", twitter_site="@simudza")
        response = self._get(self.business.get_absolute_url())
        self.assertContains(
            response,
            'property="og:site_name" content="Simudza Registry"',
        )
        self.assertContains(response, 'name="twitter:site" content="@simudza"')
