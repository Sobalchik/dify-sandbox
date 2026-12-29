import asyncio
import json
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import runner
from .protocol import extract_job

app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
workers = asyncio.Semaphore(int(os.getenv("MAX_WORKERS", "4")))
pending = 0
MAX_REQUESTS = int(os.getenv("MAX_REQUESTS", "50"))


def reply(data=None, message="success", status=200):
    return JSONResponse(
        {"code": 0 if status == 200 else -status, "message": message, "data": data},
        status_code=status,
    )


@app.get("/health")
async def health():
    return "ok"


async def dispatch(request):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 1024 * 1024:
            return reply(None, "request too large", 413)
        body.extend(chunk)
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        return reply(None, "invalid JSON", 400)
    if not isinstance(payload, dict):
        return reply(None, "expected object", 400)
    try:
        job = extract_job(payload)
    except (TypeError, ValueError, RecursionError):
        return reply(None, "expected a Dify Jinja2 template", 400)
    return reply(await runner.run(job))


@app.post("/v1/sandbox/run")
async def sandbox(request: Request):
    global pending
    if pending >= MAX_REQUESTS:
        return reply(None, "busy", 429)
    pending += 1
    try:
        async with workers:
            async with asyncio.timeout(runner.TIMEOUT + 15):
                return await dispatch(request)
    except (runner.SandboxError, TimeoutError, OSError):
        return reply(None, "isolated execution failed", 503)
    finally:
        pending -= 1
