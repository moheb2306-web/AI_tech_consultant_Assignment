"""The Knowledge Brain API. Run:  uvicorn app.main:app --port 8001"""
import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import chat, config, db
from app.models import AskRequest, AskResponse, ExpertAnswer, SearchHit
from ingestion import sync
from retrieval.index import search

logging.basicConfig(level=logging.INFO)
STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    daily = asyncio.create_task(sync.daily_loop()) if config.DAILY_SYNC else None
    yield
    if daily:
        daily.cancel()


app = FastAPI(title="Knowledge Brain", version="1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health():
    return {"status": "ok", **db.page_counts()}


@app.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest):
    return await chat.answer_question(request.question)


@app.get("/search", response_model=list[SearchHit])
def search_articles(q: str, k: int = 4):
    return [SearchHit(**hit.__dict__) for hit in search(q, k)]


@app.post("/ingest/sync", status_code=202)
def start_sync(background: BackgroundTasks):
    if sync.is_running():
        raise HTTPException(409, "A sync is already running")
    background.add_task(sync.sync_once)
    return {"status": "started"}


@app.get("/ingest/status")
def ingest_status():
    return {**db.page_counts(), "sync_running": sync.is_running()}


@app.get("/tasks")
def list_tasks(status: str = "open"):
    return [dict(row) for row in db.list_tasks(status)]


@app.post("/tasks/{task_id}/answer")
def answer_task(task_id: int, body: ExpertAnswer):
    if not chat.save_expert_answer(task_id, body.answer):
        raise HTTPException(404, "No such task")
    return {"status": "saved"}
