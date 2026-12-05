"""
Editorial content behind the discovery files.

The nine discovery files split in two. ``sitemap.xml``, ``llms.txt`` and
``llms-full.txt`` are generated from the registry and need no configuration. The
rest carry text that is nobody's code: who to email about a vulnerability, who
built the site, what the web app is called, which ad networks may sell its
inventory. That text lives here, in Wagtail Settings, so staff change it without
a deploy.

Two fields deliberately have no default. ``security_contact`` and the ads.txt
fields start blank, and their files return 404 until someone fills them in: a
security.txt without a contact is invalid, and an ads.txt listing sellers nobody
authorised is worse than no ads.txt at all.

Accessors below swallow a missing settings row (fresh install, settings table not
migrated yet) and fall back to safe defaults, the same way
``marketplace/settings.py`` does.
"""

from django.db import models
from wagtail.admin.panels import FieldPanel
from wagtail.images import get_image_model
from wagtail.contrib.settings.models import BaseGenericSetting, register_setting

from simudza.utils.admin_grid import GridPanel, GridRow

# Brand colours, kept in step with --color-primary in simudza/static/css/theme.css.
DEFAULT_THEME_COLOR = "#157913"
DEFAULT_BACKGROUND_COLOR = "#ffffff"


@register_setting(icon="search")
class SeoSettings(BaseGenericSetting):
    """Site identity and the editorial text in the public discovery files."""

    site_name = models.CharField(
        "Site name",
        max_length=100,
        blank=True,
        help_text=(
            "Full name for the installed web app and link previews. Leave blank "
            "to use the Wagtail site name."
        ),
    )
    short_name = models.CharField(
        max_length=24,
        blank=True,
        help_text=(
            "Short name shown under the icon on a phone home screen, where long "
            "names are cut off. Leave blank to use the site name."
        ),
    )
    site_description = models.CharField(
        "Site description",
        max_length=300,
        blank=True,
        help_text=(
            "One sentence describing the registry. Used as the default link "
            "preview and meta description on pages that have none of their own, "
            "in the installed web app, and as the summary in llms.txt."
        ),
    )

    theme_color = models.CharField(
        max_length=9,
        default=DEFAULT_THEME_COLOR,
        help_text=(
            "Hex colour browsers tint the address bar and task switcher with, "
            "e.g. #157913."
        ),
    )
    background_color = models.CharField(
        max_length=9,
        default=DEFAULT_BACKGROUND_COLOR,
        help_text="Hex colour shown while the installed web app is starting up.",
    )
    icon_192 = models.ForeignKey(
        get_image_model(),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="App icon (small)",
        help_text=(
            "Square logo for the home-screen icon, 192px or larger. Without it "
            "the site falls back to the SVG favicon, which some phones refuse to "
            "install."
        ),
    )
    icon_512 = models.ForeignKey(
        get_image_model(),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="App icon (large)",
        help_text="Square logo for the splash screen, 512px or larger.",
    )

    social_image = models.ForeignKey(
        get_image_model(),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        help_text=(
            "Default picture shown when a page without its own image is shared "
            "on social media or in a chat. Landscape works best."
        ),
    )
    twitter_site = models.CharField(
        "X / Twitter handle",
        max_length=30,
        blank=True,
        help_text="The site's own handle, with the @, e.g. @simudza.",
    )

    security_contact = models.CharField(
        max_length=200,
        blank=True,
        help_text=(
            "Where to report a security problem: an email address, a mailto: "
            "link or a web form URL. While this is blank /.well-known/"
            "security.txt returns 404, because a security.txt without a contact "
            "is invalid."
        ),
    )
    security_policy_url = models.URLField(
        "Security policy URL",
        blank=True,
        help_text="Optional page describing how reports are handled.",
    )

    humans_txt = models.TextField(
        "humans.txt credits",
        blank=True,
        help_text=(
            "The people behind the site, shown at /humans.txt. One entry per "
            "line, e.g. 'Developer: Name, City'. The technology list is added "
            "automatically."
        ),
    )

    robots_extra = models.TextField(
        "Extra robots.txt rules",
        blank=True,
        help_text=(
            "Added verbatim to the end of /robots.txt. The admin, dashboard, "
            "checkout and search paths are already blocked, and AI crawlers are "
            "deliberately allowed so assistants can read llms.txt."
        ),
    )

    ads_txt = models.TextField(
        "ads.txt",
        blank=True,
        help_text=(
            "Authorised sellers of this site's advertising, one record per line, "
            "as your ad network supplies them. While this is blank /ads.txt "
            "returns 404, which is the correct signal that the site sells no ads."
        ),
    )
    app_ads_txt = models.TextField(
        "app-ads.txt",
        blank=True,
        help_text=(
            "The same records for advertising inside a mobile app. Blank means "
            "/app-ads.txt returns 404."
        ),
    )

    panels = [
        GridPanel(
            [
                GridRow(
                    [
                        FieldPanel("site_name"),
                        FieldPanel("short_name"),
                    ]
                ),
                FieldPanel("site_description"),
            ],
            heading="Identity",
        ),
        GridPanel(
            [
                GridRow(
                    [
                        FieldPanel("theme_color"),
                        FieldPanel("background_color"),
                    ]
                ),
                GridRow(
                    [
                        FieldPanel("icon_192"),
                        FieldPanel("icon_512"),
                    ]
                ),
            ],
            heading="Web app",
        ),
        GridPanel(
            [
                GridRow(
                    [
                        FieldPanel("social_image"),
                        FieldPanel("twitter_site"),
                    ]
                ),
            ],
            heading="Social preview",
        ),
        GridPanel(
            [
                GridRow(
                    [
                        FieldPanel("security_contact"),
                        FieldPanel("security_policy_url"),
                    ]
                ),
            ],
            heading="Security",
        ),
        GridPanel(
            [
                FieldPanel("humans_txt"),
                FieldPanel("robots_extra"),
            ],
            heading="Crawlers and credits",
        ),
        GridPanel(
            [
                FieldPanel("ads_txt"),
                FieldPanel("app_ads_txt"),
            ],
            heading="Advertising",
        ),
    ]

    class Meta:
        verbose_name = "SEO and discovery"


