from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from wagtail.models import Site

from home.management.commands.set_default_site import split_base_url


class SplitBaseUrlTests(TestCase):
    def test_reads_scheme_host_and_port(self):
        self.assertEqual(split_base_url("https://simudza.com"), ("simudza.com", 443))
        self.assertEqual(split_base_url("http://simudza.com"), ("simudza.com", 80))
        self.assertEqual(split_base_url("http://localhost:8002"), ("localhost", 8002))
        self.assertEqual(split_base_url("https://simudza.com:8443"), ("simudza.com", 8443))

    def test_a_bare_hostname_is_treated_as_http(self):
        self.assertEqual(split_base_url("simudza.com"), ("simudza.com", 80))

    def test_nonsense_is_rejected(self):
        with self.assertRaises(CommandError):
            split_base_url("")


class SetDefaultSiteTests(TestCase):
    """The row migrations seed as plain localhost, corrected from configuration."""

    def setUp(self):
        self.site = Site.objects.get(is_default_site=True)
        self.assertEqual(self.site.hostname, "localhost")

    def _reload(self):
        self.site.refresh_from_db()
        return self.site

    def _run(self, **options):
        out = StringIO()
        call_command("set_default_site", stdout=out, stderr=StringIO(), **options)
        return out.getvalue()

    def test_points_the_site_at_the_given_base_url(self):
        self._run(base_url="https://simudza.com")
        site = self._reload()
        self.assertEqual(site.hostname, "simudza.com")
        self.assertEqual(site.port, 443)
        self.assertEqual(site.root_url, "https://simudza.com")

    def test_fills_in_a_blank_site_name(self):
        Site.objects.filter(pk=self.site.pk).update(site_name="")
        self._run(base_url="https://simudza.com")
        self.assertEqual(self._reload().site_name, "Simudza")

    def test_leaves_a_name_an_editor_chose(self):
        Site.objects.filter(pk=self.site.pk).update(site_name="Our Own Name")
        self._run(base_url="https://simudza.com")
        self.assertEqual(self._reload().site_name, "Our Own Name")

    def test_site_name_overwrites_when_asked(self):
        Site.objects.filter(pk=self.site.pk).update(site_name="Our Own Name")
        self._run(base_url="https://simudza.com", site_name="Simudza")
        self.assertEqual(self._reload().site_name, "Simudza")

    def test_dry_run_writes_nothing(self):
        self._run(base_url="https://simudza.com", dry_run=True)
        site = self._reload()
        self.assertEqual(site.hostname, "localhost")
        self.assertEqual(site.port, 80)

    def test_running_twice_changes_nothing_the_second_time(self):
        self._run(base_url="https://simudza.com")
        first = self._reload().root_url
        again = self._run(base_url="https://simudza.com")
        self.assertEqual(self._reload().root_url, first)
        self.assertIn("already serves", again)

    def test_a_missing_default_site_does_not_stop_a_deploy(self):
        # entrypoint.sh runs under `set -e`, so this must not raise.
        Site.objects.filter(is_default_site=True).update(is_default_site=False)
        self._run(base_url="https://simudza.com")

    def test_wagtail_builds_full_urls_on_the_real_host(self):
        from home.models import HomePage

        self._run(base_url="https://simudza.com")
        page = HomePage.objects.live().first()
        self.assertEqual(page.get_full_url(), "https://simudza.com/")
