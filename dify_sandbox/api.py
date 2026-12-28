import asyncio
import json
import os
import secrets

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import runner

app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
workers = asyncio.Semaphore(int(os.getenv("MAX_WORKERS", "4")))
pending = 0
MAX_REQUESTS = int(os.getenv("MAX_REQUESTS", "50"))
PREFIX = "/v1/sandbox"
LIST_PACKAGES = """
import importlib.metadata as metadata, json
print(json.dumps([dict(name=d.name, version=d.version) for d in metadata.distributions()]))
"""


def reply(data=None, message="success", status=200):
    return JSONResponse(dict(code=0 if status == 200 else -status,
                             message=message, data=data), status_code=status)


@app.get("/health")
async def health():
    return "ok"


async def dispatch(request, action):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 1024 * 1024:
            return reply(None, "request too large", 413)
        body.extend(chunk)
    try:
        payload = json.loads(body) if body else dict(request.query_params)
    except (ValueError, RecursionError):
        return reply(None, "invalid JSON", 400)
    if not isinstance(payload, dict):
        return reply(None, "expected object", 400)
    language = payload.get("language")
    if action != "run":
        if language != "python3":
            return reply(None, "unsupported language", 400)
        result = await runner.run("python3", LIST_PACKAGES)
        if result["exit_code"]:
            raise runner.SandboxError("dependency inspection failed")
        return reply({"dependencies": json.loads(result["stdout"])})

    if language not in ("python3", "nodejs"):
        return reply(None, "unsupported language", 400)
    if payload.get("enable_network") or payload.get("preload"):
        return reply(None, "network and preload disabled", 400)
    code = payload.get("code")
    if not isinstance(code, str) or not code:
        return reply(None, "code required", 400)
    try:
        code.encode()
    except UnicodeError:
        return reply(None, "invalid code encoding", 400)
    return reply(await runner.run(language, code))


@app.post(PREFIX + "/run")
@app.get(PREFIX + "/dependencies")
@app.get(PREFIX + "/dependencies/refresh")
@app.post(PREFIX + "/dependencies/update")
async def sandbox(request: Request):
    global pending
    key = os.getenv("API_KEY", "").encode()
    if not key or not secrets.compare_digest(key, request.headers.get("X-Api-Key", "").encode()):
        return reply(None, "unauthorized", 401)
    action = request.url.path.split("/")[-1]
    if action == "update":
        return reply(None, "rebuild the worker image to update dependencies", 409)
    if pending >= MAX_REQUESTS:
        return reply(None, "busy", 429)
    pending += 1
    try:
        async with workers:
            async with asyncio.timeout(runner.TIMEOUT + 15):
                return await dispatch(request, action)
    except (runner.SandboxError, TimeoutError, OSError):
        return reply(None, "isolated execution failed", 503)
    finally:
        pending -= 1
