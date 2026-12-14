"""All settings in one place. Change them with environment variables or the .env file."""
import os

from dotenv import load_dotenv

load_dotenv()

# --- Where to read from ---
SITEMAP_URL = os.getenv("SITEMAP_URL", "https://support.brilliantdirectories.com/support/sitemap.xml")
# Only keep sitemap URLs that contain this text. Empty means keep everything.
URL_MUST_CONTAIN = os.getenv("URL_MUST_CONTAIN", "/solutions/articles/")

# --- Storage ---
DB_PATH = os.getenv("DB_PATH", "brain.db")

# --- Models ---
FAST_MODEL = os.getenv("FAST_MODEL", "claude-haiku-5-5")    # cheap: image notes
SMART_MODEL = os.getenv("SMART_MODEL", "claude-sonnet-5-5")  # strong: final answers
# Price in USD per 1 million tokens: (input, output).
PRICES = {FAST_MODEL: (0.10, 0.50), SMART_MODEL: (2.0, 10.0)}

# --- Polite crawling ---
CRAWLER_CONTACT = os.getenv("CRAWLER_CONTACT", "your-email@example.com")
USER_AGENT = f"AITechConsultantBot/1.0 (student project; {CRAWLER_CONTACT})"
CRAWL_DELAY_SECONDS = float(os.getenv("CRAWL_DELAY_SECONDS", "1.0"))  # wait before each request
CRAWL_CONCURRENCY = int(os.getenv("CRAWL_CONCURRENCY", "2"))          # at most 2 requests at once
MAX_RETRIES = 3
BATCH_SIZE = 20             # pages handled per batch; progress is saved after each page
MAX_IMAGES_PER_ARTICLE = 8  # keeps image cost under control

# --- Answering ---
TOP_K = 5
# Below this match score we say "I don't know" instead of guessing.
MIN_SCORE = 0.08

# --- Daily check ---
DAILY_SYNC = os.getenv("DAILY_SYNC", "true").lower() == "true"
