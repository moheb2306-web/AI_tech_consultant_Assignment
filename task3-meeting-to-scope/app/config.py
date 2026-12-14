"""All settings in one place."""
import os

from dotenv import load_dotenv

load_dotenv()

KNOWLEDGE_API_URL = os.getenv("KNOWLEDGE_API_URL", "http://localhost:8001")
DB_PATH = os.getenv("SCOPE_DB_PATH", "scope.db")

FAST_MODEL = os.getenv("FAST_MODEL", "claude-haiku-5-5")    # reading transcripts, checking settings
SMART_MODEL = os.getenv("SMART_MODEL", "claude-sonnet-5-5")  # scope, estimates, proposal
# USD per 1 million tokens: (input, output).
# 🔴 YOUR WORK: copy the real prices from the Anthropic pricing page. These are placeholders.
PRICES = {FAST_MODEL: (1.0, 5.0), SMART_MODEL: (3.0, 15.0)}

# Long transcripts are cut into pieces of about this many characters.
CHUNK_CHARS = 12_000
OVERLAP_LINES = 3  # each piece repeats the last lines of the one before it, so nothing is cut mid-thought

# 🔴 YOUR WORK: set the hourly rate and currency of the company you pretend to work for.
HOURLY_RATE = 40
CURRENCY = "USD"
