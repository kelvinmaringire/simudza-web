from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from businesses.models import Business
from categories.models import Category
from directory.dashboard import open_product_requests
from directory.models import (
    DirectoryListing,
    ProductRequest,
    ProductRequestStatus,
)
from directory.services import review_product_request
from directory.views import REQUEST_LIMIT
from products.models import Product


class ProductRequestFormTests(TestCase):
    def setUp(self):
        cache.clear()
        owner = get_user_model().objects.create_user("req-owner", "o@x.com", "pass")
        self.member = get_user_model().objects.create_user(
            "req-member", "m@x.com", "pass", first_name="Ten", last_name="Dai"
        )
        self.staff = get_user_model().objects.create_user(
            "req-staff", "s@x.com", "pass", is_staff=True, is_superuser=True
        )
        self.category = Category.objects.create(name="Drinks", slug="drinks")
        self.business = Business.objects.create(
            name="Req Biz",
            slug="req-biz",
            owner=owner,
        )
        self.product = Product.objects.create(
            business=self.business,
            category=self.category,
            name="Listed Drink",
            slug="listed-drink",
        )
        self.url = reverse("directory:request")
        self.client = Client()

    # --- the page -----------------------------------------------------------

    def test_request_page_renders_for_guest(self):
        response = self.client.get(self.url, HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="product_name"')
        self.assertContains(response, 'name="guest_email"')

    def test_search_term_prefills_product_name(self):
        response = self.client.get(
            self.url,
            {"name": "Mazoe Orange"},
            HTTP_HOST="localhost",
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mazoe Orange")

    def test_category_is_a_free_text_input_with_help_text(self):
        response = self.client.get(self.url, HTTP_HOST="localhost")
        self.assertContains(response, 'name="category_text"')
        self.assertContains(response, "Optional — e.g. drinks, snacks")
        # Not a picker: visitors who cannot find a product do not know the taxonomy.
        self.assertNotContains(response, '<select name="category_text"')

    # --- submitting ---------------------------------------------------------

    def test_guest_request_creates_open_record(self):
        response = self.client.post(
            self.url,
            {"product_name": "Mazoe Orange Crush 2L", "details": "Seen in Bulawayo"},
            HTTP_HOST="localhost",
        )
        self.assertEqual(response.status_code, 302)
        product_request = ProductRequest.objects.get()
        self.assertEqual(product_request.product_name, "Mazoe Orange Crush 2L")
        self.assertEqual(product_request.status, ProductRequestStatus.OPEN)
        self.assertIsNone(product_request.user_id)
        self.assertIsNone(product_request.resolved_at)
        self.assertEqual(product_request.requester_display, "Anonymous")
        self.assertIsNotNone(product_request.ip_address)

    def test_request_records_typed_category(self):
        self.client.post(
            self.url,
            {"product_name": "Cordial", "category_text": "  drinks  "},
            HTTP_HOST="localhost",
        )
        self.assertEqual(ProductRequest.objects.get().category_text, "drinks")

    def test_category_is_optional(self):
        self.client.post(
            self.url,
            {"product_name": "No category given"},
            HTTP_HOST="localhost",
        )
        self.assertEqual(ProductRequest.objects.get().category_text, "")

    def test_logged_in_request_records_user(self):
        self.client.force_login(self.member)
        self.client.post(
            self.url,
            {"product_name": "Member pick"},
            HTTP_HOST="localhost",
        )
        product_request = ProductRequest.objects.get()
        self.assertEqual(product_request.user_id, self.member.pk)
        self.assertEqual(product_request.requester_display, "Ten Dai")

    def test_guest_name_used_as_requester(self):
        self.client.post(
            self.url,
            {"product_name": "Named guest", "guest_name": "  Rudo  "},
            HTTP_HOST="localhost",
        )
        self.assertEqual(ProductRequest.objects.get().requester_display, "Rudo")

    def test_blank_product_name_rejected(self):
        response = self.client.post(self.url, {}, HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ProductRequest.objects.count(), 0)

    def test_product_name_without_letters_rejected(self):
        response = self.client.post(
            self.url,
            {"product_name": "123 ..."},
            HTTP_HOST="localhost",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ProductRequest.objects.count(), 0)

    # --- spam controls ------------------------------------------------------

    def test_honeypot_drops_submission(self):
        response = self.client.post(
            self.url,
            {"product_name": "Spam bait", "website": "http://spam.example"},
            HTTP_HOST="localhost",
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ProductRequest.objects.count(), 0)

    def test_throttle_blocks_after_limit(self):
        for index in range(REQUEST_LIMIT):
            response = self.client.post(
                self.url,
                {"product_name": f"Request {index}"},
                HTTP_HOST="localhost",
            )
            self.assertEqual(response.status_code, 302)
        self.assertEqual(ProductRequest.objects.count(), REQUEST_LIMIT)

        response = self.client.post(
            self.url,
            {"product_name": "Blocked"},
            HTTP_HOST="localhost",
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ProductRequest.objects.count(), REQUEST_LIMIT)

    # --- htmx ---------------------------------------------------------------

    def test_htmx_submission_returns_thanks_partial(self):
        response = self.client.post(
            self.url,
            {"product_name": "Htmx pick"},
            HTTP_HX_REQUEST="true",
            HTTP_HOST="localhost",
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Thank you")
        self.assertNotContains(response, "<html")
        self.assertEqual(ProductRequest.objects.count(), 1)

    def test_htmx_invalid_returns_form_partial(self):
        response = self.client.post(
            self.url,
            {},
            HTTP_HX_REQUEST="true",
            HTTP_HOST="localhost",
        )
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'name="product_name"', status_code=400)
        self.assertNotContains(response, "<html", status_code=400)
        self.assertEqual(ProductRequest.objects.count(), 0)

    # --- routing ------------------------------------------------------------

    def test_request_url_not_shadowed_by_product_slug(self):
        Product.objects.create(
            business=self.business,
            category=self.category,
            name="Request",
            slug="request",
        )
        response = self.client.get(self.url, HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="product_name"')

    # --- directory CTAs -----------------------------------------------------

    def test_empty_state_shows_request_cta_with_prefill(self):
        DirectoryListing.objects.update(show_in_directory=False)
        response = self.client.get(
            reverse("directory:index"),
            {"q": "nothing matches this"},
            HTTP_HOST="localhost",
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Request a product")
        self.assertContains(response, "name=nothing%20matches%20this")

    def test_header_shows_request_cta_when_results_exist(self):
        response = self.client.get(reverse("directory:index"), HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.url)

    def test_empty_state_wording_ignores_sort_only_querystring(self):
        DirectoryListing.objects.update(show_in_directory=False)
        response = self.client.get(
            reverse("directory:index"),
            {"sort": "name"},
            HTTP_HOST="localhost",
        )
        self.assertContains(response, "No products in the directory yet.")
        self.assertNotContains(response, "No products match these filters.")


class ProductRequestReviewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.staff = get_user_model().objects.create_user(
            "rev-staff", "rs@x.com", "pass", is_staff=True, is_superuser=True
        )
        self.product_request = ProductRequest.objects.create(
            product_name="Needs a decision",
            category_text="cleaning products",
        )
        self.client = Client()

    def test_resolve_stamps_reviewer_and_timestamp(self):
        review_product_request(
            self.product_request,
            status=ProductRequestStatus.RESOLVED,
            user=self.staff,
            notes="Added to the catalogue",
        )
        self.product_request.refresh_from_db()
        self.assertEqual(self.product_request.status, ProductRequestStatus.RESOLVED)
        self.assertEqual(self.product_request.reviewed_by_id, self.staff.pk)
        self.assertIsNotNone(self.product_request.resolved_at)
        self.assertEqual(self.product_request.staff_notes, "Added to the catalogue")
        self.assertFalse(self.product_request.is_open)

    def test_reopening_clears_the_earlier_decision(self):
        review_product_request(
            self.product_request,
            status=ProductRequestStatus.DISMISSED,
            user=self.staff,
        )
        review_product_request(
            self.product_request,
            status=ProductRequestStatus.OPEN,
            user=self.staff,
        )
        self.product_request.refresh_from_db()
        self.assertIsNone(self.product_request.reviewed_by_id)
        self.assertIsNone(self.product_request.resolved_at)
        self.assertTrue(self.product_request.is_open)

    def test_unknown_status_rejected(self):
        with self.assertRaises(ValueError):
            review_product_request(self.product_request, status="archived")

    def test_open_queryset_excludes_closed_requests(self):
        review_product_request(
            self.product_request,
            status=ProductRequestStatus.RESOLVED,
            user=self.staff,
        )
        ProductRequest.objects.create(product_name="Still open")
        self.assertEqual(
            list(ProductRequest.objects.open().values_list("product_name", flat=True)),
            ["Still open"],
        )

    def test_dashboard_rows_describe_open_requests(self):
        rows = open_product_requests()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["product_name"], "Needs a decision")
        self.assertEqual(rows[0]["requester"], "Anonymous")
        self.assertEqual(rows[0]["category_name"], "cleaning products")
        self.assertEqual(
            rows[0]["admin_url"],
            f"/admin/product_request/edit/{self.product_request.pk}/",
        )

    def test_staff_dashboard_lists_open_requests(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("accounts:dashboard"), HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Product requests from visitors")
        self.assertContains(response, "Needs a decision")

    def test_wagtail_admin_request_list_loads_for_superuser(self):
        self.client.force_login(self.staff)
        response = self.client.get("/admin/product_request/", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)

    def test_wagtail_admin_edit_applies_review(self):
        self.client.force_login(self.staff)
        response = self.client.post(
            f"/admin/product_request/edit/{self.product_request.pk}/",
            {
                "status": ProductRequestStatus.RESOLVED,
                "staff_notes": "Sourced from the maker",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(response.status_code, 302)
        self.product_request.refresh_from_db()
        self.assertEqual(self.product_request.status, ProductRequestStatus.RESOLVED)
        self.assertEqual(self.product_request.reviewed_by_id, self.staff.pk)
        self.assertIsNotNone(self.product_request.resolved_at)
