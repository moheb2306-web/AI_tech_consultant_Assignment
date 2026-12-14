"""All settings in one place."""
import os

from dotenv import load_dotenv

load_dotenv()

KNOWLEDGE_API_URL = os.getenv("KNOWLEDGE_API_URL", "http://localhost:8001")
DB_PATH = os.getenv("INBOX_DB_PATH", "inbox.db")

FAST_MODEL = os.getenv("FAST_MODEL", "claude-haiku-5-5")    # sorting emails
SMART_MODEL = os.getenv("SMART_MODEL", "claude-sonnet-5-5")  # writing drafts and learning
# USD per 1 million tokens: (input, output).
# 🔴 YOUR WORK: copy the real prices from the Anthropic pricing page. These are placeholders.
PRICES = {FAST_MODEL: (1.0, 5.0), SMART_MODEL: (3.0, 15.0)}

# --- Company voice ---
# 🔴 YOUR WORK: describe the voice of the company you pretend to work for.
COMPANY_VOICE = (
    "Friendly and calm. Short sentences, plain English, no jargon. "
    "Greet the customer by first name. Sign off with 'Best regards, The Support Team'."
)

# --- When may an email go out without a human? ---
AUTO_SEND_AFTER = 20      # this many drafts in a row sent unchanged
UNCHANGED_RATIO = 0.98    # similarity at or above this = "not changed"
REWRITE_RATIO = 0.50      # below this the human wrote their own reply
MIN_CONFIDENCE_TO_AUTO = 0.85
SPOT_CHECK_RATE = 0.20    # share of auto-sent emails a human checks afterwards
# Money and relationship topics always need a human.
# 🔴 YOUR WORK: decide if this list is right for your company.
NEVER_AUTO = {"refund", "complaint", "new_project", "quote"}

# --- Learning ---
LEARN_EVERY = 5           # learn after this many new human edits in one category
