# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Current state

Clio Docs is built phase by phase from its specification; the **Status:** lines in [specification/ROADMAP.md](specification/ROADMAP.md) say which phase is being built. The development pipeline is in `.claude/skills/` and described in [docs/PIPELINE.md](docs/PIPELINE.md).

The specification is the source of truth. Read it before writing code:

- [specification/MISSION.md](specification/MISSION.md) — the problem, principles, what the prototype has to prove, non-goals, glossary.
- [specification/ARCHITECTURE.md](specification/ARCHITECTURE.md) — components, mechanisms, contracts, data model, configuration, security, deployment, repository layout, testing and CI.
- [specification/ROADMAP.md](specification/ROADMAP.md) — version v0 as phases v0.1 to v0.7, each with Goal/Tasks/DoD/Tests; progress; the owner's decisions A1 to A15.
- [specification/features/UX.md](specification/features/UX.md) — screens, use cases UC-1 to UC-12, comment and proposal states.
- [specification/features/ACCESS.md](specification/features/ACCESS.md) — permissions, authentication, REST endpoints, events, MCP tools.
- [specification/features/clio-docs-concept-en.md](specification/features/clio-docs-concept-en.md) — the author's concept. If another file contradicts it, the concept is right, except where ROADMAP.md §Decisions records a later decision.
- `specification/roadmap/implementation/vA.B.md` — one file per phase, written by the skills: the plan, the owner's decisions and the review findings.

The decisions A1 to A15 settle points the concept leaves open. When one changes, update every file listed in its row.

## What the project is

Clio Docs is a self-hosted, single-user document library with a web interface. Everything in it serves one loop:

1. The user leaves a comment on a paragraph, phrased as a prompt for an agent.
2. An agent reads the document and the comment and returns a proposed edit.
3. The user sees a diff against the current text and accepts or rejects it.
4. An accepted proposal becomes a new version of the document, and the comment closes.

It is a separate product from Stoa: its own service and its own database, with no dependency on the Stoa agent portal.

## Design contracts that must not drift

These were settled in the concept and the owner's decisions; follow them rather than work around them. The testable seams are in ARCHITECTURE.md §Contracts.

- **Markdown is the only stored document format.** The editor (Milkdown) renders and edits Markdown; do not persist a separate rich-text or JSON document model.
- **Agents never write documents directly.** Every agent change is a proposal (pending, accepted, rejected) shown as a diff. Only the user's acceptance turns it into a version.
- **One MCP interface for every agent.** The built-in agent Tiro is the first client of the same token-authenticated MCP interface that external agents use (read documents, leave comments, create proposals). Do not give Tiro a separate internal path.
- **Versions are full Markdown snapshots**, not deltas. Every user save and every accepted proposal creates one, recording the author (user or agent), the time and the originating proposal. Versions can be compared and rolled back.
- **Comment anchoring rules.** A comment attaches to a paragraph and is open or closed, with replies. If the paragraph is deleted, the comment closes automatically. If the paragraph is split, the comment stays on the first part.
- **Tiro reacts to every new comment on its own.** A new comment enqueues a job on an in-process background queue; the resulting proposal reaches the browser over SSE without a reload. Tiro also has one library-wide chat in a side panel; edits requested there arrive as proposals too. Tiro runs on the user's Claude subscription, which the user authorizes manually.
- **The interface is in English only;** documents and comments can be in any language. The server returns codes, never texts for the user.

Facts that are easy to get wrong:

- REST handlers and MCP tools must call the same service functions, so each rule exists once.
- `mcp` 2.x uses `MCPServer`; examples for 1.x do not apply. FastAPI dependencies do not protect the mounted `/mcp`, and the host application must run `mcp.session_manager.run()` in its lifespan.
- Milkdown writes back the whole document and changes text the user did not touch: table padding, `[[document]]` links, front matter. The editor must keep the source text of unchanged blocks; see "Markdown in the editor" in ARCHITECTURE.md.
- The editor and the server must number Markdown blocks in the same way, because comments and proposals refer to blocks by number.
- `ANTHROPIC_API_KEY` takes precedence over the subscription token `CLAUDE_CODE_OAUTH_TOKEN`; do not set it. Do not build a Claude sign-in into the web interface.

**Out of prototype scope.** Do not build these unless asked: the semantic tree and link graph (`[[document]]` links may already appear in document text), real-time collaborative editing, permissions and roles, attachments and images, full-text or semantic search, and import/sync connectors. The planned sync design, for later: one-way periodic sync from sources such as Notion, git repositories and local files; incoming changes become new versions; when both sides changed, the sync reports a merge conflict and the user merges by hand, and neither side is overwritten.

## Stack and layout

One FastAPI process (one uvicorn worker) hosts the REST API, SSE, the MCP server and the agent queue; the Claude Agent SDK starts Tiro as a `claude` subprocess that connects back to `/mcp` over HTTP. Storage is one SQLite file. One TypeScript interface with Milkdown serves the browser, phones and the pywebview Mac app. The folders are listed in ARCHITECTURE.md §Stack and repository layout.

## Gates

The skills refer to this section. A commit with code needs every gate to be green. `python3 tools/gates.py` runs all commands of the table at the same time and prints the output of those that fail; it and CI read the commands from this table.

