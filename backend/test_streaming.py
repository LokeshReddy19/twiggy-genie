import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessageChunk

import chat_routes
import order_routes


def events(response):
    return [(frame.splitlines()[0][7:], json.loads(frame.splitlines()[1][6:]))
            for frame in response.text.split("\n\n") if frame.startswith("event:")]


class StreamTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(chat_routes.router)
        app.include_router(order_routes.router)
        app.dependency_overrides[chat_routes.get_authenticated_identity] = lambda: ("owner", "jwt")
        self.client = TestClient(app)

    def test_agent_stream(self):
        @asynccontextmanager
        async def connect(_token):
            yield SimpleNamespace(list_tools=AsyncMock(return_value=SimpleNamespace(
                tools=[SimpleNamespace(name="view_cart", description="", inputSchema={})]
            )))

        async def chunks(messages):
            if messages[-1].type == "tool":
                yield AIMessageChunk(content="Empty")
                yield AIMessageChunk(content=" cart")
            else:
                yield AIMessageChunk(content="Checking", tool_calls=[
                    {"name": "view_cart", "args": {}, "id": "abc"}
                ])

        llm = Mock()
        llm.bind_tools.return_value.astream = chunks
        with (
            patch("genie_agent.connect_mcp", connect),
            patch("genie_agent.get_llm", return_value=llm),
            patch("genie_agent.execute_tool", AsyncMock(return_value={"items": []})),
            patch("chat_controller.get_preference_memory", AsyncMock(return_value={})),
            patch("chat_controller.load_conversation", return_value={
                "session_id": "s", "state": {}, "history": []}),
            patch("chat_controller.save_conversation") as save,
        ):
            response = self.client.post("/api/chat/stream", json={"message": "View cart"})
        frames = events(response)
        self.assertEqual([name for name, _ in frames], [
            "session", "draft_reset", "delta", "draft_reset", "tool_start",
            "tool_end", "draft_reset", "delta", "delta", "done"])
        self.assertEqual(frames[-1][1]["answer"], "Empty cart")
        self.assertEqual(frames[5][1], {"call_id": "abc", "tool": "view_cart", "success": True})
        save.assert_called_once()

    def test_second_confirmation_stays_private(self):
        @asynccontextmanager
        async def connect(_token):
            yield None

        with (
            patch("chat_controller.get_preference_memory", AsyncMock(return_value={})),
            patch("chat_controller.load_conversation", return_value={
                "session_id": "s", "state": {"pending_confirmation": "private1"}, "history": []}),
            patch("chat_controller.consume_pending_confirmation", return_value=True),
            patch("chat_controller.connect_mcp", connect),
            patch("chat_controller.execute_tool", AsyncMock(return_value={
                "confirmation_id": "private2", "total_amount": 2200})) as place,
            patch("chat_controller.save_conversation"),
        ):
            response = self.client.post("/api/chat/stream", json={"message": "yes"})
        place.assert_awaited_once()
        self.assertNotIn("private", response.text)
        self.assertTrue(events(response)[-1][1]["awaiting_confirmation"])

    def test_failure_does_not_replay(self):
        with patch("chat_routes.process_chat", side_effect=RuntimeError("private")) as chat:
            response = self.client.post("/api/chat/stream", json={"message": "yes"})
        chat.assert_awaited_once()
        self.assertEqual(events(response)[0][0], "error")
        self.assertNotIn("private", response.text)

    def test_order_access(self):
        with patch("order_routes.track_order", side_effect=HTTPException(404)) as track:
            response = self.client.get("/api/orders/other/events")
        self.assertEqual(track.call_args.args[1:], ("owner", "other"))
        self.assertEqual(response.status_code, 404)

    def test_order_changes_only(self):
        with (
            patch("order_routes.track_order", side_effect=[
                {"status": s} for s in ("PLACED", "PLACED", "PREPARING", "DELIVERED")]),
            patch("order_routes.asyncio.sleep", AsyncMock()),
        ):
            response = self.client.get("/api/orders/id/events")
        self.assertEqual([data["status"] for _, data in events(response)],
                         ["PLACED", "PREPARING", "DELIVERED"])
