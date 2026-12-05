from marketplace.availability import get_marketplace_availability
from marketplace.settings import (
    currency_symbol,
    get_marketplace_currency,
    get_tax_config,
)
from marketplace.tax import format_tax_rate, rate_percent


def cart_context(request):
    """
    Marketplace chrome for every page: which elements are switched on, plus
    currency and tax for the Alpine + localStorage cart.
    """
    code = get_marketplace_currency()
    tax = get_tax_config()
    rate = rate_percent(tax.rate_percent)
    tax_active = bool(tax.enabled and rate > 0)
    availability = get_marketplace_availability()
    return {
        "marketplace_enabled": availability.marketplace,
        "marketplace_cart_enabled": availability.cart,
        "marketplace_checkout_enabled": availability.checkout,
        "marketplace_nav_enabled": availability.nav_link,
        "marketplace_product_links_enabled": availability.product_links,
        "cart_can_sync": availability.cart,
        "currency_code": code,
        "currency_symbol": currency_symbol(code),
        "tax_enabled": tax_active,
        "tax_pricing_mode": tax.pricing_mode,
        "tax_rate": format_tax_rate(rate),
    }
