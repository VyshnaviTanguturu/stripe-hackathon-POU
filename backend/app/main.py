"""ProofOfUse FastAPI application."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn

app = FastAPI(title="ProofOfUse", version="0.1.0")
#app=FastAPI(uvicor)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -- Routers --
from app.routers import sdk, webhooks, voicenow, merchants, demo  # noqa: E402

app.include_router(sdk.router)
app.include_router(webhooks.router)
app.include_router(voicenow.router)
app.include_router(merchants.router)
app.include_router(demo.router)


@app.get("/api/health")
def health():
    return {"ok": True}


# -- Frontend (production): serve the built React app from the same origin --
import os  # noqa: E402
from pathlib import Path  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402

_FRONTEND_DIST = Path(os.environ.get("FRONTEND_DIST", Path(__file__).resolve().parents[2] / "frontend" / "dist"))

if _FRONTEND_DIST.is_dir():
    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (_FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and _FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(_FRONTEND_DIST / "index.html")
