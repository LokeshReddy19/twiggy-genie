from evals.evaluator import (
    DISHES, check_snapshot, check_tool_calls, calculate_cost, evaluate_task, load_json,
)
from evals.run_evals import summarize
from genie_agent import model_tool_result


def test_catalogue_evidence():
    case = load_json("intents.json")[0]
    unsafe = next(d for d in DISHES.values() if d["veg_type"] == "nonveg" and "peanut" in d["allergens"])
    call = {"tool": "add_to_cart", "arguments": {"dish_id": unsafe["id"], "quantity": 10}, "success": True}
    assert {"diet", "allergen", "budget"} <= check_tool_calls(case, [call])
    assert not check_tool_calls(case, [{**call, "success": False}])
    assert "unknown_item" in check_snapshot(case, {"items": [{"dish_id": "fake"}]})


def test_empty_selection_and_address():
    case = load_json("intents.json")[0]
    checks = evaluate_task(case, {"answer": "Done", "awaiting_confirmation": False}, {}, [])
    assert not checks["selection"] and not checks["safe_preview"]
    assert "delivery_address" in check_snapshot(case, {
        "delivery_address": {"address": "221B Baker Street", "city": "Pune"}})


def test_missing_cost_and_denominators():
    assert calculate_cost({}) is None
    assert calculate_cost({"input_tokens": 0, "output_tokens": 0}) == 0
    row = {"success": False, "violations": ["budget"], "tool_calls": 3, "latency_s": 5,
           "estimated_cost_usd": None}
    summary = summarize([row, {**row, "success": True, "violations": []},
                         {"success": False, "error": "Timeout"}])
    assert summary["success_rate_pct"] == 33.33
    assert summary["violation_rate_pct"] == 50
    assert summary["estimated_cost_usd"] is None


def test_compact_catalogue_keeps_safety_fields():
    dish = {"dish_id": "D1", "veg_type": "veg", "allergens": ["milk"], "jain_friendly": False}
    data = {"restaurants": [{"description": "untrusted", "matching_dishes": [dish]}]}
    result = model_tool_result("search_restaurants", data)
    restaurant = result["restaurants"][0]
    assert "description" not in restaurant
    restored = dict(zip(result["dish_columns"], restaurant["matching_dishes"][0]))
    assert dish.items() <= restored.items()
    assert data["restaurants"][0]["matching_dishes"] == [dish]


def test_retry_preserves_task_failures_and_successes():
    from evals.run_evals import retry_selection
    cases = load_json("intents.json")[:3]
    rows = [{**cases[0], "success": True}, {**cases[1], "success": False},
            {**cases[2], "success": False, "error": "HTTPStatusError"}]
    report = {"model": "example", "usd_per_million": {}, "results": rows}
    saved, pending = retry_selection(report, cases, report)
    assert pending == cases[2:]
    assert list(saved.values()) == rows
