"""
The discovery surface stores almost nothing.

Its only model is ``SeoSettings``, which lives in ``seo/settings.py`` beside the
accessors that read it — the arrangement ``marketplace/settings.py`` already
uses. Re-exported here so Django's model loading and ``makemigrations`` find it
in the module they look in, rather than depending on import order.
"""

from .settings import SeoSettings  # noqa: F401

__all__ = ["SeoSettings"]
