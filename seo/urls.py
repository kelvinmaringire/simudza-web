"""
Root-level discovery endpoints.

Every route is an exact path. The URLconf includes this module at ``""``, just
above Wagtail's catch-all, so adding an empty-path route here would shadow the
homepage.
"""

from django.urls import path

from . import views

app_name = "seo"

urlpatterns = [
    path("robots.txt", views.robots_txt, name="robots"),
    path("sitemap.xml", views.sitemap_index, name="sitemap_index"),
    path("sitemap-<slug:section>.xml", views.sitemap_section, name="sitemaps"),
    path("llms.txt", views.llms_txt, name="llms"),
    path("llms-full.txt", views.llms_full_txt, name="llms_full"),
    path("humans.txt", views.humans_txt, name="humans"),
    path("manifest.json", views.manifest_json, name="manifest"),
    path("ads.txt", views.ads_txt, name="ads"),
    path("app-ads.txt", views.app_ads_txt, name="app_ads"),
    # RFC 9116 puts security.txt under /.well-known/; the bare path is kept for
    # the tools that still look there first.
    path(".well-known/security.txt", views.security_txt, name="security_txt"),
    path("security.txt", views.security_txt, name="security_txt_legacy"),
]
