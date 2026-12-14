"""Data shapes: what the API accepts and returns, and what Claude must return."""
from pydantic import BaseModel, Field


# ---------- API ----------
class AskRequest(BaseModel):
    question: str = Field(min_length=3)


class Source(BaseModel):
    title: str
    url: str
    image_url: str | None = None


class AskResponse(BaseModel):
    answer: str
    answered: bool
    sources: list[Source]
    task_id: int | None = None  # set when a human expert has been asked


class SearchHit(BaseModel):
    title: str
    url: str
    text: str
    kind: str  # text | image | expert
    image_url: str | None
    score: float


class ExpertAnswer(BaseModel):
    answer: str = Field(min_length=3)


# ---------- What Claude returns ----------
class AnswerDraft(BaseModel):
    answerable: bool = Field(description="False if the excerpts do not contain the answer")
    answer: str = Field(description="Short plain-English answer. Empty if not answerable")
    used_urls: list[str] = Field(description="URLs of the excerpts the answer is based on")


class ImageNote(BaseModel):
    description: str = Field(description="What the screenshot shows, in 1 to 3 sentences")
    visible_text: str = Field(description="Important words, menu names and buttons visible in the image")
