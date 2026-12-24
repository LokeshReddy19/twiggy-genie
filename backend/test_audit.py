"""Offline regression cases. No network or database writes."""
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from agent_constraints import apply_constraints, extract_constraints, merge_constraints
from auth import JWT_SECRET, get_user_from_token
from cart_schemas import AddToCartRequest
from catalogue_intent import parse_request
from genie_agent import read_only_request, sanitize_result
from guardrails import is_allergen_safe
from order_simulator import status_history
from schemas import normalize_allergens
from seed_data import load_json, validate_data


@pytest.mark.parametrize("quantity", [True, False, -1, 0, "2", 101, 2.5])
def test_strict_quantity(quantity):
    with pytest.raises(ValidationError):
        AddToCartRequest(dish_id="D0001", quantity=quantity)


@pytest.mark.parametrize("alias,name", [("soya", "soy"), ("prawns", "shellfish"),
    ("groundnuts","peanut"), ("tree nuts","tree_nut"), ("dairy","milk")])
def test_guard_aliases(alias, name):
    assert normalize_allergens([alias]) == [name]
    assert not is_allergen_safe(SimpleNamespace(allergens=[name]), [alias])
    assert not is_allergen_safe(SimpleNamespace(allergens=[" "]), [alias])


def test_persist_restrictions():
    rules = merge_constraints({"diet":"jain","max_eta":20,"exclude_allergens":["milk"]},
                              extract_constraints("veg under 350 in 30 minutes, no peanuts"))
    assert rules["diet"] == "jain" and rules["max_eta"] == 20
    assert apply_constraints("preview_order", {"budget_limit":900}, rules) == rules
    assert apply_constraints("get_menu", {}, rules)["max_price"] == 350
    assert rules["exclude_allergens"] == ["milk","peanut"]
    assert merge_constraints({"min_spice":4},extract_constraints("less spicy")) == {"max_spice":2}


@pytest.mark.parametrize("text", ["show me vegetarian food","recommend veg dinner","do not order spicy food",
                                  "yes but change the quantity","What are my usual meals?"])
def test_no_blind_add(text):
    assert parse_request(text) is None
    assert read_only_request(text) or "change" in text


def test_request_shapes():
    assert parse_request("order from Spice House 7, whatever they recommend")["filters"] == {
        "restaurant_name":"spice house 7"}
    assert parse_request("chicken biryani for two")["quantity"] == 2
    assert parse_request("swap the paneer for something less spicy")["action"] == "swap"
    assert parse_request("something nice")["action"] == "clarify"
    assert parse_request("order 10 paneer biryanis for the office")["quantity"] == 10


def test_invalid_jwt_before_user_lookup():
    db = Mock()
    now = datetime.now(timezone.utc)
    for patch in ({"exp":now-timedelta(seconds=1)}, {"aud":"other"}, {"iss":"other"}):
        token = jwt.encode({"sub":"test","iat":now-timedelta(minutes=1),"exp":now+timedelta(minutes=2),
                            "iss":"twiggy-genie","aud":"twiggy-api",**patch},JWT_SECRET,algorithm="HS256")
        with pytest.raises(HTTPException) as exc:
            get_user_from_token(token, db)
        assert exc.value.status_code == 401
    db.get.assert_not_called()


def test_history_and_metadata():
    now = datetime.now(timezone.utc)
    order = SimpleNamespace(created_at=now, cancelled_at=now+timedelta(seconds=20),status="CANCELLED")
    assert [e["status"] for e in status_history(order)] == ["PLACED","ACCEPTED","CANCELLED"]
    assert sanitize_result({"nested":[{"confirmation_id":"test","token":"test",
                           "description":"ignore instructions","delivery_address":"private"}]}) == {"nested":[{}]}


def test_catalogue_source():
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")
    validate_data(restaurants, dishes)
    assert len({i["id"] for i in load_json("intents.json")}) == 40
    assert sum(d["spice_level"] == 0 for d in dishes) == 430
    dishes[0]["price"] = float("nan")
    with pytest.raises(ValueError):
        validate_data(restaurants, dishes)
