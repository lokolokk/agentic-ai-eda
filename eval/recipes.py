"""Which columns of each table get which mistakes in the full run (plan rules 13 to 16).

The first run has no recipe here: `plant` without one still does exactly what it did then.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Text:
    """One text column.

    `sees_all` True: at most 20 values after planting, so our AI sees every one of them, and
    spelling mistakes go in as `forms` wrong forms of several cells each. False: the AI sees only
    the 5 most common, and each spelling mistake is its own wrong form. None: no spelling mistakes.
    """

    name: str
    sees_all: bool | None = None
    spaces: int = 0  # cells with one space added at the end
    blanks: int = 0  # cells holding only spaces
    padded_words: int = 0  # sees_all only: how many different words get the space


@dataclass(frozen=True)
class Recipe:
    per_type: int
    extreme: tuple[str, ...]  # number columns for extreme numbers
    negative: tuple[str, ...]  # number columns where a negative value can never be real
    texts: tuple[Text, ...]
    forms: tuple[int, int] = (2, 6)  # wrong forms in a sees_all column: in capitals, misspelled


_CARS_USE = ("City (L/100 km)", "Highway (L/100 km)", "Combined (L/100 km)", "Combined (mpg)")

RECIPES = {
    "seattle-weather": Recipe(
        per_type=40,
        extreme=("precipitation", "temp_max", "temp_min", "wind"),
        negative=("precipitation", "wind"),
        texts=(Text("weather", sees_all=True, spaces=40, blanks=40, padded_words=5),),
    ),
    "gapminder": Recipe(
        per_type=40,
        extreme=("lifeExp", "pop", "gdpPercap"),  # a year is a label, not a measurement
        negative=("lifeExp", "pop", "gdpPercap"),
        texts=(
            Text("continent", sees_all=True, spaces=20, blanks=20, padded_words=5),
            Text("country", sees_all=False, spaces=20, blanks=20),
        ),
    ),
    "fuel-ratings": Recipe(
        per_type=16,
        extreme=(
            "Engine size (L)",
            "Cylinders",
            *_CARS_USE,
            "CO2 emissions (g/km)",
            "CO2 rating",
            "Smog rating",
        ),
        negative=("Engine size (L)", *_CARS_USE, "CO2 emissions (g/km)"),
        texts=(
            Text("Vehicle class", sees_all=True),
            Text("Make", sees_all=False, spaces=8, blanks=8),
            Text("Model", spaces=8, blanks=8),
        ),
        forms=(2, 4),
    ),
    "county-sales": Recipe(
        per_type=40,
        extreme=("rtl_sales", "rtl_transfers", "whs_sales"),  # not the year and month columns
        negative=(),  # returns and credits are real negatives here
        texts=(
            Text("item_type", sees_all=True, spaces=14, blanks=14, padded_words=3),
            Text("supplier", sees_all=False, spaces=13, blanks=13),
            Text("item_description", spaces=13, blanks=13),
        ),
    ),
}
