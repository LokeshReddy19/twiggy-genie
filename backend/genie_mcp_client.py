import os
import json

from contextlib import asynccontextmanager

from dotenv import load_dotenv

from mcp import ClientSession

from mcp.client.streamable_http import (
    streamablehttp_client
)


load_dotenv()

MCP_URL = os.getenv(
    "MCP_URL",
    f"http://127.0.0.1:{os.getenv('PORT', '8000')}/mcp"
)


@asynccontextmanager
async def connect_mcp(token: str):

    headers = {
        "Authorization": f"Bearer {token}"
    }

    async with streamablehttp_client(
        MCP_URL,
        headers=headers,
        terminate_on_close=False
    ) as (read, write, _):

        async with ClientSession(
            read,
            write
        ) as session:

            await session.initialize()

            yield session


async def execute_tool(session, name, arguments):

    result = await session.call_tool(
        name,
        arguments=arguments
    )

    if result.isError:

        return {
            "error": " ".join(
                getattr(item, "text", "")
                for item in result.content
            )
        }

    if result.structuredContent is not None:

        data = result.structuredContent

    else:

        data = json.loads(
            result.content[0].text
        )

    if (
        isinstance(data, dict)
        and set(data.keys()) == {"result"}
        and isinstance(data["result"], dict)
    ):
        return data["result"]

    return data