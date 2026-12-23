import pytest

from app.core.synonyms import relax_query
from app.models import SearchQuery


@pytest.mark.parametrize(
    ("typed", "query", "filters"),
    [
        ("chicken biryani for two", "chicken biryani two", {}),
        ("best chicken biryanis", "chicken biryani", {}),
        ("dosa under 300", "dosa", {"max_price": 300}),
        ("dosa in 30 minutes", "dosa", {"max_eta_minutes": 30}),
        ("Chinese food", "chinese", {}),
        ("vegetarian dinner", None, {"veg_only": True}),
        ("jain food", None, {"jain_only": True}),
        ("ice cream", "ice cream", {}),
        ("biryani for 2 people", "biryani", {}),
        ("10 chicken biryanis", "chicken biryani", {}),
        ("chicken 65", "chicken 65", {}),
        ("2 masala dosa", "masala dosa", {}),
        ("dosa under 300 for 4", "dosa", {"max_price": 300}),
        ("fries", "fries", {}),
        ("brownies", "brownie", {}),
    ],
)
def test_a_sentence_becomes_a_name_and_filters(typed, query, filters):
    relaxed = relax_query(SearchQuery(query=typed))
    assert relaxed == SearchQuery(query=query, **filters)


def test_a_stated_limit_is_never_loosened():
    relaxed = relax_query(SearchQuery(query="dosa under 300", max_price=200))
    assert relaxed.max_price == 200


def test_non_veg_is_not_read_as_veg():
    relaxed = relax_query(SearchQuery(query="non veg starters"))
    assert relaxed.veg_only is False
