# Put your AI chat export here

`python make_docs.py` reads every `.md`, `.txt`, `.json` or `.jsonl` file in this folder to write `AI_LOG.md`.
Only the folder is read. This file is ignored.

How to get the export (use ONE tool only, as the brief says):
- **Claude Code:** copy the session files from `~/.claude/projects/<your-project>/*.jsonl` (Windows: `%USERPROFILE%\.claude\projects\`).
- **Cursor / Antigravity / Codex:** export the chat as Markdown and save it here.
- **claude.ai:** copy the whole conversation into a `.md` file.

The reviewers also want the full chat history. Hand in these files as they are.
