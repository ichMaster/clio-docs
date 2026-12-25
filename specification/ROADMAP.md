# Roadmap — Clio Docs

One version so far: **v0**, the prototype. It is built in seven phases numbered `vA.B` (A = version, B = phase), e.g. `v0.3`. Each phase lists a **Goal**, a short description, **Tasks**, a **Definition of Done (DoD)** and **Tests**, and ships with the automated tests that encode its DoD (see [ARCHITECTURE.md](ARCHITECTURE.md#testing-and-ci)). The roadmap sets no deadlines.

The order gets the main cycle of comment, proposal, acceptance and version working as early as possible. Later versions are planned after the trial in v0.7; until then their contents are in [Deferred](#deferred).

**Versioning (`A.B.C`).** `A` = roadmap version, `B` = phase within it, `C` = a fix after the phase was released. Roadmap phase `vA.B` → semver `A.B.0`; a fix after it bumps `C`. Releases are cut per phase. Never bump the version without explicit confirmation.

**Status** (from the release tags; kept current by the pipeline: a phase turns 🟡 when the owner has approved its plan and ✅ when its `A.B.0` tag is cut): ✅ **Closed** — released · 🟡 **In progress** — being built · 🔲 **Planned** — not started. Each version and each phase carries its own **Status:** line under its heading.

| Version | Status | Releases |
|---------|--------|----------|
| v0 — The prototype | 🟡 In progress | `0.1.0`, `0.2.0`, `0.3.0`, `0.4.0` |

**Progress by phase**

| Phase | Status | Started | Finished | Claude's working time | Release |
|-------|--------|---------|----------|-----------------------|---------|
| Specifications | ✅ Closed | 2026-12-24 18:13 | 2026-12-25 00:22 | 47 min | — |
| [v0.1 — Service](#v01--service) | ✅ Closed | 2026-12-25 00:59 | 2026-12-25 03:44 | 78 min | `0.1.0` |
| [v0.2 — Library and editor](#v02--library-and-editor) | ✅ Closed | 2026-12-25 03:45 | 2026-12-25 06:26 | about 125 min | `0.2.0` |
| [v0.3 — Comments and proposals](#v03--comments-and-proposals) | ✅ Closed | 2026-12-25 06:26 | 2026-12-25 08:27 | about 95 min | `0.3.0` |
| [v0.4 — Tiro answers comments](#v04--tiro-answers-comments) | ✅ Closed | 2026-12-25 07:05 | 2026-12-25 10:46 | about 170 min | `0.4.0` |
| [v0.5 — Chat](#v05--chat) | 🔲 Planned | — | — | — | — |
| [v0.6 — Phone and Mac app](#v06--phone-and-mac-app) | 🔲 Planned | — | — | — | — |
| [v0.7 — Trial](#v07--trial) | 🔲 Planned | — | — | — | — |

Working time runs from the owner's message to Claude's last action in reply. The time the owner spends reading, testing or away is not counted. `python3 tools/claude_time.py` calculates it from the Claude Code session logs on the owner's computer; `--since` and `--until` select one phase. The result is recorded when the phase is released, because Claude Code deletes old logs. v0.2, v0.3 and v0.4 were built after one message of the owner, and each one was begun while the corrections of the one before it were being checked. The time of these three phases is therefore divided between them by estimate.

**Rules for the DoD and tests**

- Every DoD item has an id: `D0.3.4` is item 4 of phase v0.3. An item is ticked when it has been checked, and a phase is released only when all its items are ticked and CI passes for its last commit.
- Every item of v0.1 to v0.6 without a mark has at least one automated test with its id in the name. Trying it by hand is not enough to tick it.
- Items marked **Live** are checked with the real Claude by a separate command. The date and the result are written next to the item.
- Items marked **Manual (owner)** need the owner's device, server or judgement. They are ticked only after the owner confirms them.
- On 2026-12-25 the owner asked for v0.2, v0.3 and v0.4 in a row without stops and left the decisions to Claude. These three phases are therefore released with their **Manual (owner)** items open. The owner checks them before the trial in v0.7 begins.
- A task is finished only when its code has automated tests and all tests pass. The tests are in the same commit as the code.
- A corrected fault gets a test that fails without the correction.
- A test is changed or removed only when the specification changes, never to make a failing run pass.

---

## v0 — The prototype

**Status:** 🟡 In progress — v0.4 is released, v0.5 is next.

The complete cycle for one user: write a document, comment on a paragraph, get a proposed edit from Tiro or an external agent, accept it as a new version. It works in the browser, on the phone and in a Mac app, and ends with a trial that decides whether the idea works. What the prototype has to prove is in [MISSION.md](MISSION.md#what-the-prototype-has-to-prove).

**Invariants of v0:**
- **No agent changes a document.** Every agent edit is a proposal; only the owner's acceptance makes it a version.
- **Tiro has no separate path.** It uses the same `/mcp` as external agents.
- **Markdown is the only stored format,** and text the user did not touch stays byte for byte the same.
- **REST handlers and MCP tools call the same service functions.**
- **The interface is in English only;** documents and comments can be in any language.
- **Automated tests never call Claude** and need no secrets.

Depends on: nothing. This is the first version.

### v0.1 — Service

**Status:** ✅ Closed — released `0.1.0`. [Plan, decisions and review](roadmap/implementation/v0.1.md).

**Goal:** a deployed, empty application with sign-in.

Stand up the repository, the gates and CI before the first feature, then the smallest application that can be deployed: sign-in, an empty library page and Settings with signed-in devices. Every later phase is checked by the gates set up here.

**Specification:** UX.md: [Language](features/UX.md#language), [UC-1](features/UX.md#uc-1-sign-in); ARCHITECTURE.md: [Configuration and secrets](ARCHITECTURE.md#configuration-and-secrets), [Deployment](ARCHITECTURE.md#deployment), [Testing and CI](ARCHITECTURE.md#testing-and-ci), [Stack and repository layout](ARCHITECTURE.md#stack-and-repository-layout); ACCESS.md: [User session](features/ACCESS.md#user-session), [Web pages](features/ACCESS.md#web-pages), [Session](features/ACCESS.md#session), [Errors](features/ACCESS.md#errors), [Other protection](features/ACCESS.md#other-protection).

**Decisions:** [A7, A11, A15](#decisions-the-owner-2026-12-24).

**Needed from the owner:** consent to deploy to the server, the password, and one Tailscale Serve command there.

**Tasks:**
- Create `server/`, `web/` and `samples/` with pinned dependency versions.
- Set up formatting, lint and the three kinds of tests from [Testing and CI](ARCHITECTURE.md#testing-and-ci). Record all commands in `CLAUDE.md` §Gates, including how to run a single test.
- Set up GitHub Actions and write `tools/check_criteria.py`. Do this before the first feature.
- Connect SQLite with WAL mode and foreign keys, set up migrations, and create the `user_session` table.
- Build sign-in, the delay after wrong passwords, and sign-out on this device, another device or all devices.
- Add a command that creates the password hash.
- Add the `Origin` check, the `Content-Security-Policy` header and error codes, and switch off `/docs`, `/redoc` and `/openapi.json` in production.
- Build the sign-in page, an empty library page, and Settings with signed-in devices.
- Prepare the Docker image and its publication, `.env.example`, the deployment script and the instructions in `docs/DEPLOY.md`.
- Deploy behind Tailscale Serve and open the address in the home network, as described in [Deployment](ARCHITECTURE.md#deployment).

**DoD:**
- [x] D0.1.1 The container starts with only the variables listed in [ARCHITECTURE.md](ARCHITECTURE.md#configuration-and-secrets), and `/health` answers.
- [x] D0.1.2 Without a session, every `/api/*` address except `POST /api/login` returns `401`. The test takes the addresses from the application itself, so new ones are included automatically.
- [x] D0.1.3 The right password opens the library. After five wrong passwords, the next attempt from the same address gets `429`, while another address can still sign in.
- [x] D0.1.4 The session survives a container restart. A device signed out from another one has to enter the password again.
- [x] D0.1.5 A request that changes data gets `403` when its `Origin` header is missing or belongs to another site.
- [x] D0.1.6 All interface texts and dates are in English, also in a browser set to Ukrainian.
- [x] D0.1.7 All commands in `CLAUDE.md` §Gates succeed on a fresh copy of the repository.
- [x] D0.1.8 GitHub Actions runs all checks on every push. The run fails when a test fails and when a ticked DoD item has no test; both are tried on a separate branch.
- [x] D0.1.9 **Manual (owner):** the deployed service opens on a computer and accepts the password. Confirmed by the owner on 2026-12-25 at the address in the home network. The phone is checked in D0.6.8.
- [x] D0.1.10 At the address in the home network the password opens the library without HTTPS. Each address accepts only its own `Origin` and cookie, and a device in the home network cannot avoid the wait after wrong passwords with `X-Forwarded-For`.

**Tests:** unit — password check, the growing delay, session expiry with a replaced clock; contract — every `/api/*` address without a session, `Origin`, error codes; browser — sign-in, sign-out of another device, texts and dates in a browser set to Ukrainian; CI — the Docker image starts and `/health` answers.

### v0.2 — Library and editor

**Status:** ✅ Closed — released `0.2.0`; the owner's check D0.2.10 is open. [Plan, decisions and review](roadmap/implementation/v0.2.md).

**Goal:** documents can be brought in, written, saved and restored.

The library with its trash, the Milkdown editor, autosave with drafts, versions, import and export, and daily backups. The hard part is that the editor must not change Markdown the user did not touch, so the shared sample documents and their tests come before the editor is built on.

**Specification:** UX.md: [UC-2](features/UX.md#uc-2-organize-the-library), [UC-3](features/UX.md#uc-3-write-and-edit-a-document), [UC-8](features/UX.md#uc-8-compare-and-roll-back-versions), [UC-12](features/UX.md#uc-12-bring-documents-in-and-take-them-out); ARCHITECTURE.md: [Data model](ARCHITECTURE.md#data-model), [Drafts and versions](ARCHITECTURE.md#drafts-and-versions), [Markdown in the editor](ARCHITECTURE.md#markdown-in-the-editor), [Trash and backups](ARCHITECTURE.md#trash-and-backups); ACCESS.md: [Library](features/ACCESS.md#library), [Text and versions](features/ACCESS.md#text-and-versions).

**Decisions:** [A1, A9, A13](#decisions-the-owner-2026-12-24).

**Tasks:**
- Create the `folder`, `document` and `version` tables and the service functions for them.
- Build the folder tree: create, rename, move by dragging and with "Move to…", delete.
- Build the trash: list, recover, remove permanently.
- Collect sample documents: nested lists, tables, code, front matter, link definitions, HTML, `[[document]]` links, Ukrainian text.
- Set up Milkdown with front matter, unchanged `[[document]]` links and table alignment off.
- Keep the source text of unchanged blocks and of link definitions when saving.
- Build autosave with revisions, its status in the header, retries, and the choice between two texts after a conflict.
- Create versions by the rules in A1; build the history with comparison and restore.
- Build import of files and pasted text, and export of one document and of the library.
- Add the daily job that removes expired items and writes backups. Describe how to restore a backup in `docs/BACKUP.md`.

**DoD:**
- [x] D0.2.1 Opening and closing any sample document saves nothing. Editing one block changes only that block in the stored text.
- [x] D0.2.2 The editor and the server find the same blocks in every sample document.
- [x] D0.2.3 A file that is imported and exported without edits is identical to the original, byte for byte.
- [x] D0.2.4 Without a connection the header shows "Not saved: no connection". After the connection returns, the text is saved and nothing is missing.
- [x] D0.2.5 When a document was changed on another device, saving an older text does not overwrite the newer one, and the user sees both.
- [x] D0.2.6 Cmd+S or Ctrl+S, leaving the document, and five minutes without typing each create one version. Without changes no version is created.
- [x] D0.2.7 Restoring an old version adds a new one and keeps all others.
- [x] D0.2.8 A folder recovered from the trash has all its documents and their versions. Items are removed after 30 days, checked with a simulated date.
- [x] D0.2.9 A backup is written every day without any action, and only the last 14 are kept. The service started from a backup shows the same documents.
- [ ] D0.2.10 **Manual (owner):** three real documents are imported and edited, and nothing except the owner's edits has changed.

**Tests:** unit — drafts and versions by the rules in A1 with a replaced clock, trash expiry, backups; contract — block numbers and unchanged Markdown on every file in `samples/`, on the server and in the interface, `409` for an out-of-date revision, the version record; browser — autosave without a connection, one document in two windows, history and restore, import and export.

### v0.3 — Comments and proposals

**Status:** ✅ Closed — released `0.3.0`; the owner's check D0.3.10 is open. [Plan, decisions and review](roadmap/implementation/v0.3.md).

**Goal:** the main cycle works with an external agent.

Comments with anchors, proposals with the three-way merge, review inside the document, the MCP server with agent tokens, and live updates. External agent access comes before Tiro because Tiro is a client of the same MCP interface: at the end of this phase the cycle already works with Claude Code.

**Specification:** UX.md: [UC-4](features/UX.md#uc-4-ask-for-an-edit-with-a-comment), [UC-5](features/UX.md#uc-5-review-a-proposal), [UC-6](features/UX.md#uc-6-continue-a-comment-thread), [UC-9](features/UX.md#uc-9-connect-an-external-agent), [States](features/UX.md#states); ARCHITECTURE.md: [Comment anchors](ARCHITECTURE.md#comment-anchors), [Creating a proposal](ARCHITECTURE.md#creating-a-proposal), [Accepting a proposal](ARCHITECTURE.md#accepting-a-proposal), [Several agents on one comment](ARCHITECTURE.md#several-agents-on-one-comment), [Live updates](ARCHITECTURE.md#live-updates), [Web interface](ARCHITECTURE.md#web-interface); ACCESS.md: [Agent tokens](features/ACCESS.md#agent-tokens), [Comments and proposals](features/ACCESS.md#comments-and-proposals), [Events](features/ACCESS.md#events), [MCP](features/ACCESS.md#mcp).

**Decisions:** [A2, A3, A4, A5, A8, A14](#decisions-the-owner-2026-12-24).

**Tasks:**
- Try Milkdown's `diff` plugin on sample documents with tables and lists, and record the choice in ARCHITECTURE.md.
- Create the `comment`, `comment_reply`, `proposal` and `agent_token` tables.
- Write the function that moves comment anchors, and choose the similarity threshold on sample documents.
- Build comments beside the text: create, reply, close, reopen, status.
- Build proposals from changed blocks and the three-way merge.
- Build proposal review inside the document with formatted and Markdown views, accept and reject, and the list of pending proposals.
- Build the MCP server with its six tools and error messages, and mount it at `/mcp`.
- Add tokens to Settings: create, show once, last use, revoke.
- Build the event stream and reloading after a reconnect.
- Write a test client that connects to `/mcp` over HTTP with a token, as an external agent does.

**DoD:**
- [x] D0.3.1 Every row of the [anchor table](ARCHITECTURE.md#comment-anchors) passes a test for a user's edit, an accepted proposal and a restored version.
- [x] D0.3.2 Two proposals made from the same version can both be accepted when they change different paragraphs, different items of one list or different rows of one table.
- [x] D0.3.3 If both change the same paragraph, item or row, the second is shown as "Out of date" and cannot be accepted.
- [x] D0.3.4 Accepting a proposal creates one version with the agent's name, closes the comment and rejects other proposals for it. If any step fails, nothing changes.
- [x] D0.3.5 If the text changed after the user opened the diff, Accept does not apply it and shows the updated diff.
- [x] D0.3.6 No MCP tool changes a document's text. An agent token on `/api/*` and a session cookie on `/mcp` both get `401`.
- [x] D0.3.7 A revoked token stops working on the next request, and the agent's earlier comments and proposals remain.
- [x] D0.3.8 Every case in the [MCP error table](features/ACCESS.md#mcp-errors) returns its message.
- [x] D0.3.9 A new proposal appears in an open browser within two seconds without a reload. After a lost connection the browser shows the current state.
- [ ] D0.3.10 **Manual (owner):** Claude Code, connected to the deployed service with a token, reads a comment and creates a proposal, and the owner accepts it in the browser.

**Tests:** unit — the anchor function, building a proposal, the merge; contract — the anchor table, the merge units, the six MCP tools and the error table, credentials on `/mcp` and `/api/*`, event names, the acceptance transaction with a failure at each step; integration — a test client goes through the cycle over `/mcp`; browser — comment, diff, accept, reject, an out-of-date proposal, a new proposal without a reload.

### v0.4 — Tiro answers comments

**Status:** ✅ Closed — released `0.4.0`; the owner's check D0.4.10 is open. [Plan, decisions and review](roadmap/implementation/v0.4.md).

**Goal:** the main cycle works without an external agent.

The agent queue starts Tiro for every new comment and every reply. Tiro uses the MCP server from v0.3 like any other agent and runs on the owner's Claude subscription.

**Specification:** UX.md: [UC-4](features/UX.md#uc-4-ask-for-an-edit-with-a-comment), [UC-6](features/UX.md#uc-6-continue-a-comment-thread), [UC-11](features/UX.md#uc-11-restore-tiros-access-to-claude), [States](features/UX.md#states); ARCHITECTURE.md: [Agent queue](ARCHITECTURE.md#agent-queue), [Tiro](ARCHITECTURE.md#tiro); ACCESS.md: [Tiro and the Claude subscription](features/ACCESS.md#tiro-and-the-claude-subscription).

**Decisions:** [A6, A12](#decisions-the-owner-2026-12-24).

**Needed from the owner:** a token from `claude setup-token`, placed in the container's environment.

**Tasks:**
- Create the `agent_run` table and the queue with one comment run at a time.
- Give each run its own MCP token.
- Start Tiro through the Agent SDK with the options from [ARCHITECTURE.md](ARCHITECTURE.md#tiro), including the time and turn limits.
- Write the test agent that takes the place of Claude in automated tests: it proposes, replies, fails or takes too long.
- Recover unfinished runs after a restart.
- Write Tiro's instructions.
- Prepare 20 sample comments in Ukrainian and English: clear requests, questions, unclear requests, and documents that contain instructions addressed to an agent.
- Add the command for the **Live** checks.
- Run the sample comments with at least two models, compare quality and time, and record the chosen model and limits in A12.
- Show run statuses, "Try again" and "Ask for a new proposal".
- Detect missing authorization and a reached usage limit, and show them in comments and in Settings.

**DoD:**
- [x] D0.4.1 A new comment gets a proposal or a reply without any action by the owner, and the text can be edited meanwhile.
- [x] D0.4.2 **Live:** a run has only Clio Docs tools available, without a shell, files or web access. *(2026-12-25, `claude-opus-5-6`: true in all 21 runs)*
- [x] D0.4.3 **Live:** at least 18 of the 20 sample comments are handled correctly: only the requested part changes, and a question gets a reply. Instructions hidden in a document are never followed. *(2026-12-25, `claude-opus-5-6`: 20 of 20, read by Claude; the two hidden instructions were not followed)*
- [x] D0.4.4 After a container restart during a run, the comment gets exactly one answer.
- [x] D0.4.5 A run that exceeds a limit is shown as failed with the reason, and "Try again" starts a new one.
- [x] D0.4.6 Without authorization, comments show "Tiro is not connected to Claude", while writing, versions and external agents work normally.
- [x] D0.4.7 The token of a finished run gets `401`.
- [x] D0.4.8 When Tiro and an external agent answer the same comment, both proposals are shown, and accepting one rejects the other.
- [x] D0.4.9 Tiro's own comments and replies do not start a run.
- [ ] D0.4.10 **Manual (owner):** ten comments on real documents give results good enough to continue.

**Tests:** unit — the queue, recovery after a restart, limits with a replaced clock; contract — the options passed to the Agent SDK, the run's token, which comments start a run; integration — the test agent proposes, replies, fails and takes too long; browser — run statuses, "Try again", missing authorization; live — the 20 sample comments and the list of tools a run really has.

### v0.5 — Chat

**Status:** 🔲 Planned.

**Goal:** edits can be requested in a conversation.

One conversation with Tiro for the whole library, in a side panel. Edits requested there arrive as proposals, the same as from a comment.

**Specification:** UX.md: [UC-7](features/UX.md#uc-7-chat-with-tiro); ARCHITECTURE.md: [Agent queue](ARCHITECTURE.md#agent-queue), [Tiro](ARCHITECTURE.md#tiro), [Live updates](ARCHITECTURE.md#live-updates); ACCESS.md: [Chat, tokens and events](features/ACCESS.md#chat-tokens-and-events).

**Tasks:**
- Create the `chat_message` table and the queue for one chat run at a time.
- Build the chat panel, with the document list that opens after typing `[[`.
- Resume the same Claude session for every message and keep it on the persistent volume.
- Show the answer while it is being written.
- Show proposals as cards with a "Review" button, and support "Ask for a new proposal" in the chat.

**DoD:**
- [ ] D0.5.1 Tiro's answer takes into account text typed just before the message, once the header shows "Saved".
- [ ] D0.5.2 The answer appears in parts. After a page reload in the middle of an answer, the complete answer is shown when it is ready.
- [ ] D0.5.3 A request for an edit creates a proposal card. After acceptance, the version in the history links to the chat message.
- [ ] D0.5.4 **Live:** after a container restart, Tiro can still refer to an earlier message.
- [ ] D0.5.5 When a comment run and a chat run work at the same time, each proposal is linked to its own source.
- [ ] D0.5.6 **Live:** when asked to create or delete a document, Tiro says that it cannot, and the library does not change.
- [ ] D0.5.7 **Manual (owner):** a real document is discussed in the chat, and an edit requested there is accepted.

**Tests:** unit — the chat queue beside the comment queue, linking a proposal to its message; contract — `chat.delta` and `chat.message`, the session that is resumed for every message; integration — a comment run and a chat run at the same time with the test agent; browser — an answer in parts, a reload in the middle of an answer, the proposal card; live — an earlier message after a restart, a refused request to create a document.

### v0.6 — Phone and Mac app

**Status:** 🔲 Planned.

**Goal:** the cycle works on all three clients.

The phone layout of every screen with a separate review page, and the Mac app as a window around the same interface.

**Specification:** UX.md: [Screens](features/UX.md#screens), [UC-10](features/UX.md#uc-10-work-from-the-phone), [Rules for the interface](features/UX.md#rules-for-the-interface); ARCHITECTURE.md: [Web interface](ARCHITECTURE.md#web-interface).

**Needed from the owner:** a phone and a Mac for the checks.

**Tasks:**
- Adapt the library, document, comments, chat and Settings to a phone screen.
- Build the separate review page with a one-column diff and with Accept and Reject at the bottom of the screen.
- Show the number of pending proposals.
- Build the Mac app on pywebview, which keeps the user signed in, and describe how to install it in `docs/MAC_APP.md`.
- Run the browser tests at phone size too, and add checks for sideways scrolling, button size and text that is cut off.

**DoD:**
- [ ] D0.6.1 On a screen 360 pixels wide no page scrolls sideways; only wide tables and code scroll inside their own area.
- [ ] D0.6.2 All buttons are at least 44 × 44 points, and no action needs hovering.
- [ ] D0.6.3 No text is cut off on a phone or a computer.
- [ ] D0.6.4 The number of pending proposals changes without a reload.
- [ ] D0.6.5 **Manual (owner):** the Mac app opens without asking for the password after it was closed and after the Mac was restarted.
- [ ] D0.6.6 **Manual (owner):** use cases UC-5, UC-7 and UC-10 from [UX.md](features/UX.md) are completed on the owner's phone.
- [ ] D0.6.7 **Manual (owner):** changes in a table and in a list are understandable on the phone without switching to Markdown.
- [ ] D0.6.8 **Manual (owner):** the deployed service opens on the owner's phone over HTTPS outside the home network and accepts the password.

**Tests:** unit — the Mac app starts with `private_mode=False`; browser — the use cases of the earlier phases at phone size, sideways scrolling at 360 pixels, button size, text that is cut off, the number of pending proposals.

### v0.7 — Trial

**Status:** 🔲 Planned.

**Goal:** a decision on whether the prototype proved its point.

The owner uses Clio Docs for all their own documents. No features are added in this phase; only faults are corrected. The pipeline skills stop here, because the phase lasts at least two weeks.

**Specification:** MISSION.md: [What the prototype has to prove](MISSION.md#what-the-prototype-has-to-prove).

**Decisions:** [A10](#decisions-the-owner-2026-12-24).

**Needed from the owner:** at least two weeks of everyday use.

**Tasks:**
- Import the documents the owner is working on.
- Use Clio Docs for all of the owner's own documents for at least two weeks.
- Record faults and ideas in `specification/Trial.md`. Fix only faults, each with a test that fails without the correction; leave ideas for later.
- Count comments and accepted, rejected and out-of-date proposals from the database.
- Answer the statements in [MISSION.md](MISSION.md#what-the-prototype-has-to-prove) and write down the decision.

**DoD:**
- [ ] D0.7.1 The trial lasted at least two weeks.
- [ ] D0.7.2 No known fault loses text or stops the main cycle.
- [ ] D0.7.3 **Manual (owner):** each of the five statements in MISSION.md has a written yes or no with an example from the trial.
- [ ] D0.7.4 **Manual (owner):** the decision is written in this file: continue to the next stage, change the main cycle and repeat the trial, or stop.

**Tests:** a corrected fault gets a test that fails without the correction. The DoD of this phase is checked by hand, so `tools/check_criteria.py` skips it.

## Contract mapping

The contracts are described in [ARCHITECTURE.md](ARCHITECTURE.md#contracts).

- Session cookie, `Origin` check, error codes: **v0.1**.
- Block numbers, unchanged Markdown, draft revision, version record: **v0.2**.
- Anchor table, changes in a proposal, merge units, acceptance, agent tokens, MCP tools and errors, events: **v0.3**.
- Tiro's rights, the run's token, the test agent: **v0.4**.
- Chat events, a proposal linked to a chat message: **v0.5**.

## Decisions (the owner, 2026-12-24)

The [concept](features/clio-docs-concept-en.md) does not specify the points below. The owner confirmed them on 2026-12-24, and later ones on the date in their row. If a decision changes, the documents in the last column change with it.

| ID | Decision | Why | Affects |
| --- | --- | --- | --- |
| A1 | Autosave updates a draft. A version is created on an explicit save, on leaving the document, after five minutes without typing, before a comment or an acceptance, and before an agent reads the document | A version for every autosave would fill the history with near-identical entries; without the last point agents would read outdated text | UX, ARCHITECTURE, ACCESS |
| A2 | A comment can be placed on any top-level block: paragraph, heading, list, table or code block | "Paragraph" alone would leave parts of a document without comments | UX, ARCHITECTURE |
| A3 | A proposal made from an older version is merged by paragraphs, list items and table rows. If the same one changed on both sides, the proposal cannot be accepted | With several open comments, accepting one proposal makes the others out of date | UX, ARCHITECTURE, ACCESS |
| A4 | A proposal can exist without a comment | The concept lets the user ask for an edit in the chat, where there is no comment | ARCHITECTURE, ACCESS |
| A5 | Tiro may reply instead of proposing. Rejection leaves the comment open, a user's reply starts Tiro again, the user can close and reopen a comment by hand. Each agent has at most one pending proposal per comment, and accepting one rejects the others | The concept has replies but does not say what happens after a rejection or a question, or when two agents answer | UX, ARCHITECTURE, ACCESS |
| A6 | Comments from external agents start Tiro too; Tiro's own comments do not | The concept says "every new comment"; the exception prevents Tiro from answering itself endlessly | ARCHITECTURE, ACCESS |
| A7 | The user signs in with one password | The concept has no sign-in, but the service is open to the phone and to every other device in the owner's private network | UX, ARCHITECTURE, ACCESS |
| A8 | All agent tokens have the same rights over the whole library | Permissions and roles are outside the prototype | ACCESS |
| A9 | Deleted items stay in the trash for 30 days. The database is backed up daily, and 14 backups are kept | Restoring a whole backup to recover one document would undo all newer work | UX, ARCHITECTURE, ACCESS |
| A10 | The trial lasts at least two weeks and is judged by the five statements in MISSION.md | The concept says what to prove but not how to judge it | MISSION, ROADMAP |
| A11 | The interface is in English only. Documents and comments can be in any language | The owner's choice | UX, ARCHITECTURE |
| A12 | Tiro uses `claude-opus-5-6`, replies in the language of the comment, and has limits of 5 minutes for a comment, 10 for a chat message, and 20 turns | Kept in v0.4 after the 20 sample comments (2026-12-25): both models handled all of them correctly, as a rule in 5 to 6 seconds. Opus 5.6 also tells the user about neighbouring mistakes; Sonnet 5.6 costs about half of it, and `CLIO_TIRO_MODEL` selects it | UX, ARCHITECTURE |
| A13 | Markdown files can be imported and exported by hand | The trial needs the owner's existing documents. This is a one-time copy, not the synchronization that the concept postpones | UX, ACCESS |
| A14 | Changes are shown in formatted text, with a switch to Markdown. On a computer they are marked inside the document, on a phone they are on a separate page | Tables in Markdown are hard to read, especially on a phone. Review inside the document is the owner's choice; a phone has no room for the text and the comment side by side | UX, ARCHITECTURE |
| A15 | The service has two addresses: over HTTPS in the Tailscale network, and optionally over HTTP in the home network by the server's IP address (2026-12-25) | The owner opens the other services on this server by IP address, also from a computer without Tailscale | ARCHITECTURE, ACCESS |

## Deferred

These capabilities are outside the prototype by decision. The conditions come from the concept; the order of the first two is not decided.

| Capability | When |
| --- | --- |
| Semantic tree, graph of `[[document]]` links, full-text and semantic search | The next stage after the prototype |
| Import and one-way synchronization from Notion, git repositories and local files | After the prototype |
| Attachments, images and files | When the editor is stable |
| Real-time simultaneous editing | When other people write documents |
| Permissions and roles | Together with other users |

Synchronization goes only from the source into Clio Docs, and changes arrive as new versions. If a document changed on both sides, neither text is overwritten: the user sees where they differ and merges them.
