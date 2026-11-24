import json
from datetime import date
from importlib import resources

from stocksense_clock import calendar_covered_through, load_holidays


def test_the_calendar_says_how_far_it_reaches() -> None:
    covered = calendar_covered_through()
    holidays = load_holidays()
    # Covered through the end of the last year it lists holidays for.
    assert covered == date(max(holidays).year, 12, 31)
    assert covered >= max(holidays)


def test_the_bundled_list_reaches_at_least_the_end_of_2026() -> None:
    assert calendar_covered_through() >= date(2026, 12, 31)


def test_an_empty_list_covers_nothing() -> None:
    assert calendar_covered_through(frozenset()) == date.min


def test_the_bundled_file_still_asks_for_a_yearly_refresh() -> None:
    raw = json.loads(
        resources.files("stocksense_clock").joinpath("data", "holidays.json").read_text()
    )
    assert "Refresh every December" in raw["_comment"]
