from django.db import models
from wagtail.admin.panels import FieldPanel
from wagtail.contrib.settings.models import BaseGenericSetting, register_setting
from wagtail.fields import StreamField
from wagtail.models import Page

from businesses.logos import logo_strip

from .streams import HomeStreamBlock


class HomePage(Page):
    body = StreamField(
        HomeStreamBlock(),
        blank=True,
    )

    content_panels = Page.content_panels + [
        FieldPanel("body"),
    ]

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        # None when no business has a logo: the strip renders nothing at all.
        context["logo_strip"] = logo_strip()
        return context


@register_setting(icon="cog")
class SimudzaSettings(BaseGenericSetting):
    """Site-wide switches that apply across the whole Simudza site."""

    show_verification_levels = models.BooleanField(
        "Show verification levels",
        default=True,
        help_text=(
            "One switch for the whole site. When off, verification badges, dots "
            "and labels (Simudza Verified, Information source checked, etc.) and "
            "the verification filters are hidden from the public directory, "
            "companies list, marketplace and product pages. Staff and owner "
            "dashboards are unaffected."
        ),
    )

    show_product_types = models.BooleanField(
        "Show product types",
        default=True,
        help_text=(
            "One switch for the whole site. When off, product types (Made in "
            "Zimbabwe, Grown in Zimbabwe, Packaged in Zimbabwe, etc.) and the "
            "links to the product classification page are hidden from the public "
            "directory, marketplace, company pages and product pages, and the "
            "Product type filters are removed. Staff and owner forms are "
            "unaffected."
        ),
    )

    panels = [
        FieldPanel("show_verification_levels"),
        FieldPanel("show_product_types"),
    ]

    class Meta:
        verbose_name = "Simudza"


def _site_switch(field_name: str, request=None) -> bool:
    """A SimudzaSettings switch; on if unconfigured. Pass the request so the
    settings row is fetched once per request."""
    try:
        return bool(getattr(SimudzaSettings.load(request_or_site=request), field_name))
    except Exception:
        return True


def verification_levels_visible(request=None) -> bool:
    """Whether the public site shows verification levels."""
    return _site_switch("show_verification_levels", request)


def product_types_visible(request=None) -> bool:
    """Whether the public site shows product types (Made in Zimbabwe, etc.)."""
    return _site_switch("show_product_types", request)
