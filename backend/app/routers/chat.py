import asyncio
import json
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from app.agent.runner import stream_agent_turn
from app.auth import get_current_user
from app.db import AsyncSessionLocal, get_db
from app.guardrails import GuardrailError
from app.models import User
from app.services import orders as order_svc

router = APIRouter(prefix="/api", tags=["chat"])
bearer_scheme = HTTPBearer(auto_error=False)


class ChatRequest(BaseModel):
    messages: list[dict]


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    user: User = Depends(get_current_user),
):
    token = credentials.credentials if credentials else ""

    async def event_gen():
        try:
            async for event in stream_agent_turn(user, token, payload.messages):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@router.get("/orders/{order_id}/stream")
async def order_status_stream(
    order_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        initial = await order_svc.track_order(db, user, order_id)
    except GuardrailError as err:
        raise HTTPException(status_code=404, detail=err.message)

    async def event_gen():
        last_status = None
        yield f"data: {json.dumps(initial)}\n\n"
        last_status = initial["status"]
        while last_status not in ("DELIVERED", "CANCELLED"):
            if await request.is_disconnected():
                break
            await asyncio.sleep(3)
            if await request.is_disconnected():
                break
            async with AsyncSessionLocal() as session:
                current = await order_svc.track_order(session, user, order_id)
            if current["status"] != last_status:
                last_status = current["status"]
                yield f"data: {json.dumps(current)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")
