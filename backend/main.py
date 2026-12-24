import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Route
from starlette.types import Receive, Scope, Send

from sqlalchemy import text
from sqlalchemy.orm import Session

from abuse_limits import DemoLimits
from database import get_db
from auth_routes import router as auth_router
from commerce_routes import router as commerce_router
from cart_routes import router as cart_router
from order_routes import router as order_router
from chat_routes import router as chat_router
from preference_routes import router as preference_router
from voice_routes import router as voice_router
from mcp_auth import MCPAuthMiddleware, router as mcp_auth_router
from mcp_client import configure_commerce_app
from mcp_server import mcp


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    async with mcp.session_manager.run():
        yield


mcp_app = mcp.streamable_http_app()

app = FastAPI(
    title="Twiggy Genie API",
    description="AI-powered food ordering platform",
    version="1.0.0",
    lifespan=lifespan
)


app.add_middleware(DemoLimits)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip().rstrip("/") for origin in os.getenv(
        "FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",") if origin.strip() and origin.strip() != "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# Register authentication routes
app.include_router(auth_router)
app.include_router(commerce_router)
app.include_router(cart_router)
app.include_router(order_router)
app.include_router(mcp_auth_router)
app.include_router(chat_router)
app.include_router(preference_router)
app.include_router(voice_router)


@app.get("/")
def home():

    return {
        "message": "Welcome to Twiggy Genie API"
    }


@app.get("/api/health")
def health_check():

    return {
        "status": "healthy"
    }


@app.get("/api/db-health")
def database_health(db: Session = Depends(get_db)):

    try:

        db.execute(text("SELECT 1"))

        return {
            "status": "connected",
            "database": "Neon"
        }

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Neon database connection failed"
        )


class MCPTransport:

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send
    ) -> None:
        mcp_scope = dict(scope)
        mcp_scope["path"] = "/"
        mcp_scope["raw_path"] = b"/"
        mcp_scope["root_path"] = ""
        await mcp_app(mcp_scope, receive, send)


configure_commerce_app(app)

protected_mcp_app = MCPAuthMiddleware(
    app=MCPTransport(),
    commerce_app=app
)
app.router.routes.append(
    Route(
        "/mcp",
        endpoint=protected_mcp_app,
        methods=["GET", "POST", "DELETE"]
    )
)
