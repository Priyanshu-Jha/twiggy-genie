from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from app.auth import decode_access_token
from app.db import AsyncSessionLocal, init_db
from app.mcp_server import current_bearer_token, mcp
from app.models import User
from app.routers.auth import router as auth_router
from app.routers.commerce import router as commerce_router
from app.routers.chat import router as chat_router

mcp_app = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie API", version="0.3.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def mcp_bearer_auth_middleware(request: Request, call_next):
    if request.scope["path"] == "/mcp":
        request.scope["path"] = "/mcp/"
        request.scope["raw_path"] = b"/mcp/"

    if request.url.path == "/mcp" or request.url.path.startswith("/mcp/"):
        auth_header = request.headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            return JSONResponse(status_code=401, content={"detail": "Missing bearer token"})
        token = auth_header.split(" ", 1)[1].strip()
        try:
            user_id = decode_access_token(token)
        except HTTPException:
            return JSONResponse(status_code=401, content={"detail": "Invalid or expired token"})

        async with AsyncSessionLocal() as db:
            existing_user = (
                await db.execute(select(User.id).where(User.id == user_id))
            ).scalar_one_or_none()
        if not existing_user:
            return JSONResponse(status_code=401, content={"detail": "User not found"})

        ctx_token = current_bearer_token.set(token)
        try:
            return await call_next(request)
        finally:
            current_bearer_token.reset(ctx_token)

    return await call_next(request)


app.include_router(auth_router)
app.include_router(commerce_router)
app.include_router(chat_router)
app.mount("/mcp", mcp_app)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
