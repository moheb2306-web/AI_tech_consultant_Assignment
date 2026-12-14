"""The Meeting-to-Scope API. Run:  uvicorn app.main:app --port 8003"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from agents.pipeline import run_meeting
from app import db

logging.basicConfig(level=logging.INFO)
STATIC = Path(__file__).parent / "static"


class NewProject(BaseModel):
    name: str = Field(min_length=1)


class NewMeeting(BaseModel):
    title: str = Field(min_length=1)
    transcript: str = Field(min_length=20)


class ProposalEdit(BaseModel):
    proposal: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    yield


app = FastAPI(title="Meeting to Scope", version="1.0", lifespan=lifespan)


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/projects")
def projects():
    return db.list_projects()


@app.post("/projects")
def new_project(body: NewProject):
    return {"id": db.create_project(body.name)}


@app.post("/projects/{project_id}/meetings")
async def add_meeting(project_id: int, body: NewMeeting):
    """Read a transcript and create a new version. It waits for a human to approve it."""
    if not db.project_exists(project_id):
        raise HTTPException(404, "No such project")
    return {"version_id": await run_meeting(project_id, body.title, body.transcript)}


@app.get("/projects/{project_id}/versions")
def versions(project_id: int):
    return db.list_versions(project_id)


@app.get("/versions/{version_id}")
def version(version_id: int):
    found = db.get_version(version_id)
    if not found:
        raise HTTPException(404, "No such version")
    return found


@app.put("/versions/{version_id}/proposal")
def edit_proposal(version_id: int, body: ProposalEdit):
    """A human can fix the proposal text before approving."""
    db.update_proposal(version_id, body.proposal)
    return {"status": "saved"}


@app.post("/versions/{version_id}/approve")
def approve(version_id: int):
    db.set_status(version_id, "approved")
    return {"status": "approved"}


@app.post("/versions/{version_id}/reject")
def reject(version_id: int):
    db.set_status(version_id, "rejected")
    return {"status": "rejected"}


@app.get("/client/{version_id}/proposal")
def client_proposal(version_id: int):
    """What the client may see. Nothing is shown until a human has approved it."""
    found = db.get_version(version_id)
    if not found or found["status"] != "approved":
        raise HTTPException(403, "This proposal has not been approved yet")
    return {"proposal": found["proposal"]}
