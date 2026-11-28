import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from backend.database import init_db, get_db_connection
from backend.services.importer import CSVImportService
from backend.services.comparison import ReconciliationService
from backend.api.routes import router as api_router

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _resolve_csv(filename: str) -> str:
    data_path = os.path.join(BASE_DIR, "data", filename)
    if os.path.exists(data_path):
        return data_path
    return os.path.join(BASE_DIR, filename)


def seed_initial_data_if_empty() -> None:
    """Populate SQLite with sample CSVs and reconciliation results on first boot."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) AS cnt FROM import_batches")
    has_data = cursor.fetchone()["cnt"] > 0
    conn.close()

    if has_data:
        return

    loc_file = _resolve_csv("locations.csv")
    a_file = _resolve_csv("system_a.csv")
    b_file = _resolve_csv("system_b.csv")

    if os.path.exists(loc_file) and os.path.exists(a_file) and os.path.exists(b_file):
        summary = CSVImportService().import_all(loc_file, a_file, b_file)
        ReconciliationService().run_reconciliation(batch_id=summary["batch_id"])


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    seed_initial_data_if_empty()
    yield


# Ensure schema exists even if imported directly without ASGI lifespan
init_db()

app = FastAPI(
    title="AdosX Data Reconciliation Engine",
    description="Full-stack multi-tenant data reconciliation application",
    version="1.0.0",
    lifespan=lifespan,
)

# Enable CORS for local Vite dev server if running separately
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routes
app.include_router(api_router)

# Path to static frontend
FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
STATIC_INDEX = os.path.join(FRONTEND_DIR, "index.html")

@app.get("/", response_class=HTMLResponse)
def serve_index():
    if os.path.exists(STATIC_INDEX):
        with open(STATIC_INDEX, "r", encoding="utf-8") as f:
            return f.read()
    return "<h1>AdosX Reconciliation Engine Backend is running. Frontend index.html not found.</h1>"

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)
