"""The whole flow for one email: classify -> get facts -> draft -> (human or auto-send)."""
from src import db
from src.drafting.drafter import write_draft
from src.drafting.prompts import PROMPT_VERSION
from src.email.classifier import classify
from src.email.schemas import IncomingEmail
from src.feedback import autosend
from src.knowledge_client.client import KnowledgeUnavailable, search


async def process_email(email: IncomingEmail) -> dict:
    email_id = db.save_email(email.sender, email.subject, email.body)
    classification = await classify(email)

    facts, facts_available = [], True
    if classification.needs_knowledge and classification.search_query:
        try:
            facts = await search(classification.search_query)
        except KnowledgeUnavailable:
            facts_available = False  # the draft will say a human must check

    draft, lesson_version = await write_draft(email, classification, facts, facts_available)

    auto = autosend.allowed(classification.category, draft.confidence, draft.needs_human_reason)
    draft_id = db.save_draft(
        email_id=email_id, category=classification.category, topic=classification.topic,
        subject=draft.subject, body=draft.body, confidence=draft.confidence,
        sources=draft.sources_used, needs_human_reason=draft.needs_human_reason,
        status="auto_sent" if auto else "pending",
        review_needed=auto and autosend.needs_spot_check(),
        lesson_version=lesson_version, prompt_version=PROMPT_VERSION,
    )
    if auto:
        deliver(email.sender, draft.subject, draft.body)
    return db.get_draft(draft_id) # type: ignore


import os
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()

def deliver(to: str, subject: str, body: str) -> None:   #Send the email.
    message = EmailMessage()
    message["From"] = os.environ["EMAIL_ADDRESS"]
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
        smtp.login(
            os.environ["EMAIL_ADDRESS"],
            os.environ["EMAIL_PASSWORD"],
        )
        smtp.send_message(message)

    print(f"[SEND] to={to} subject={subject!r}")
