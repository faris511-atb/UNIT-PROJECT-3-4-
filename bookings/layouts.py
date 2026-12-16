"""The seat layout and prices of each hall experience (one place to change them).

Row A is the closest row to the screen. Seats are numbered from 1, left to right, as you face the screen.
"blocks" are the groups of seats in a row, with an aisle between them: [3, 10, 3] = 3 | 10 | 3.
"""

import re
from django.utils.translation import gettext_lazy as _

EXPERIENCES = {
    "standard": {
        "name": _("Standard"),
        "rows": "ABCDEFG",
        "blocks": [3, 10, 3],
        "premium_rows": "FG",                       # the last 2 rows are Premium
        "prices": {"standard": 39, "premium": 49},
        "tagline": _("Comfortable recliners, a wide screen, great sound."),
        "features": [_("Reclining leather seats"), _("Premium rows with tray tables"), _("7.1 surround sound")],
    },
    "imax": {
        "name": _("IMAX"),
        "rows": "ABCDEFGHIJ",
        "blocks": [7, 16, 7],                       # 30 seats a row x 10 rows = 300 seats
        "premium_rows": "",
        "prices": {"imax": 69},
        "tagline": _("A giant curved screen from wall to wall, and a steep hall so every seat sees it all."),
        "features": [_("Giant curved wall-to-wall screen"), _("Steep stadium rows"), _("Laser projection and deep bass")],
    },
    "suites": {
        "name": _("Suites"),
        "rows": "ABCDE",
        "blocks": [2, 4, 2],
        "premium_rows": "",
        "prices": {"suite": 150},
        "tagline": _("Private sofa pods with warm lights and space to relax."),
        "features": [_("Private sofa pods for two"), _("Fully reclining seats"), _("Warm lounge lighting")],
    },
}

SEAT_TYPE_NAMES = {"standard": _("Standard"), "premium": _("Premium"), "imax": _("IMAX"), "suite": _("Suite")}
LABEL_RE = re.compile(r"^([A-Z])(\d{1,2})$")


def seat_type(experience: str, row: str) -> str:
    if experience == "imax":
        return "imax"
    if experience == "suites":
        return "suite"
    return "premium" if row in EXPERIENCES["standard"]["premium_rows"] else "standard"


def seats_per_row(experience: str) -> int:
    return sum(EXPERIENCES[experience]["blocks"])


def capacity(experience: str) -> int:
    return len(EXPERIENCES[experience]["rows"]) * seats_per_row(experience)


def all_labels(experience: str) -> set[str]:
    return {f"{row}{n}" for row in EXPERIENCES[experience]["rows"] for n in range(1, seats_per_row(experience) + 1)}


def split_label(label: str):
    """"E12" -> ("E", 12)"""
    match = LABEL_RE.match(label)
    return (match.group(1), int(match.group(2))) if match else (None, None)


def seat_sort_key(label: str):
    row, number = split_label(label)
    return (row or "", number or 0)


def seat_price(experience: str, label: str) -> int:
    row, _ = split_label(label)
    return EXPERIENCES[experience]["prices"][seat_type(experience, row)]


def price_from(experience: str) -> int:
    return min(EXPERIENCES[experience]["prices"].values())


def seat_map(experience: str, sold: set[str]) -> list[dict]:
    """The rows of the hall for the 2D seat map:
    [{"row": "A", "blocks": [[{"label": "A1", "number": 1, "type": "standard", "price": 39, "sold": False}, ...], ...]}, ...]"""
    config = EXPERIENCES[experience]
    rows = []
    for row in config["rows"]:
        number = 0
        blocks = []
        for size in config["blocks"]:
            block = []
            for _seat in range(size):
                number += 1
                label = f"{row}{number}"
                kind = seat_type(experience, row)
                block.append({"label": label, "number": number, "type": kind,
                              "price": config["prices"][kind], "sold": label in sold})
            blocks.append(block)
        rows.append({"row": row, "type": seat_type(experience, row), "blocks": blocks})
    return rows


def layout_for_js(experience: str, sold: set[str]) -> dict:
    """The same layout, small, for the JavaScript seat map and the 3D hall."""
    config = EXPERIENCES[experience]
    return {
        "experience": experience,
        "rows": list(config["rows"]),
        "blocks": config["blocks"],
        "premiumRows": list(config["premium_rows"]),
        "prices": config["prices"],
        "typeNames": SEAT_TYPE_NAMES,
        "sold": sorted(sold, key=seat_sort_key),
    }
