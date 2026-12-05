"""
The nine discovery endpoints.

Thin on purpose: each view picks a builder or a template, sets the right content
type, and 404s where the file would otherwise be invalid. Everything worth
deciding lives in ``discovery.py``, ``llms.py``, ``manifest.py`` and
``sitemaps.py``.

They are served by Django rather than from ``static/`` because nginx only
answers ``/static/`` and ``/media/`` — every other path reaches the app — and
because three of these files are generated from the registry.
"""

from django.contrib.sitemaps import views as sitemap_views
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse

from . import settings as seo_settings
from .discovery import (
    DISALLOWED_PATHS,
    DISALLOWED_PATTERNS,
    absolute,
    security_txt_expires,
    site_identity,
)
from .llms import build_llms_txt, cached_llms_full_txt
from .manifest import CONTENT_TYPE as MANIFEST_CONTENT_TYPE
from .manifest import build_manifest
from .sitemaps import SITEMAPS

TEXT = "text/plain; charset=utf-8"


def _text_response(body: str) -> HttpResponse:
    return HttpResponse(body, content_type=TEXT)


def _text_template(request, template_name: str, context: dict) -> HttpResponse:
    return render(request, template_name, context, content_type=TEXT)


# --- Crawler instructions ---------------------------------------------------


def robots_txt(request):
    return _text_template(
        request,
        "seo/robots.txt",
        {
            "disallowed_paths": DISALLOWED_PATHS,
            "disallowed_patterns": DISALLOWED_PATTERNS,
            "sitemap_url": absolute(request, reverse("seo:sitemap_index")),
            "llms_url": absolute(request, reverse("seo:llms")),
            "extra_rules": seo_settings.robots_extra(request),
        },
    )


def sitemap_index(request):
    # sitemap_url_name has to be namespaced: the view reverses it to build each
    # section's URL, and this URLconf sets app_name = "seo".
    return sitemap_views.index(
        request,
        SITEMAPS,
        sitemap_url_name="seo:sitemaps",
    )


def sitemap_section(request, section):
    return sitemap_views.sitemap(request, SITEMAPS, section=section)


# --- AI-readable guides -----------------------------------------------------


def llms_txt(request):
    return _text_response(build_llms_txt(request))


def llms_full_txt(request):
    return _text_response(cached_llms_full_txt(request))


# --- People and policies ----------------------------------------------------


def humans_txt(request):
    return _text_template(
        request,
        "seo/humans.txt",
        {
            "identity": site_identity(request),
            "credits": seo_settings.humans_txt(request),
            "site_url": absolute(request, "/"),
        },
    )


def security_txt(request):
    contact = seo_settings.security_contact(request)
    if not contact:
        # A security.txt with no contact is invalid, and guessing an address
        # would publish one that may never be read.
        raise Http404("No security contact has been published.")

    return _text_template(
        request,
        "seo/security.txt",
        {
            "contact": contact if ":" in contact else f"mailto:{contact}",
            "expires": security_txt_expires(),
            "policy_url": seo_settings.security_policy_url(request),
            "canonical": absolute(request, reverse("seo:security_txt")),
        },
    )


# --- Web app identity -------------------------------------------------------


def manifest_json(request):
    return JsonResponse(
        build_manifest(request),
        content_type=MANIFEST_CONTENT_TYPE,
        json_dumps_params={"indent": 2},
    )


# --- Advertising ------------------------------------------------------------


def _seller_records(body: str) -> HttpResponse:
    if not body:
        # 404 is the correct answer for a site with no authorised sellers; an
        # empty 200 reads as "we lost the file".
        raise Http404("No authorised advertising sellers have been configured.")
    return _text_response(body.rstrip() + "\n")


def ads_txt(request):
    return _seller_records(seo_settings.ads_txt(request))


def app_ads_txt(request):
    return _seller_records(seo_settings.app_ads_txt(request))
