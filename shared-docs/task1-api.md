# Knowledge Brain API (Task 1)

Base URL: `http://localhost:8001`. Interactive docs: `/docs`.
Task 2 and Task 3 call this API. They never import Task 1 code.

## POST /ask
Get a written answer with sources. Use it when a human-style answer is enough.

Request: `{"question": "How do I add a payment gateway?"}`

Response:
```json
{
  "answer": "1. Open Settings ...",
  "answered": true,
  "sources": [{"title": "Add a gateway", "url": "https://...", "image_url": null}],
  "task_id": null
}
```
If the Brain does not know, `answered` is `false`, `sources` is empty and `task_id`
points to a task for a human expert.

## GET /search?q=...&k=4
Get the raw matching pieces of text. Use it when you want to write your own answer
(Task 2 drafts, Task 3 "can a setting do this?").

Response: a list of `{"title", "url", "text", "kind", "image_url", "score"}`.
`kind` is `text`, `image` (a description of a screenshot) or `expert` (a human answer).
`score` is 0 to 1. Higher is a better match.

## GET /tasks?status=open
List questions the Brain could not answer.

## POST /tasks/{id}/answer
A human expert answers a task. The answer goes into the Brain's memory right away.
Request: `{"answer": "Yes, refunds are possible within 14 days ..."}`

## POST /ingest/sync
Start the daily check now (reads the sitemap, updates only what changed). Returns 202.
Returns 409 if a sync is already running.

## GET /ingest/status
Page counts by status (`pending`, `done`, `failed`, `removed`) and the number of memory chunks.

## GET /health
`{"status": "ok", ...}`
