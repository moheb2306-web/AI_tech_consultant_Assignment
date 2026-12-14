"""Shapes for emails and for what Claude returns when it sorts them."""
from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["how_to", "new_project", "refund", "complaint", "quote", "follow_up", "other"]


class IncomingEmail(BaseModel):
    sender: str
    subject: str
    body: str


class Classification(BaseModel):
    category: Category
    topic: str = Field(description="The subject in 2 to 4 words, for example 'password reset'")
    urgency: Literal["low", "normal", "high"]
    needs_knowledge: bool = Field(description="True if the reply needs facts about the product")
    search_query: str = Field(description="A short search for the help center. Empty if no facts are needed")
