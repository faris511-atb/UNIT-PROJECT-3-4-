"""
Adds the snacks & drinks menu and the deals.

The photos are real photos from Wikimedia Commons (free licences), kept in food/seed_images/
(the source page of every photo is in food/seed_images/SOURCES.json), so no internet is needed.

    python manage.py seed_food            # add what is missing
    python manage.py seed_food --reset    # delete the menu and deals first
"""

from pathlib import Path

from django.core.management.base import BaseCommand

from main import seed_media
from food.models import MenuItem, Offer

IMAGES = Path(__file__).resolve().parents[2] / "seed_images"

# (name, image, description, badge, prices)  prices: (small, medium, large) or one price
MENU = {
    "popcorn": [
        ("Classic Salted Popcorn", "popcorn-classic", "Fresh hot popcorn, popped in the cinema with a pinch of salt.", "Popular", (17, 22, 27)),
        ("Caramel Popcorn", "popcorn-caramel", "Crunchy popcorn in golden butter caramel.", "", (20, 25, 30)),
        ("Cheese Popcorn", "popcorn-cheese", "Popcorn covered in warm cheddar cheese.", "", (20, 25, 30)),
        ("Sweet & Salty Popcorn", "popcorn-kettle", "Kettle corn: a little sugar and a little salt.", "New", (20, 25, 30)),
    ],
    "drinks": [
        ("Pepsi", "drink-pepsi", "Ice cold Pepsi from the fountain.", "Popular", (12, 15, 18)),
        ("Mountain Dew", "drink-dew", "The citrus soda with a kick.", "", (12, 15, 18)),
        ("Orange Soda", "drink-orange", "Fizzy orange soda, full of flavour.", "", (12, 15, 18)),
        ("Red & Blue Berry Slush", "drink-berry-mix", "Our berry mix: red berry slush on top of blue raspberry slush.", "Must try", (16, 20, 24)),
        ("Red Berry Cooler", "drink-red-berry", "Strawberry and raspberry over crushed ice.", "", (15, 19, 23)),
        ("Blueberry Smoothie", "drink-blueberry", "Blueberries blended with milk and a little honey.", "", (17, 21, 25)),
        ("Lime Slush", "drink-lime-slush", "Sour lime slush, very cold.", "", (14, 18, 22)),
        ("Iced Tea", "drink-iced-tea", "Black tea with lemon over ice.", "", (12, 15, 18)),
        ("Water", "drink-water", "500 ml bottle of still water.", "", 5),
    ],
    "snacks": [
        ("Nachos with Cheese", "snack-nachos", "Corn chips with hot cheese sauce, olives and peppers.", "Popular", 24),
        ("Jalapeno Nachos", "snack-nachos-jalapeno", "Nachos with jalapenos, olives and salsa.", "Spicy", 26),
        ("Classic Hot Dog", "snack-hotdog", "Beef sausage in a soft bun with mustard and relish.", "", 22),
        ("Loaded Hot Dog", "snack-hotdog-loaded", "Hot dog with cheese, onions and our house sauce.", "", 27),
        ("French Fries", "snack-fries", "Golden fries with a little salt.", "", 14),
        ("Chicken Nuggets (8)", "snack-nuggets", "8 crispy chicken nuggets with a dip.", "", 22),
        ("Soft Pretzel", "snack-pretzel", "Warm baked pretzel with sea salt.", "", 15),
    ],
    "sweets": [
        ("Snickers", "sweet-snickers", "Chocolate bar with peanuts, caramel and nougat.", "", 8),
        ("Kit Kat", "sweet-kitkat", "4 crispy wafer fingers in milk chocolate.", "", 8),
        ("M&M's", "sweet-mms", "Colourful milk chocolate candies.", "", 10),
        ("Gummy Bears", "sweet-gummy", "Soft fruit gummies in a big bag.", "", 10),
        ("Churros with Chocolate", "sweet-churros", "Warm churros with cinnamon sugar and a chocolate dip.", "New", 18),
        ("Ice Cream Sundae", "sweet-sundae", "Vanilla ice cream with chocolate sauce and a wafer.", "", 16),
        ("Raspberry Sorbet", "sweet-sorbet", "Cold and fresh raspberry sorbet.", "", 14),
    ],
}

OFFERS = [
    {"name": "Couple Deal", "tagline": "Date night: 2 tickets, 2 popcorn and 2 drinks.", "image": "deal-couple", "badge": "For two",
     "seats": 2, "popcorn": 2, "drinks": 2, "extras": 0, "min_size": "M", "discount_percent": 20},
    {"name": "Friends & Family Deal", "tagline": "4 tickets, 4 popcorn, 4 drinks and nachos or a sweet to share.", "image": "deal-family", "badge": "Best value",
     "seats": 4, "popcorn": 4, "drinks": 4, "extras": 1, "min_size": "M", "discount_percent": 25},
    {"name": "Solo Treat", "tagline": "1 ticket with a Large popcorn and a Large drink.", "image": "deal-solo", "badge": "",
     "seats": 1, "popcorn": 1, "drinks": 1, "extras": 0, "min_size": "L", "discount_percent": 15},
    {"name": "Sweet Night", "tagline": "Any 2 drinks and 2 snacks or sweets.", "image": "deal-sweet", "badge": "Snacks only",
     "seats": 0, "popcorn": 0, "drinks": 2, "extras": 2, "min_size": "S", "discount_percent": 15},
]


class Command(BaseCommand):
    help = "Add the snacks & drinks menu and the deals (with real photos)"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete the menu and the deals first")

    def handle(self, *args, **options):
        if options["reset"]:
            MenuItem.objects.all().delete()
            Offer.objects.all().delete()

        added = 0
        for category, items in MENU.items():
            for position, (name, image, description, badge, prices) in enumerate(items, start=1):
                if MenuItem.objects.filter(name=name).exists():
                    continue
                item = MenuItem(category=category, name=name, description=description, badge=badge, position=position)
                if isinstance(prices, tuple):
                    item.has_sizes = True
                    item.price_small, item.price, item.price_large = prices
                else:
                    item.price = prices
                self.attach(item, image)
                item.save()
                added += 1

        deals = 0
        for position, data in enumerate(OFFERS, start=1):
            if Offer.objects.filter(name=data["name"]).exists():
                continue
            data = dict(data)
            image = data.pop("image")
            offer = Offer(position=position, **data)
            self.attach(offer, image)
            offer.save()
            deals += 1

        self.stdout.write(self.style.SUCCESS(
            f"Menu: {MenuItem.objects.count()} items ({added} new). Deals: {Offer.objects.count()} ({deals} new)."))

    def attach(self, obj, slug: str) -> None:
        """The photo from food/seed_images/ (copied to media/, or on Cloudinary: main/seed_media.py)."""
        relative = f"food/seed_images/{slug}.jpg"
        if relative in seed_media.available():
            seed_media.attach(obj.image, relative)
