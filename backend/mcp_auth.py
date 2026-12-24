from contextvars import ContextVar

import httpx
from fastapi import APIRouter, Depends
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from auth import get_current_user
from models import User


router = APIRouter()

current_token: ContextVar[str | None] = ContextVar(
    "current_token",
    default=None
)


@router.get("/internal/mcp/verify", include_in_schema=False)
def verify_mcp_user(user: User = Depends(get_current_user)):
    return {
        "authenticated": True,
        "user_id": str(user.id)
    }


def get_mcp_token() -> str:
    token = current_token.get()

    if token is None:
        raise ValueError("Authentication required")

    return token


class MCPAuthMiddleware:

    def __init__(self, app: ASGIApp, commerce_app: ASGIApp):
        self.app = app
        self.commerce_app = commerce_app

    async def _respond(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        status_code: int,
        detail: str
    ) -> None:
        headers = (
            {"WWW-Authenticate": "Bearer"}
            if status_code == 401
            else {}
        )
        response = JSONResponse(
            status_code=status_code,
            content={"detail": detail},
            headers=headers
        )
        await response(scope, receive, send)

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        authorization = request.headers.get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        token = token.strip()

        if scheme.casefold() != "bearer" or not token:
            await self._respond(
                scope,
                receive,
                send,
                401,
                "Bearer token required"
            )
            return

        transport = httpx.ASGITransport(
            app=self.commerce_app,
            raise_app_exceptions=False
        )
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://twiggy.internal"
        ) as client:
            verification = await client.get(
                "/internal/mcp/verify",
                headers={"Authorization": f"Bearer {token}"}
            )

        if verification.status_code == 401:
            await self._respond(
                scope,
                receive,
                send,
                401,
                "Invalid or expired token"
            )
            return

        if verification.status_code != 200:
            await self._respond(
                scope,
                receive,
                send,
                503,
                "Authentication verification unavailable"
            )
            return

        context_token = current_token.set(token)

        try:
            await self.app(scope, receive, send)
        finally:
            current_token.reset(context_token)
