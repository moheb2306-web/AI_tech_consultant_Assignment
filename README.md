# AI Tech Consultant

One system, three connected services. Tasks 2 and 3 call Task 1 over its API.

| Folder | What it does | Port |
|---|---|---|
| `task1-knowledge-brain` | Reads a public help center (text + screenshots), stays fresh daily, answers questions with sources, asks a human expert when it does not know | 8001 |
| `task2-inbox-agent` | Sorts customer emails, drafts replies using Task 1, learns from human edits, auto-sends safe kinds after 20 unchanged drafts | 8002 |
| `task3-meeting-to-scope` | Five agents turn meeting transcripts into a scope, estimate and proposal; a follow-up meeting shows what changed and what to quote extra | 8003 |

Everything is Python (FastAPI, async, typed). Claude is used through the Anthropic API.

## Run it

```
pip install -r requirements.txt
copy .env.example .env        (Mac/Linux: cp .env.example .env)   then add your ANTHROPIC_API_KEY
python run_all.py
```

Open the three screens:
- http://localhost:8001 chat with the Knowledge Brain (first start crawls the help center slowly, about 1 request per second)
- http://localhost:8002 review drafts, edit, send
- http://localhost:8003 paste a transcript, review, approve

Docs for the API: `http://localhost:8001/docs` and `shared-docs/task1-api.md`.

## Test, measure and write the documents (automatic)

```
python make_docs.py              # tests + evals (with a key) + writes DESIGN.md, EVALS.md, AI_LOG.md
python make_docs.py --skip-evals # tests only, no Claude calls, no cost
```

- Tests: every agent has its own tests with Claude faked (`tests/test_each_agent.py` in each task). Run one task by hand with `cd task1-knowledge-brain && pytest`.
- Evals: real Claude calls on each case with two model setups. Needs `ANTHROPIC_API_KEY` in `.env`.
- `AI_LOG.md` is written from your own chat export. Put it in `shared-docs/chat_export/` first. Quotes are checked word for word.
- More test cases: `python -m evaluation.make_questions 20` (Task 1, after the crawl), `python -m evaluation.make_transcripts 9` (Task 3).
- Tests of the generator itself: `python -m pytest test_make_docs.py`.

Nothing in the generated files is invented: a number that was not measured shows as "not run".
