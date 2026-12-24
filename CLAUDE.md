# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository state

No application code exists yet. The only project content is the product concept in `specification/concept/`. The two files there are byte-identical; each holds the full concept in Ukrainian followed by the same text in English. Treat that concept as the source of truth for scope and design.

There are no build, lint or test commands yet. The `.gitignore` is the standard GitHub Python template.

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

- **One Python process (FastAPI)** hosts the REST API, the SSE stream, the background agent queue, Tiro (Claude Agent SDK for Python) and the MCP server (official MCP Python SDK, token auth).
- **Storage:** SQLite through SQLAlchemy, a single file.
- **Frontend:** TypeScript without a heavy framework, Milkdown as the editor, a text diff library for proposals and version comparison, responsive layout. The same web UI is served to the desktop browser, to phones (where reading, Tiro chat and accepting or rejecting proposals are the priority) and to a pywebview Mac app that only wraps it. There are no separate frontends.
- **Deployment:** Docker.

Data model (five entities):

| Entity | Fields |
| --- | --- |
| Folder | name, place in the tree |
| Document | name, folder, current version |
| Version | full Markdown text, author (user or agent), time, source proposal |
| Comment | document, paragraph, prompt text, author, state, replies |
| Proposal | comment it answers, agent, proposed text, state (pending, accepted, rejected) |

## Out of prototype scope

Do not build these unless asked: the semantic tree and link graph (`[[document]]` links may already appear in document text), real-time collaborative editing, permissions and roles, attachments and images, full-text or semantic search, and import/sync connectors. The planned sync design, for later: one-way periodic sync from sources such as Notion, git repositories and local files; incoming changes become new versions; when both sides changed, the sync reports a merge conflict and the user merges by hand, and neither side is overwritten.
