"""Data shapes passed between the agents. Every agent returns one of these."""
from typing import Literal

from pydantic import BaseModel, Field


# ---------- Agent 1: Extractor ----------
class Requirement(BaseModel):
    text: str = Field(description="What the client wants, as one exact sentence")
    quote: str = Field(description="A short quote from the transcript that proves it")
    vague: bool = Field(description="True if developers could not build it without more detail")
    status: Literal["wanted", "deferred", "dropped"] = Field(
        description="deferred = 'later / not now'. dropped = the client no longer wants it"
    )


class Extraction(BaseModel):
    requirements: list[Requirement]
    open_questions: list[str] = Field(description="Questions a senior consultant would ask the client")


# ---------- Agent 2: Scoper ----------
class ScopeItem(BaseModel):
    id: str = Field(description="S1, S2, S3 ... Stays the same across meetings for the same item")
    title: str
    description: str = Field(description="What exactly will be delivered")
    acceptance: str = Field(description="How we know it is done")
    in_scope: bool = True
    # Filled by Agent 3 (product checker):
    solution: Literal["setting", "custom_code", "unknown"] = "unknown"
    setting_source: str | None = None
    solution_note: str = ""


class ScopeOfWork(BaseModel):
    summary: str
    items: list[ScopeItem]
    out_of_scope: list[str] = Field(description="Things discussed but not part of this project")
    assumptions: list[str]


# ---------- Agent 3: Product checker ----------
class SettingCheck(BaseModel):
    solution: Literal["setting", "custom_code"]
    setting_source: str | None = Field(description="URL of the excerpt that proves a setting can do it")
    note: str = Field(description="One sentence: which setting, or why custom code is needed")


# ---------- Agent 4: Estimator ----------
class TaskEstimate(BaseModel):
    item_id: str
    task: str
    hours_low: float = Field(ge=0)
    hours_high: float = Field(ge=0)
    reason: str


class Estimate(BaseModel):
    tasks: list[TaskEstimate]


# ---------- Agent 5: Proposal writer ----------
class ProposalText(BaseModel):
    markdown: str = Field(description="The proposal text. No prices and no hours")


# ---------- Scope diff ----------
class ChangedItem(BaseModel):
    id: str
    title: str
    changes: dict[str, tuple[str, str]]  # field -> (before, after)


class ScopeDiff(BaseModel):
    changed: list[ChangedItem] = []
    new: list[ScopeItem] = []
    removed: list[ScopeItem] = []
    unchanged: list[str] = []
    extra_quote_ids: list[str] = []  # new work after approval: must be quoted extra
    extra_hours_low: float = 0
    extra_hours_high: float = 0
