"""Serverless worker tick: the cron (and nothing else) calls POST /internal/tick."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool

from server.auth import SvcDep
from server.errors import ApiError

router = APIRouter(tags=["internal"], include_in_schema=False)

# Vercel caps a function at 300s; leave room for cold start and the response.
TICK_BUDGET_SECONDS = 240.0


@router.post("/internal/tick")
async def tick(request: Request, svc: SvcDep) -> dict:
    secret = svc.settings.cron_secret
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if not secret or scheme.lower() != "bearer" or not hmac.compare_digest(
            token.strip().encode(), secret.encode()):
        raise ApiError(401, "unauthorized", "Missing or invalid cron secret")
    result = await run_in_threadpool(svc.worker.run_tick, TICK_BUDGET_SECONDS)
    return {"ok": True, "data": result}
