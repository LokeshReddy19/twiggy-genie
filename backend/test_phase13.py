import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent_constraints import apply_constraints, extract_constraints
from chat_controller import process_chat, CONFIRMATIONS, REJECTIONS
from chat_routes import get_authenticated_identity
from chat_schemas import ChatRequest
from genie_agent import suggest_from_catalogue
from language_utils import normalize_hinglish_constraints, requires_allergy_clarification
from preference_service import get_meal_period, summarize_orders
from sse_utils import silent_emit
import voice_routes


def test_history():
    item = {"dish_id": "D1", "dish_name": "Rice", "quantity": 10,
            "restaurant_id": "R1", "restaurant_name": "Cafe"}
    other = {**item, "dish_id": "D2", "dish_name": "Dosa"}
    memory = summarize_orders([
        {"status": "CANCELLED", "items": [other]},
        {"status": "PREPARING", "items": [other]},
        {"status": "DELIVERED", "items": [item, item, other]},
        {"status": "DELIVERED", "items": [item]},
    ])
    assert memory["completed_orders"] == 2
    assert [d["order_count"] for d in memory["favorite_dishes"]] == [2, 1]
    assert memory["favorite_restaurants"][0]["order_count"] == 2
    assert len(memory["last_order_dishes"]) == 2


@pytest.mark.parametrize("hour,period", [(2,"breakfast"),(7,"lunch"),(11,"snack"),
                                         (14,"dinner"),(19,"late night")])
def test_time(hour, period):
    assert get_meal_period(datetime(2026, 1, 1, hour, tzinfo=timezone.utc)) == period


def test_multilingual_constraints():
    text = "30 minute mein, 300 rupees ke andar sirf veg teekha chahiye. Moongfali nahi"
    constraints = extract_constraints(normalize_hinglish_constraints(text))
    assert constraints == {"budget_limit": 300, "max_eta": 30, "diet": "veg",
                           "min_spice": 4, "exclude_allergens": ["peanut"]}
    assert "min_spice" not in apply_constraints("add_to_cart", {}, constraints)
    assert apply_constraints("search_restaurants", {}, constraints)["min_spice"] == 4
    hindi = normalize_hinglish_constraints("३० मिनट में ३०० रुपये के अंदर शाकाहारी दूध से एलर्जी है")
    assert extract_constraints(hindi) == {"budget_limit": 300, "max_eta": 30,
                                          "diet": "veg", "exclude_allergens": ["milk"]}


@pytest.mark.parametrize("message,expected", [
    ("Doodh se allergy hai", "milk"), ("मूंगफली नहीं", "peanut"),
    ("anda nahi", "egg"), ("jhinga nahin", "shellfish"),
    ("gehun nahi", "gluten"), ("allergic to soya", "soy"),
])
def test_allergens(message, expected):
    assert not requires_allergy_clarification(message)
    assert extract_constraints(normalize_hinglish_constraints(message))["exclude_allergens"] == [expected]


def test_confirmations_are_exact():
    assert {"haan", "han", "हाँ", "order kar do"} <= CONFIRMATIONS
    assert {"nahi", "nahin", "नहीं", "mat karo"} <= REJECTIONS
    assert "haan but mat karo" not in CONFIRMATIONS


def test_clarification_and_memory():
    state = {"pending_confirmation": "test"}
    saved = {"state": state, "session_id": "s", "history": []}
    with (
        patch("chat_controller.load_conversation", return_value=saved),
        patch("chat_controller.save_conversation") as save,
        patch("chat_controller.consume_pending_confirmation") as consume,
        patch("chat_controller.get_preference_memory", return_value={"completed_orders": 2}),
        patch("chat_controller.run_genie_agent", return_value={
            "answer": "OK", "preview": None, "usage": {}, "tool_calls": []}) as agent,
    ):
        result = asyncio.run(process_chat("a", "token", ChatRequest(message="Haan, allergy hai")))
        assert result["answer"].endswith("?") and not result["awaiting_confirmation"]
        agent.assert_not_awaited()
        consume.assert_called_once()
        asyncio.run(process_chat("a", "token", ChatRequest(message="Moongfali")))
        args = agent.await_args.kwargs
        assert args["constraints"]["exclude_allergens"] == ["peanut"]
        assert args["preferences"]["completed_orders"] == 2
        assert args["message"] == save.call_args.args[2] == "Moongfali"


def test_fallback_only_suggests_current_dish():
    dish = {"dish_id": "D1", "dish_name": "Dosa", "restaurant_name": "Cafe", "price": 100}
    memory = {"favorite_dishes": [{"dish_id": "D1", "name": "Dosa"}]}
    with patch("genie_agent.execute_tool", return_value={
            "restaurants": [{"restaurant_id":"R1", "matching_dishes": [dish]}]}) as execute:
        answer = asyncio.run(suggest_from_catalogue(None, "usual", memory, "lunch",
                             {"budget_limit": 120}, silent_emit, []))
        assert "Dosa" in answer and "lunch" in answer
        execute.assert_awaited_once_with(None, "search_restaurants", {"dish_name":"Dosa", "max_price":120})


def test_voice_upload(monkeypatch):
    app = FastAPI()
    app.include_router(voice_routes.router)
    client = TestClient(app)

    def post(data, mime="audio/webm;codecs=opus"):
        return client.post("/api/voice/transcribe", files={"file": ("audio.webm", data, mime)})

    assert post(b"clip").status_code == 401
    app.dependency_overrides[get_authenticated_identity] = lambda: ("user", "token")
    assert post(b"").status_code == 400
    assert post(b"test", "text/plain").status_code == 415
    assert post(b"x" * (voice_routes.MAX_AUDIO_SIZE + 1)).status_code == 413
    monkeypatch.setenv("GROQ_API_KEY", "test")
    with patch("voice_routes.AsyncGroq") as provider:
        speech = provider.return_value.__aenter__.return_value.audio.transcriptions
        speech.create = AsyncMock(return_value=SimpleNamespace(text=" haan "))
        assert post(b"clip").json() == {"text": "haan"}
        assert speech.create.await_args.kwargs["file"][1] == b"clip"


@pytest.mark.parametrize("message", ["Doodh aur moongfali se allergy hai",
                                     "allergic to milk and peanuts", "दूध और मूंगफली नहीं"])
def test_multiple_allergens(message):
    parsed = extract_constraints(normalize_hinglish_constraints(message))
    assert parsed["exclude_allergens"] == ["milk", "peanut"]
