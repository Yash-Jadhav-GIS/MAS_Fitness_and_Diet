"""Small deterministic region/season food rules (no database, no network).

The city autocomplete stores a canonical country code; this module maps that
code plus the generation date to conservative seasonal terms. It is a minimal
allow/deny list, not a food-composition database.
"""

from __future__ import annotations

from datetime import date

SEASON_BY_MONTH = {
    12: "winter",
    1: "winter",
    2: "winter",
    3: "spring",
    4: "spring",
    5: "summer",
    6: "summer",
    7: "monsoon",
    8: "monsoon",
    9: "monsoon",
    10: "autumn",
    11: "autumn",
}

# Terms the diet agent may use for each season. Broad, not exhaustive.
SEASONAL_FOODS = {
    "IN": {
        "winter": ("orange", "spinach", "carrot", "cauliflower", "peas", "mustard greens"),
        "spring": ("strawberry", "palak", "green gram", "coriander"),
        "summer": ("mango", "watermelon", "cucumber", "lychee"),
        "monsoon": ("banana", "papaya", "mushroom", "green chilli"),
        "autumn": ("apple", "pomegranate", "pumpkin", "guava"),
    },
}

# Hard rule from Imp.md: these must never appear for the given season.
OUT_OF_SEASON = {
    "IN": {
        "winter": ("mango", "watermelon", "lychee"),
        "spring": ("mango", "watermelon"),
        "summer": ("cauliflower", "peas"),
        "monsoon": ("mango", "watermelon"),
        "autumn": ("mango", "watermelon", "lychee"),
    },
}

# Local, canonical Indian city data for the MVP. The UI sends only this
# selection shape to the backend; free-text city names are not stored.
INDIAN_CITIES: tuple[dict[str, str | float], ...] = (
    {"name": "Nagpur", "latitude": 21.1458, "longitude": 79.0882, "country": "IN"},
    {"name": "Mumbai", "latitude": 19.0760, "longitude": 72.8777, "country": "IN"},
    {"name": "Delhi", "latitude": 28.6139, "longitude": 77.2090, "country": "IN"},
    {"name": "Bengaluru", "latitude": 12.9716, "longitude": 77.5946, "country": "IN"},
    {"name": "Hyderabad", "latitude": 17.3850, "longitude": 78.4867, "country": "IN"},
    {"name": "Chennai", "latitude": 13.0827, "longitude": 80.2707, "country": "IN"},
    {"name": "Kolkata", "latitude": 22.5726, "longitude": 88.3639, "country": "IN"},
    {"name": "Pune", "latitude": 18.5204, "longitude": 73.8567, "country": "IN"},
    {"name": "Ahmedabad", "latitude": 23.0225, "longitude": 72.5714, "country": "IN"},
    {"name": "Jaipur", "latitude": 26.9124, "longitude": 75.7873, "country": "IN"},
    {"name": "Lucknow", "latitude": 26.8467, "longitude": 80.9462, "country": "IN"},
    {"name": "Kanpur", "latitude": 26.4499, "longitude": 80.3319, "country": "IN"},
    {"name": "Indore", "latitude": 22.7196, "longitude": 75.8577, "country": "IN"},
    {"name": "Bhopal", "latitude": 23.2599, "longitude": 77.4126, "country": "IN"},
    {"name": "Patna", "latitude": 25.5941, "longitude": 85.1376, "country": "IN"},
    {"name": "Surat", "latitude": 21.1702, "longitude": 72.8311, "country": "IN"},
    {"name": "Vadodara", "latitude": 22.3072, "longitude": 73.1812, "country": "IN"},
    {"name": "Coimbatore", "latitude": 11.0168, "longitude": 76.9558, "country": "IN"},
    {"name": "Chandigarh", "latitude": 30.7333, "longitude": 76.7794, "country": "IN"},
    {"name": "Visakhapatnam", "latitude": 17.6868, "longitude": 83.2185, "country": "IN"},
)


def city_by_name(name: str) -> dict[str, str | float] | None:
    """Return canonical data for a known Indian city."""

    normalized = name.strip().casefold()
    for city in INDIAN_CITIES:
        if str(city["name"]).casefold() == normalized:
            return dict(city)
    return None


def season_for_date(generated_on: date | None = None) -> str:
    """Return the season for the generation date (meteorological + monsoon)."""

    generated_on = generated_on or date.today()
    return SEASON_BY_MONTH[generated_on.month]


def region_for_city(city) -> str:
    """Use the canonical country code as the broad region key."""

    return getattr(city, "country", None) or "IN"


def seasonal_terms(region: str, season: str) -> tuple[str, ...]:
    return SEASONAL_FOODS.get(region, {}).get(season, ())


def out_of_season_terms(region: str, season: str) -> tuple[str, ...]:
    return OUT_OF_SEASON.get(region, {}).get(season, ())
