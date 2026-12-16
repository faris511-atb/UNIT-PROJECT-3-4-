"""Prices of a booking: the tickets, the food & drinks, and the best deal (applied by itself)."""

from food.models import SIZE_RANK, MenuItem, Offer


def food_lines(food: dict) -> list[dict]:
    """The food in the cart {"12:M": 2, "30:": 1} -> lines with the item, size, quantity and prices."""
    ids = {int(key.split(":")[0]) for key in food}
    items = {item.id: item for item in MenuItem.objects.filter(id__in=ids, is_available=True)}
    lines = []
    for key, quantity in food.items():
        item_id, _, size = key.partition(":")
        item = items.get(int(item_id))
        if not item or quantity <= 0:
            continue
        unit = item.price_for(size)
        lines.append({"key": key, "item": item, "size": size if item.has_sizes else "", "size_name": {"S": "Small", "M": "Medium", "L": "Large"}.get(size, "") if item.has_sizes else "",
                      "quantity": quantity, "unit": unit, "total": unit * quantity, "category": item.category})
    order = ["popcorn", "drinks", "snacks", "sweets"]
    lines.sort(key=lambda l: (order.index(l["category"]), l["item"].position, l["size"]))
    return lines


def offer_saving(offer: Offer, seat_prices: list[int], lines: list[dict]) -> int:
    """How much this deal saves on this order (0 if the order doesn't have what the deal needs)."""
    if len(seat_prices) < offer.seats:
        return 0
    units = []
    for line in lines:
        units += [(line["category"], line["size"], line["unit"])] * line["quantity"]
    big_enough = lambda size: SIZE_RANK[size] >= SIZE_RANK[offer.min_size]
    popcorn = sorted((u[2] for u in units if u[0] == "popcorn" and big_enough(u[1])), reverse=True)
    drinks = sorted((u[2] for u in units if u[0] == "drinks" and u[1] and big_enough(u[1])), reverse=True)
    extras = sorted((u[2] for u in units if u[0] in ("snacks", "sweets")), reverse=True)
    if len(popcorn) < offer.popcorn or len(drinks) < offer.drinks or len(extras) < offer.extras:
        return 0
    bundle = (sum(sorted(seat_prices, reverse=True)[:offer.seats]) + sum(popcorn[:offer.popcorn])
              + sum(drinks[:offer.drinks]) + sum(extras[:offer.extras]))
    return round(bundle * offer.discount_percent / 100)


def best_offer(seat_prices: list[int], lines: list[dict]):
    """(offer, saving) of the deal that saves the most, or (None, 0)."""
    best, saving = None, 0
    for offer in Offer.objects.filter(is_active=True):
        amount = offer_saving(offer, seat_prices, lines)
        if amount > saving:
            best, saving = offer, amount
    return best, saving


def offer_example(offer: Offer, ticket_price: int = 39) -> dict:
    """The price of a deal with Standard tickets and the cheapest items it allows (for the home page)."""
    def cheapest(category, need_size=True):
        items = MenuItem.objects.filter(category=category, is_available=True)
        prices = [item.price_for(offer.min_size if need_size and item.has_sizes else "") for item in items
                  if not need_size or item.has_sizes]
        return min(prices) if prices else 0
    extra = min([cheapest("snacks", False), cheapest("sweets", False)] or [0])
    full = offer.seats * ticket_price + offer.popcorn * cheapest("popcorn") + offer.drinks * cheapest("drinks") + offer.extras * extra
    saving = round(full * offer.discount_percent / 100)
    return {"full": full, "price": full - saving, "saving": saving}