def get_seo_settings(request=None):
    """
    The settings row, or None when it cannot be read yet.

    Pass the request where there is one: Wagtail caches the row on it, so a
    page that asks several times costs one query.
    """
    try:
        return SeoSettings.load(request_or_site=request)
    except Exception:
        return None


def _text(field_name: str, default: str = "", request=None) -> str:
    settings_obj = get_seo_settings(request)
    if settings_obj is None:
        return default
    return (getattr(settings_obj, field_name, "") or default).strip()


def security_contact(request=None) -> str:
    """Where to report a vulnerability, or "" while nobody has said."""
    return _text("security_contact", request=request)


def security_policy_url(request=None) -> str:
    return _text("security_policy_url", request=request)


def ads_txt(request=None) -> str:
    """Authorised ad sellers, or "" when the site sells no advertising."""
    return _text("ads_txt", request=request)


def app_ads_txt(request=None) -> str:
    return _text("app_ads_txt", request=request)


def humans_txt(request=None) -> str:
    return _text("humans_txt", request=request)


def robots_extra(request=None) -> str:
    return _text("robots_extra", request=request)


def theme_color(request=None) -> str:
    return _text("theme_color", DEFAULT_THEME_COLOR, request) or DEFAULT_THEME_COLOR


def background_color(request=None) -> str:
    return (
        _text("background_color", DEFAULT_BACKGROUND_COLOR, request)
        or DEFAULT_BACKGROUND_COLOR
    )


def twitter_site(request=None) -> str:
    return _text("twitter_site", request=request)
