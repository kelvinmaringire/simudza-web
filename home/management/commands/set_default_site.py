"""
Point the default Wagtail site at the host this deployment is actually reached on.

The Wagtail ``Site`` row is the only place that still records the site's own
hostname in the database, and ``home/migrations/0002_create_homepage.py`` seeds
it as plain ``localhost``. Left there, every absolute URL Wagtail builds without
a request — admin notification emails, "view live" links, ``page.get_full_url()``
— points at localhost, whatever the site is really served on.

So the row is derived from configuration instead of being typed in once and
forgotten: ``entrypoint.sh`` runs this after ``migrate``, so every environment
corrects itself on restart and the row cannot drift again.

``site_name`` is only filled in when it is blank, so an editor who renames the
site in Wagtail admin keeps their name. Pass ``--site-name`` to overwrite it.
"""

from urllib.parse import urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from wagtail.models import Site

DEFAULT_PORTS = {"http": 80, "https": 443}


def split_base_url(base_url: str) -> tuple[str, int]:
    """``https://simudza.com`` -> ``("simudza.com", 443)``."""
    parts = urlsplit(base_url if "//" in base_url else f"//{base_url}", scheme="http")
    if not parts.hostname:
        raise CommandError(f"Could not read a hostname out of {base_url!r}.")
    port = parts.port or DEFAULT_PORTS.get(parts.scheme)
    if port is None:
        raise CommandError(
            f"{base_url!r} has no port and {parts.scheme!r} is not http or https."
        )
    return parts.hostname, port


class Command(BaseCommand):
    help = (
        "Set the default Wagtail site's hostname, port and name from "
        "WAGTAILADMIN_BASE_URL, so Wagtail builds correct absolute URLs."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--base-url",
            default=None,
            help=(
                "Base URL to take the hostname and port from, e.g. "
                "https://simudza.com. Defaults to WAGTAILADMIN_BASE_URL."
            ),
        )
        parser.add_argument(
            "--site-name",
            default=None,
            help=(
                "Site name to set, overwriting any existing one. Without this "
                "the name is only filled in when it is blank."
            ),
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would change without writing anything.",
        )

    def handle(self, *args, **options):
        base_url = options["base_url"] or settings.WAGTAILADMIN_BASE_URL
        hostname, port = split_base_url(base_url)

        site = Site.objects.filter(is_default_site=True).first()
        if site is None:
            # Not worth failing a container start over: the site records which
            # page tree is served, and without one nothing would be serving.
            self.stderr.write(
                self.style.WARNING(
                    "No default Wagtail site exists yet; nothing to point at a "
                    "hostname. Run this again once one does."
                )
            )
            return

        wanted = {"hostname": hostname, "port": port}
        if options["site_name"]:
            wanted["site_name"] = options["site_name"]
        elif not site.site_name:
            wanted["site_name"] = settings.WAGTAIL_SITE_NAME

        changes = {
            field: value
            for field, value in wanted.items()
            if getattr(site, field) != value
        }
        if not changes:
            self.stdout.write(f"Default site already serves {site.root_url}.")
            return

        summary = ", ".join(
            f"{field}: {getattr(site, field)!r} -> {value!r}"
            for field, value in changes.items()
        )
        if options["dry_run"]:
            self.stdout.write(f"Would update the default site ({summary}).")
            return

        for field, value in changes.items():
            setattr(site, field, value)
        site.save(update_fields=list(changes))
        self.stdout.write(
            self.style.SUCCESS(f"Default site now serves {site.root_url} ({summary}).")
        )
