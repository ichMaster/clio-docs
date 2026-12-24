# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository state

No application code exists yet, so there are no build, lint or test commands. Milestone M0 in the roadmap adds them; record them here then.

The repository holds specifications, in English only:

| File | Contents |
| --- | --- |
| `specification/concept/Clio Docs Concept.md` | The author's decisions. If another file contradicts it, the concept is right |
| `specification/Vision.md` | Problem, principles, what the prototype has to prove |
| `specification/UX.md` | Screens, use cases UC-1 to UC-12, comment and proposal states |
| `specification/Architecture.md` | Processes, data model, mechanisms, deployment |
| `specification/Access.md` | Permissions, authentication, REST endpoints, events, MCP tools |
| `specification/Roadmap.md` | Progress, tasks and acceptance criteria of milestones M0 to M6, working assumptions A1 to A14 |

The working assumptions A1 to A14 settle points the concept leaves open. Treat them as decisions. When one changes, update every file listed in its row.

## Tracking progress

The Progress table in `specification/Roadmap.md` must always be current:

- When work on a milestone begins, set it to In progress with the start date and time. Tick each task when it is finished and each acceptance criterion when it has been checked. Mark the milestone Done only when all criteria are ticked; those marked **Author** are ticked only after the author confirms them.
- When a milestone ends, run `python3 tools/claude_time.py --since <start> --until <end>` and record the total as Claude's working time. Do it at once, because Claude Code deletes old session logs.

## What is being built

Clio Docs is a self-hosted, single-user document library with a web UI. Everything in it serves one loop:

1. The user leaves a comment on a paragraph, phrased as a prompt for an agent.
2. An agent reads the document and the comment and returns a proposed edit.
3. The user sees a diff against the current text and accepts or rejects it.
4. An accepted proposal becomes a new version of the document, and the comment closes.

It is a separate product from Stoa: its own service and its own database, with no dependency on the Stoa agent portal.

## Decided constraints

These were settled in the concept; implementation should follow them rather than work around them.

- **Markdown is the only stored document format.** The editor (Milkdown) renders and edits Markdown; do not persist a separate rich-text or JSON document model.
- **Agents never write documents directly.** Every agent change is a Proposal (pending, accepted, rejected) shown as a diff. Only user acceptance turns it into a Version.
- **One MCP interface for every agent.** The built-in agent Tiro is the first client of the same token-authenticated MCP interface that external agents use (read documents, leave comments, create proposals). Do not give Tiro a separate internal path.
- **Versions are full Markdown snapshots**, not deltas. Every user save and every accepted proposal creates one, recording the author (user or agent), the time and the originating proposal. Versions can be compared and rolled back.
- **Comment anchoring rules.** A comment attaches to a paragraph and is open or closed, with replies. If the paragraph is deleted, the comment closes automatically. If the paragraph is split, the comment stays on the first part.
- **Tiro reacts to every new comment on its own.** A new comment enqueues a job on an in-process background queue; the resulting proposal reaches the browser over SSE without a reload. Tiro also has one library-wide chat in a side panel; edits requested there arrive as proposals too. Tiro runs on the user's Claude subscription, which the user authorizes manually.

## Planned architecture

One FastAPI process (one uvicorn worker) hosts the REST API, SSE, the MCP server and the agent queue; the Claude Agent SDK starts Tiro as a `claude` subprocess that connects back to `/mcp` over HTTP. Storage is one SQLite file. One TypeScript interface with Milkdown serves the browser, phones and the pywebview Mac app. Details are in `specification/Architecture.md`.

Facts that are easy to get wrong:

- REST handlers and MCP tools must call the same service functions, so each rule exists once.
- `mcp` 2.x uses `MCPServer`; examples for 1.x do not apply. FastAPI dependencies do not protect the mounted `/mcp`, and the host application must run `mcp.session_manager.run()` in its lifespan.
- Milkdown writes back the whole document and changes text the user did not touch: table padding, `[[document]]` links, front matter. The editor must keep the source text of unchanged blocks; see "Markdown in the editor" in `specification/Architecture.md`.
- The editor and the server must number Markdown blocks in the same way, because comments and proposals refer to blocks by number.
- The interface is in English only; documents and comments can be in any language. The server returns codes, never texts for the user.
- `ANTHROPIC_API_KEY` takes precedence over the subscription token `CLAUDE_CODE_OAUTH_TOKEN`; do not set it. Do not build a Claude sign-in into the web interface.

## Out of prototype scope

Do not build these unless asked: the semantic tree and link graph (`[[document]]` links may already appear in document text), real-time collaborative editing, permissions and roles, attachments and images, full-text or semantic search, and import/sync connectors. The planned sync design, for later: one-way periodic sync from sources such as Notion, git repositories and local files; incoming changes become new versions; when both sides changed, the sync reports a merge conflict and the user merges by hand, and neither side is overwritten.
