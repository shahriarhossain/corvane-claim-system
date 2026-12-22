"""The fictional companies' systems, in one web service (AGT 001).

Deployed on Render's free plan (AGT 001 §4). Each company is mounted under its
own path with its own OpenAPI document, which Froda imports as a custom tool:

    /health                         wake-up / liveness, no key
    /insurance/openapi.json         Corvane Mutual's API description, no key
    /insurance/...                  Corvane's operations, X-API-Key required
    /insurance/admin/reset          restore seed data, X-API-Key required

Banking and healthcare are mounted the same way in phase 2.

The key comes from the ``SYSTEMS_API_KEY`` environment variable. It is entered
in Froda's custom-tool settings, never in the agent's config once the agent is
onboarded. Run locally with:

    uvicorn systems.app:app --port 8100
"""

from __future__ import annotations

import os
import secrets

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from systems.insurance import api as insurance

API_KEY = os.environ.get("SYSTEMS_API_KEY", "")
if not API_KEY:
    API_KEY = "local-dev-key"
    print("SYSTEMS_API_KEY is not set: using 'local-dev-key' (local use only).")

#: Paths anyone may read: the API descriptions and the docs pages.
_OPEN_SUFFIXES = ("/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc")


def _keyed(sub: FastAPI, reset) -> FastAPI:
    """Require X-API-Key on a company's API, and give it a reset endpoint."""

    @sub.middleware("http")
    async def require_key(request: Request, call_next):
        if not request.url.path.endswith(_OPEN_SUFFIXES):
            given = request.headers.get("x-api-key", "")
            if not secrets.compare_digest(given, API_KEY):
                return JSONResponse({"detail": "Missing or wrong X-API-Key."}, status_code=401)
        return await call_next(request)

    @sub.post("/admin/reset", include_in_schema=False)
    def _reset() -> dict[str, str]:
        reset()
        return {"status": "reset"}

    return sub


app = FastAPI(title="Fictional company systems (Froda testing)", docs_url=None, redoc_url=None)
app.mount("/insurance", _keyed(insurance.build_app(), insurance.reset))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
