"""The Inbox Agent API. Run:  uvicorn src.main:app --port 8002"""
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src import db
from src.email.inbox import deliver, process_email
from src.email.schemas import IncomingEmail
from src.feedback import tracker

logging.basicConfig(level=logging.INFO)
HERE = Path(__file__).parent


class FinalText(BaseModel):
    final_text: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    yield


app = FastAPI(title="Inbox Agent", version="1.0", lifespan=lifespan)


@app.get("/")
def home():
    return FileResponse(HERE / "static" / "index.html")


@app.post("/emails")
async def new_email(email: IncomingEmail):
    return await process_email(email)


@app.post("/emails/load-samples")
async def load_samples(limit: int = 5):
    """Demo helper: push the first few sample emails through the agent."""
    samples = json.loads((HERE / "evaluation" / "emails.json").read_text(encoding="utf-8"))
    return [await process_email(IncomingEmail(**{k: s[k] for k in ("sender", "subject", "body")})) for s in samples[:limit]]


@app.get("/drafts")
def pending_drafts():
    return db.list_drafts("d.status = 'pending'")


@app.get("/reviews")
def spot_checks():
    return db.list_drafts("d.status = 'auto_sent' AND d.review_needed = 1")


@app.post("/drafts/{draft_id}/send")
async def send(draft_id: int, body: FinalText):
    """The human sends the draft (maybe edited, maybe fully rewritten)."""
    draft = db.get_draft(draft_id)
    if not draft or draft["status"] != "pending":
        raise HTTPException(404, "No pending draft with this id")
    deliver(draft["sender"], draft["subject"], body.final_text)
    return await tracker.record_outcome(draft_id, body.final_text)


@app.post("/drafts/{draft_id}/review")
async def review(draft_id: int, body: FinalText):
    """A human checks an auto-sent email. Send the text you would have sent."""
    draft = db.get_draft(draft_id)
    if not draft or draft["status"] != "auto_sent":
        raise HTTPException(404, "No auto-sent draft with this id")
    return await tracker.record_outcome(draft_id, body.final_text)


@app.post("/drafts/{draft_id}/flag")
def flag(draft_id: int):
    if not db.get_draft(draft_id):
        raise HTTPException(404, "No such draft")
    tracker.flag_bad(draft_id)
    return {"status": "auto-send switched off for this category"}


@app.get("/stats")
def stats():
    return db.stats()


@app.post("/lessons/{category}/rollback")
def rollback(category: str):
    return {"active_version": db.rollback_lesson(category)}
