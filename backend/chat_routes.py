from fastapi import HTTPException
from groq import RateLimitError
import asyncio
from fastapi.responses import StreamingResponse
from sse_utils import SSE_HEADERS, sse_event
from fastapi import (
    APIRouter,
    Depends
)

from fastapi.security import HTTPAuthorizationCredentials

from database import SessionLocal

from auth import (
    bearer_scheme,
    authentication_error,
    get_user_from_token
)

from chat_schemas import ChatRequest

from chat_controller import process_chat


router = APIRouter(
    prefix="/api/chat",
    tags=["Genie AI Agent"]
)


def get_authenticated_identity(
    credentials: HTTPAuthorizationCredentials = Depends(
        bearer_scheme
    )
):

    if credentials is None:

        raise authentication_error()

    token = credentials.credentials

    with SessionLocal() as db:

        user = get_user_from_token(
            token,
            db
        )

        return str(user.id), token


async def chat_with_limits(*args, **kwargs):
    # MCP may wrap the provider error in a task group.
    try:
        return await process_chat(*args, **kwargs)
    except* RateLimitError as exc:
        raise HTTPException(429, "Groq chat quota reached. Check your cart before retrying later.") from exc


@router.post("")
async def chat(
    data: ChatRequest,
    identity=Depends(
        get_authenticated_identity
    )
):

    user_id, token = identity

    return await chat_with_limits(
        user_id,
        token,
        data
    )

@router.post("/stream")
async def chat_stream(data: ChatRequest, identity=Depends(get_authenticated_identity)):
    user_id, token = identity

    async def generate():
        queue = asyncio.Queue(maxsize=128)

        async def emit(event, payload):
            await queue.put((event, payload))

        async def worker():
            try:
                result = await chat_with_limits(user_id, token, data, emit=emit)
                await emit("done", result)
            except HTTPException as exc:
                await emit("error", {"message": exc.detail, "status": exc.status_code})
            except Exception:
                await emit("error", {
                    "message": "Chat interrupted. Check your cart or order history before retrying."
                })

        task = asyncio.create_task(worker())
        try:
            while True:
                try:
                    event, payload = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield sse_event(event, payload)
                if event in ("done", "error"):
                    break
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return StreamingResponse(generate(), media_type="text/event-stream", headers=SSE_HEADERS)
