import json
from datetime import datetime

from django.test import TestCase
from django.utils import timezone

from seo.discovery import DISALLOWED_PATHS

from .helpers import set_seo_flags


class RobotsTxtTests(TestCase):
    def _body(self):
        response = self.client.get("/robots.txt", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")
        return response.content.decode()

    def test_names_the_sitemap_absolutely(self):
        self.assertIn("Sitemap: http://localhost/sitemap.xml", self._body())

    def test_blocks_every_private_path(self):
        body = self._body()
        for path in DISALLOWED_PATHS:
            with self.subTest(path=path):
                self.assertIn(f"Disallow: {path}", body)

    def test_does_not_block_the_public_listings(self):
        body = self._body()
        for path in ("/businesses/\n", "/directory/\n", "/products/\n"):
            self.assertNotIn(f"Disallow: {path}", body)

    def test_ai_crawlers_are_not_singled_out(self):
        # One "User-agent: *" group allows them. A named group would make them
        # ignore the * group's Disallow lines entirely (RFC 9309).
        groups = [
            line
            for line in self._body().splitlines()
            if line.startswith("User-agent:")
        ]
        self.assertEqual(groups, ["User-agent: *"])

    def test_staff_rules_are_appended(self):
        set_seo_flags(robots_extra="User-agent: BadBot\nDisallow: /")
        body = self._body()
        self.assertIn("User-agent: BadBot", body)
        # The staff block comes after the generated rules and before Sitemap.
        self.assertLess(body.index("Disallow: /admin/"), body.index("BadBot"))


class SecurityTxtTests(TestCase):
    WELL_KNOWN = "/.well-known/security.txt"

    def test_404_until_a_contact_is_published(self):
        for path in (self.WELL_KNOWN, "/security.txt"):
            with self.subTest(path=path):
                response = self.client.get(path, HTTP_HOST="localhost")
                self.assertEqual(response.status_code, 404)

    def test_published_once_a_contact_is_set(self):
        set_seo_flags(security_contact="security@example.com")
        response = self.client.get(self.WELL_KNOWN, HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")
        self.assertContains(response, "Contact: mailto:security@example.com")

    def test_a_url_contact_is_not_turned_into_a_mailto(self):
        set_seo_flags(security_contact="https://example.com/report/")
        response = self.client.get(self.WELL_KNOWN, HTTP_HOST="localhost")
        self.assertContains(response, "Contact: https://example.com/report/")

    def test_expires_is_in_the_future(self):
        set_seo_flags(security_contact="security@example.com")
        body = self.client.get(self.WELL_KNOWN, HTTP_HOST="localhost").content.decode()
        line = next(l for l in body.splitlines() if l.startswith("Expires:"))
        expires = datetime.fromisoformat(
            line.split("Expires:", 1)[1].strip().replace("Z", "+00:00")
        )
        self.assertGreater(expires, timezone.now())

    def test_canonical_names_the_well_known_path_from_either_url(self):
        set_seo_flags(security_contact="security@example.com")
        for path in (self.WELL_KNOWN, "/security.txt"):
            with self.subTest(path=path):
                response = self.client.get(path, HTTP_HOST="localhost")
                self.assertContains(
                    response,
                    f"Canonical: http://localhost{self.WELL_KNOWN}",
                )

    def test_policy_is_listed_only_when_set(self):
        set_seo_flags(security_contact="security@example.com")
        self.assertNotContains(
            self.client.get(self.WELL_KNOWN, HTTP_HOST="localhost"),
            "Policy:",
        )
        set_seo_flags(security_policy_url="https://example.com/policy/")
        self.assertContains(
            self.client.get(self.WELL_KNOWN, HTTP_HOST="localhost"),
            "Policy: https://example.com/policy/",
        )


class HumansTxtTests(TestCase):
    def test_served_even_with_no_credits(self):
        response = self.client.get("/humans.txt", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/* SITE */")
        self.assertContains(response, "Wagtail")

    def test_credits_are_published(self):
        set_seo_flags(humans_txt="Developer: Someone, Harare")
        self.assertContains(
            self.client.get("/humans.txt", HTTP_HOST="localhost"),
            "Developer: Someone, Harare",
        )


class ManifestTests(TestCase):
    def _manifest(self):
        response = self.client.get("/manifest.json", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/manifest+json")
        return json.loads(response.content)

    def test_is_valid_json_with_the_fields_browsers_require(self):
        manifest = self._manifest()
        self.assertEqual(manifest["id"], "/")
        self.assertEqual(manifest["start_url"], "/")
        self.assertEqual(manifest["scope"], "/")
        self.assertTrue(manifest["name"])
        self.assertTrue(manifest["icons"])

    def test_ships_a_usable_icon_with_nothing_configured(self):
        icons = self._manifest()["icons"]
        self.assertEqual(icons[0]["type"], "image/svg+xml")
        self.assertTrue(icons[0]["src"].startswith("http://localhost/"))

    def test_staff_colours_are_used(self):
        set_seo_flags(theme_color="#123456", background_color="#abcdef")
        manifest = self._manifest()
        self.assertEqual(manifest["theme_color"], "#123456")
        self.assertEqual(manifest["background_color"], "#abcdef")

    def test_staff_names_are_used(self):
        set_seo_flags(site_name="Simudza Registry", short_name="Simudza")
        manifest = self._manifest()
        self.assertEqual(manifest["name"], "Simudza Registry")
        self.assertEqual(manifest["short_name"], "Simudza")


class AdsTxtTests(TestCase):
    RECORD = "example.com, 12345, DIRECT, abc123"

    def test_404_while_no_sellers_are_authorised(self):
        for path in ("/ads.txt", "/app-ads.txt"):
            with self.subTest(path=path):
                response = self.client.get(path, HTTP_HOST="localhost")
                self.assertEqual(response.status_code, 404)

    def test_records_are_served_verbatim(self):
        set_seo_flags(ads_txt=self.RECORD, app_ads_txt=self.RECORD)
        for path in ("/ads.txt", "/app-ads.txt"):
            with self.subTest(path=path):
                response = self.client.get(path, HTTP_HOST="localhost")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")
                self.assertEqual(response.content.decode(), f"{self.RECORD}\n")

    def test_whitespace_only_still_counts_as_unconfigured(self):
        set_seo_flags(ads_txt="   \n  ")
        self.assertEqual(
            self.client.get("/ads.txt", HTTP_HOST="localhost").status_code,
            404,
        )