| Gate | Command |
| --- | --- |
| Formatting and lint, server | `uv run ruff format --check . && uv run ruff check .` |
| Formatting and lint, interface | `npm --prefix web run format:check && npm --prefix web run lint` |
| TypeScript type check | `npm --prefix web run typecheck` |
| Server tests (`tests/unit`, `tests/contract`, `tests/integration`) | `uv run pytest` |
| Interface tests (Vitest: `web/tests`) | `npm --prefix web test` |
| Browser tests (Playwright: `web/e2e`), builds the interface first | `npm --prefix web run e2e` |
| Ticked DoD items have tests | `python3 tools/check_criteria.py` |

Before the first run: `uv sync`, `npm --prefix web ci`, `npm --prefix web exec -- playwright install chromium`.

- One server test: `uv run pytest tests/unit/test_gates.py -k d0_1_7`.
- One interface test: `npm --prefix web test -- tests/dates.test.ts -t "D0.1.6"`.
- One browser test: `npm --prefix web run e2e -- sign-in.spec.ts -g "D0.1.3" --project phone`.
- Correct the formatting: `uv run ruff format . && npm --prefix web run format`.

To run the application, build the interface with `npm --prefix web run build`, make a password hash with `uv run python -m server.hash_password`, and start `uv run python -m server` with `CLIO_PUBLIC_URL=http://127.0.0.1:8220`, `CLIO_DATA_DIR=.data` and the printed `CLIO_PASSWORD_HASH`. While working on the interface, also run `npm --prefix web run dev` and set `CLIO_PUBLIC_URL=http://127.0.0.1:5177`, the address of that development server.

CI (`.github/workflows/ci.yml`) runs the same gates on every push, builds the Docker image and requests `/health`. The gates never call Claude and need no network or secret. `python3 tools/check_container.py <image>` checks a built image in Docker.

The **Live** checks have a separate command, which uses the owner's Claude subscription: `uv run python -m tests.live` lets Tiro answer the 20 comments of `tests/live/comments.yaml` (`--only 3,7` for some of them, `--long 300000` for one long document, `--out <folder>` to read the answers). Run it when the model, `server/tiro/instructions.md`, the MCP tools or the version of the Agent SDK changes. Started with `python -m server`, the application calls Claude for every comment; `python -m tests.tiro` starts it with the test agent.

## How to work in this repo

- **Build by phase.** Implement only the current phase's tasks and meet its DoD. Do not pull later phases forward.
- **Tests ship with the code.** Write automated tests during development, not after it. Every change in behaviour comes with tests in the same commit; do not report a task as finished while a test fails or is missing. Details are in ARCHITECTURE.md §Testing and CI.
- **DoD ids in test names.** `D0.3.3` is `d0_3_3` in a pytest function name and `D0.3.3` in a Vitest or Playwright title. Tick an item without a mark only when such a test passes; a check by hand is not enough. Tick **Live** after its command has run, with the date and the result; tick **Manual (owner)** only after the owner confirms it.
- **Faults and tests.** Correct a fault by first writing a test that fails because of it. Do not delete, skip or weaken a test to make a run pass. Change a test only when the specification changes.
- **Automated tests never call Claude.** The test agent takes its place.
- **Contracts and specifications change with the code.** A change to a contract updates ARCHITECTURE.md (and ACCESS.md or UX.md) and its contract test in the same commit.
- **Versioning `A.B.C`.** Roadmap phase `vA.B` → version `A.B.0`; `C` is a fix after the phase's release. Never change the version, `RELEASE.txt` or tags without the owner's explicit confirmation; in `/ship-phase` that is the owner's confirmation of the manual checks.
- **ROADMAP status.** The **Status:** lines, the status table and the "Progress by phase" table are always current: 🟡 when the owner has approved the phase's plan, with the date and time when the work on it started, ✅ when its `A.B.0` tag is cut. When a phase ends, record Claude's working time at once with `python3 tools/claude_time.py --since <start> --until <end>`, because Claude Code deletes old session logs.
- **Commits.** One step of a phase's plan is one commit: `v0.2: <what changed>`, with the DoD items it completes in the body. A correction is `fix(<area>): <what was wrong>`. Everything in the repository is in English.
- **Review findings.** HIGH and MEDIUM ones are corrected at once, each with a regression test. LOW ones are only recorded in the phase file.
- **The repository is public.** No secrets, no personal documents in `samples/` or tests, no private addresses in the phase files or release notes.
- **GitHub issues** are for faults and wishes that come up in use. The plan of a phase does not go there.

## Workflow skills

In `.claude/skills/`. The reasons behind them are in [docs/PIPELINE.md](docs/PIPELINE.md).

| Skill | What it does |
| --- | --- |
| `/ship-phase [vA.B]` | Delivers one phase: plan, the owner's approval, code with tests, a try in the browser, review, the owner's checks, release. Continues an interrupted phase |
| `/review-phase [target]` | An independent agent looks for faults in a phase, an area or everything since the last release; HIGH and MEDIUM ones are corrected. Never releases |
| `/release-version <A.B.C>` | Checks that a phase is finished, updates `VERSION`, `RELEASE.txt` and the ROADMAP, commits, tags and pushes |

All three commit and push on their own. Start them only when the owner asks.
