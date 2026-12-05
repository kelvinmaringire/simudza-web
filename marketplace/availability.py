"""
Which marketplace surfaces are switched on.

Single source of truth for the marketplace kill switch and its per-element
toggles, stored on ``MarketplaceSettings``. Views, templates, context
processors and management commands all read these helpers instead of checking
the settings fields (or magic strings) themselves.

Shape of the rules:

* ``marketplace_enabled`` is the master switch. With it off, every element is
  off too, whatever its own flag says.
* ``cart_enabled``, ``checkout_enabled``, ``nav_link_enabled`` and
  ``product_links_enabled`` switch off one element each while the rest of the
  marketplace stays up.
* ``checkout_enabled`` also needs the cart: you cannot check out what you
  cannot put in a basket.
* Payment callbacks, Paystack webhooks and order confirmations stay reachable
  even with checkout off, so in-flight payments still settle and past orders
  can still be viewed.
"""

from dataclasses import dataclass

from django.http import Http404

from .settings import get_marketplace_settings

ELEMENT_FIELDS = (
    "cart_enabled",
    "checkout_enabled",
    "nav_link_enabled",
    "product_links_enabled",
)


@dataclass(frozen=True)
class MarketplaceAvailability:
    """Resolved on/off state of the marketplace and each of its elements."""

    marketplace: bool = True
    cart: bool = True
    checkout: bool = True
    nav_link: bool = True
    product_links: bool = True

    @property
    def any_element(self) -> bool:
        return self.marketplace and (
            self.cart or self.nav_link or self.product_links
        )


ALL_ENABLED = MarketplaceAvailability()
ALL_DISABLED = MarketplaceAvailability(
    marketplace=False,
    cart=False,
    checkout=False,
    nav_link=False,
    product_links=False,
)


def get_marketplace_availability() -> MarketplaceAvailability:
    """
    Current availability. Defaults to everything on when the settings row is
    missing (fresh install, or settings table not migrated yet).
    """
    settings_obj = get_marketplace_settings()
    if settings_obj is None:
        return ALL_ENABLED
    if not settings_obj.marketplace_enabled:
        return ALL_DISABLED
    cart = bool(settings_obj.cart_enabled)
    return MarketplaceAvailability(
        marketplace=True,
        cart=cart,
        checkout=cart and bool(settings_obj.checkout_enabled),
        nav_link=bool(settings_obj.nav_link_enabled),
        product_links=bool(settings_obj.product_links_enabled),
    )


def is_marketplace_enabled() -> bool:
    return get_marketplace_availability().marketplace


def is_cart_enabled() -> bool:
    return get_marketplace_availability().cart


def is_checkout_enabled() -> bool:
    return get_marketplace_availability().checkout


def is_marketplace_nav_enabled() -> bool:
    return get_marketplace_availability().nav_link


def are_product_marketplace_links_enabled() -> bool:
    return get_marketplace_availability().product_links


def require_marketplace_enabled():
    if not is_marketplace_enabled():
        raise Http404("The marketplace is switched off.")


def require_cart_enabled():
    if not is_cart_enabled():
        raise Http404("The marketplace cart is switched off.")


def require_checkout_enabled():
    if not is_checkout_enabled():
        raise Http404("Marketplace checkout is switched off.")


class MarketplaceEnabledMixin:
    """Class-based view guard: 404 while the marketplace is switched off."""

    def dispatch(self, request, *args, **kwargs):
        require_marketplace_enabled()
        return super().dispatch(request, *args, **kwargs)


class CheckoutEnabledMixin:
    """Class-based view guard: 404 while marketplace checkout is switched off."""

    def dispatch(self, request, *args, **kwargs):
        require_checkout_enabled()
        return super().dispatch(request, *args, **kwargs)
