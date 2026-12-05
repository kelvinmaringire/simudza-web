from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from businesses.models import Business
from categories.models import Category
from marketplace.availability import (
    get_marketplace_availability,
    is_cart_enabled,
    is_checkout_enabled,
    is_marketplace_enabled,
)
from marketplace.offers import product_is_shoppable
from marketplace.settings import MarketplaceSettings
from marketplace.tests.helpers import add_sellable_variant
from products.models import Product


def set_marketplace_flags(**flags):
    settings_obj = MarketplaceSettings.load()
    for field, value in flags.items():
        setattr(settings_obj, field, value)
    settings_obj.save()
    return settings_obj


class MarketplaceAvailabilityRulesTests(TestCase):
    def test_defaults_are_all_on(self):
        availability = get_marketplace_availability()
        self.assertTrue(availability.marketplace)
        self.assertTrue(availability.cart)
        self.assertTrue(availability.checkout)
        self.assertTrue(availability.nav_link)
        self.assertTrue(availability.product_links)

    def test_master_switch_turns_every_element_off(self):
        set_marketplace_flags(marketplace_enabled=False)
        availability = get_marketplace_availability()
        self.assertFalse(availability.marketplace)
        self.assertFalse(availability.cart)
        self.assertFalse(availability.checkout)
        self.assertFalse(availability.nav_link)
        self.assertFalse(availability.product_links)
        self.assertFalse(availability.any_element)

    def test_cart_off_also_turns_checkout_off(self):
        set_marketplace_flags(cart_enabled=False)
        self.assertTrue(is_marketplace_enabled())
        self.assertFalse(is_cart_enabled())
        self.assertFalse(is_checkout_enabled())

    def test_elements_switch_off_independently(self):
        set_marketplace_flags(nav_link_enabled=False, product_links_enabled=False)
        availability = get_marketplace_availability()
        self.assertTrue(availability.marketplace)
        self.assertTrue(availability.cart)
        self.assertTrue(availability.checkout)
        self.assertFalse(availability.nav_link)
        self.assertFalse(availability.product_links)


class MarketplaceAvailabilitySurfaceTests(TestCase):
    def setUp(self):
        owner = get_user_model().objects.create_user("owner", "o@x.com", "pass")
        self.user = get_user_model().objects.create_user("shop", "s@x.com", "pass")
        self.business = Business.objects.create(
            name="Toggle Co",
            slug="toggle-co",
            owner=owner,
            verified_at=timezone.now(),
        )
        self.product = Product.objects.create(
            business=self.business,
            category=Category.objects.create(name="Snacks", slug="snacks-toggle"),
            name="Maputi",
            slug="maputi-toggle",
            status=Product.ProductStatus.PUBLISHED,
            marketplace_enabled=True,
            verified_at=timezone.now(),
        )
        add_sellable_variant(self.product, price="3.50", quantity=5)
        self.index_url = reverse("marketplace:index")
        self.detail_url = self.product.get_marketplace_url()
        self.sync_url = reverse("marketplace:cart_sync")

    def test_pages_served_while_marketplace_is_on(self):
        self.assertEqual(self.client.get(self.index_url).status_code, 200)
        self.assertEqual(self.client.get(self.detail_url).status_code, 200)

    def test_marketplace_off_hides_pages_and_cart_sync(self):
        set_marketplace_flags(marketplace_enabled=False)
        self.assertEqual(self.client.get(self.index_url).status_code, 404)
        self.assertEqual(self.client.get(self.detail_url).status_code, 404)
        self.assertEqual(
            self.client.get(reverse("marketplace:results")).status_code, 404
        )
        response = self.client.post(
            self.sync_url,
            data={"payload": '{"token": "t", "items": []}'},
        )
        self.assertEqual(response.status_code, 404)

    def test_cart_off_keeps_browsing_but_blocks_cart_and_checkout(self):
        set_marketplace_flags(cart_enabled=False)
        self.assertEqual(self.client.get(self.index_url).status_code, 200)
        response = self.client.post(
            self.sync_url,
            data={"payload": '{"token": "t", "items": []}'},
        )
        self.assertEqual(response.status_code, 404)
        self.client.force_login(self.user)
        self.assertEqual(
            self.client.get(reverse("marketplace:checkout")).status_code, 404
        )

    def test_checkout_off_keeps_cart_but_blocks_checkout_steps(self):
        set_marketplace_flags(checkout_enabled=False)
        response = self.client.post(
            self.sync_url,
            data={"payload": '{"token": "t", "items": []}'},
        )
        self.assertIn(response.status_code, (200, 204))
        self.client.force_login(self.user)
        self.assertEqual(
            self.client.get(reverse("marketplace:checkout")).status_code, 404
        )
        self.assertEqual(
            self.client.get(
                reverse("marketplace:checkout_step", args=["cart"])
            ).status_code,
            404,
        )

    def test_nav_link_toggle_shows_and_hides_dock_entry(self):
        response = self.client.get(self.index_url)
        self.assertContains(response, ">Marketplace</span>")
        set_marketplace_flags(nav_link_enabled=False)
        response = self.client.get(self.index_url)
        self.assertNotContains(response, ">Marketplace</span>")

    def test_cart_toggle_shows_and_hides_cart_chrome(self):
        response = self.client.get(self.index_url)
        self.assertContains(response, 'aria-label="Open cart"')
        self.assertContains(response, "$store.cart.add(")
        set_marketplace_flags(cart_enabled=False)
        response = self.client.get(self.index_url)
        self.assertNotContains(response, 'aria-label="Open cart"')
        self.assertNotContains(response, "$store.cart.add(")
        self.assertNotContains(response, 'id="cart-drawer-panel"')

    def test_product_links_toggle_controls_directory_shop_callout(self):
        directory_url = self.product.get_absolute_url()
        response = self.client.get(directory_url)
        self.assertTrue(response.context["in_marketplace"])
        self.assertContains(response, "Shop this product")
        set_marketplace_flags(product_links_enabled=False)
        response = self.client.get(directory_url)
        self.assertFalse(response.context["in_marketplace"])
        self.assertNotContains(response, "Shop this product")
        self.assertFalse(product_is_shoppable(self.product))

    def test_marketplace_product_detail_notes_paused_ordering_when_cart_off(self):
        set_marketplace_flags(cart_enabled=False)
        response = self.client.get(self.detail_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Online ordering is paused")
        self.assertNotContains(response, "Add to cart")

    def test_price_filters_still_work_with_elements_off(self):
        set_marketplace_flags(cart_enabled=False, nav_link_enabled=False)
        response = self.client.get(self.index_url, {"max_price": "10"})
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.product, list(response.context["products"]))
        self.assertEqual(
            response.context["products"][0].from_price, Decimal("3.50")
        )
