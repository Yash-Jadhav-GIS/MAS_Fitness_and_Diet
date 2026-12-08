"""Deterministic season / region food-rule tests (no network)."""

from __future__ import annotations

from datetime import date

import pytest

from schemas.user_profile import City
from services.seasonal_foods import (
    INDIAN_CITIES,
    SEASON_BY_MONTH,
    city_by_name,
    out_of_season_terms,
    region_for_city,
    season_for_date,
    seasonal_terms,
)


@pytest.mark.parametrize(
    "month,season",
    [
        (12, "winter"),
        (1, "winter"),
        (2, "winter"),
        (3, "spring"),
        (4, "spring"),
        (5, "summer"),
        (6, "summer"),
        (7, "monsoon"),
        (8, "monsoon"),
        (9, "monsoon"),
        (10, "autumn"),
        (11, "autumn"),
    ],
)
def test_season_for_date(month, season):
    assert season_for_date(date(2026, month, 15)) == season


def test_season_for_date_defaults_to_today():
    today = date.today()
    assert season_for_date() == SEASON_BY_MONTH[today.month]


def test_city_lookup_is_case_insensitive_and_returns_a_copy():
    found = city_by_name("  nAgPuR ")
    assert found is not None
    assert found["name"] == "Nagpur"
    found["name"] = "Changed"
    assert city_by_name("Nagpur")["name"] == "Nagpur"
    assert city_by_name("Atlantis") is None


def test_city_dataset_shape():
    names = [str(city["name"]) for city in INDIAN_CITIES]
    assert len(names) == len(set(names))
    for city in INDIAN_CITIES:
        assert city["country"] == "IN"
        assert -90 <= city["latitude"] <= 90
        assert -180 <= city["longitude"] <= 180


def test_region_falls_back_to_india_when_city_is_missing():
    city = City(name="Nagpur", latitude=21.15, longitude=79.09, country="IN")
    assert region_for_city(city) == "IN"
    assert region_for_city(None) == "IN"


def test_seasonal_and_out_of_season_lists():
    assert "mango" in seasonal_terms("IN", "summer")
    assert "mango" in out_of_season_terms("IN", "autumn")
    assert "mango" not in out_of_season_terms("IN", "summer")
    assert seasonal_terms("XX", "summer") == ()
    assert out_of_season_terms("XX", "summer") == ()
