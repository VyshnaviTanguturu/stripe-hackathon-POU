"""ProofOfUse FastAPI application."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

app = FastAPI(title="ProofOfUse", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -- Routers --
from app.routers import sdk, webhooks, agentnow, merchants, demo  # noqa: E402

app.include_router(sdk.router)
app.include_router(webhooks.router)
app.include_router(agentnow.router)
app.include_router(merchants.router)
app.include_router(demo.router)


@app.get("/api/health")
def health():
    return {"ok": True}
