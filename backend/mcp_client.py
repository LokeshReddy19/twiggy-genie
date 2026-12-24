from typing import Any

import httpx
from starlette.types import ASGIApp

from mcp_auth import get_mcp_token


commerce_app: ASGIApp | None = None


def configure_commerce_app(app: ASGIApp) -> None:
    global commerce_app
    commerce_app = app


async def call_commerce_api(
    method: str,
    endpoint: str,
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None
) -> dict[str, Any]:
    if commerce_app is None:
        raise RuntimeError("Commerce API is not configured")

    token = get_mcp_token()
    transport = httpx.ASGITransport(app=commerce_app, raise_app_exceptions=False)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://twiggy.internal",
        headers={"Authorization": f"Bearer {token}"}
    ) as client:
        response = await client.request(
            method=method,
            url=endpoint,
            params=params,
            json=data
        )

    try:
        result = response.json()
    except ValueError as error:
        raise ValueError("Commerce API returned invalid JSON") from error

    if response.status_code >= 400:
        detail = (
            result.get("detail", "Request failed")
            if isinstance(result, dict)
            else result
        )
        if response.status_code == 422:
            detail = "Invalid commerce arguments"
        raise ValueError(
            f"Commerce API request failed ({response.status_code}): {detail}"
        )

    if isinstance(result, list):
        return {"results": result}

    if not isinstance(result, dict):
        raise ValueError("Commerce API returned an unexpected response")

    return result
