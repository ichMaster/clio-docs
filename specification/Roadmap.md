# Clio Docs: roadmap

This file shows the progress of the prototype, the order of work, the tasks and acceptance criteria of each phase, what follows it, and the assumptions made where the concept is silent. It sets no deadlines.

Other specifications: [Concept](concept/Clio%20Docs%20Concept.md) (the decisions), [Vision](Vision.md) (why the product exists), [UX](UX.md) (screens and use cases), [Architecture](Architecture.md) (processes, data and mechanisms), [Access](Access.md) (endpoints and permissions).

## Progress

| Phase | Status | Started | Finished | Claude's working time |
| --- | --- | --- | --- | --- |
| [Specifications](#specifications) | Done | 2026-12-24 18:13 | 2026-12-24 22:49 | 16 min |
| [M0. Service](#m0-service) | Not started | – | – | – |
| [M1. Library and editor](#m1-library-and-editor) | Not started | – | – | – |
| [M2. Comments and proposals](#m2-comments-and-proposals) | Not started | – | – | – |
| [M3. Tiro answers comments](#m3-tiro-answers-comments) | Not started | – | – | – |
| [M4. Chat](#m4-chat) | Not started | – | – | – |
| [M5. Phone and Mac app](#m5-phone-and-mac-app) | Not started | – | – | – |
| [M6. Trial](#m6-trial) | Not started | – | – | – |

- The status is Not started, In progress or Done. A phase is Done only when all its [acceptance criteria](#phases-in-detail) are ticked.
- Working time runs from the author's message to Claude's last action in reply. The time the author spends reading, testing or away is not counted. `python3 tools/claude_time.py` calculates it from the Claude Code session logs on the author's computer; `--since` and `--until` select one phase. The result is recorded here when the phase ends, because Claude Code deletes old logs.

## Order of work

The order gets the main cycle of comment, proposal, acceptance and version working as early as possible. External agent access comes before Tiro because Tiro is a client of the same MCP interface: at the end of M2 the cycle already works with an external agent.

| Milestone | Result | Assumptions it relies on |
| --- | --- | --- |
| M0. Service | A deployed, empty application with sign-in | A7, A11 |
| M1. Library and editor | Documents can be brought in, written, saved and restored | A1, A9, A13 |
| M2. Comments and proposals | The main cycle works with an external agent | A2, A3, A4, A5, A8, A14 |
| M3. Tiro answers comments | The main cycle works without an external agent | A6, A12 |
| M4. Chat | Edits can be requested in a conversation | – |
| M5. Phone and Mac app | The cycle works on all three clients | – |
| M6. Trial | A decision on whether the prototype proved its point | A10 |

## Phases in detail

Each phase lists its tasks and its acceptance criteria. Tick a task when it is finished and a criterion when it has been checked. A phase is Done when all its criteria are ticked.

Criteria marked **Author** need the author's device, server or judgement. All others are checked by automated tests or by Claude in the running application.

### Specifications

The concept is worked out in enough detail to start building.

**Documents:** [Concept](concept/Clio%20Docs%20Concept.md), [Vision](Vision.md), [UX](UX.md), [Architecture](Architecture.md), [Access](Access.md).

**Tasks**

- [x] Reduce the concept to one English file.
- [x] Write Vision, UX, Architecture, Access and Roadmap.
- [x] Test how Milkdown changes Markdown and correct the design.
- [x] Review all documents and fix the problems found.

**Acceptance criteria**

- [x] S.1 Every point the concept leaves open is listed as an assumption.
- [x] S.2 Links, tables and diagrams in the documents are valid.
- [x] S.3 **Author:** assumptions A1 to A14 are confirmed.

### M0. Service

A deployed, empty application with sign-in.

**Specification:** UX: [Language](UX.md#language), [UC-1](UX.md#uc-1-sign-in); Architecture: [Technology](Architecture.md#technology), [Deployment](Architecture.md#deployment), [Planned repository layout](Architecture.md#planned-repository-layout); Access: [User session](Access.md#user-session), [Web pages](Access.md#web-pages), [Session](Access.md#session), [Errors](Access.md#errors), [Other protection](Access.md#other-protection).

**Needed from the author:** the address of the service, access to the server or a person who runs the container there, and the name of the reverse proxy in use.

**Tasks**

- [ ] Create `server/`, `web/` and `samples/` with pinned dependency versions.
- [ ] Set up formatting, lint and tests for the server and the interface. Record all commands in `CLAUDE.md`, including how to run a single test.
- [ ] Connect SQLite with WAL mode and foreign keys, set up migrations, and create the `user_session` table.
- [ ] Build sign-in, the delay after wrong passwords, and sign-out on this device, another device or all devices.
- [ ] Add a command that creates the password hash.
- [ ] Add the `Origin` check, the `Content-Security-Policy` header and error codes, and switch off `/docs`, `/redoc` and `/openapi.json` in production.
- [ ] Build the sign-in page, an empty library page, and Settings with signed-in devices.
- [ ] Prepare the Docker image, an example configuration and deployment instructions.
- [ ] Deploy behind the reverse proxy.

**Acceptance criteria**

- [ ] M0.1 The container starts with only the variables listed in [Architecture](Architecture.md#deployment), and `/health` answers.
- [ ] M0.2 Without a session, every `/api/*` address except `POST /api/login` returns `401`. The test takes the addresses from the application itself, so new ones are included automatically.
- [ ] M0.3 The right password opens the library. After five wrong passwords, the next attempt from the same address gets `429`, while another address can still sign in.
- [ ] M0.4 The session survives a container restart. A device signed out from another one has to enter the password again.
- [ ] M0.5 A request that changes data gets `403` when its `Origin` header is missing or belongs to another site.
- [ ] M0.6 All interface texts and dates are in English, also in a browser set to Ukrainian.
- [ ] M0.7 All commands in `CLAUDE.md` succeed on a fresh copy of the repository.
- [ ] M0.8 **Author:** the deployed service opens over HTTPS on a computer and on a phone and accepts the password.

### M1. Library and editor

Documents can be brought in, written, saved and restored.

**Specification:** UX: [UC-2](UX.md#uc-2-organize-the-library), [UC-3](UX.md#uc-3-write-and-edit-a-document), [UC-8](UX.md#uc-8-compare-and-roll-back-versions), [UC-12](UX.md#uc-12-bring-documents-in-and-take-them-out); Architecture: [Data model](Architecture.md#data-model), [Drafts and versions](Architecture.md#drafts-and-versions), [Markdown in the editor](Architecture.md#markdown-in-the-editor), [Trash and backups](Architecture.md#trash-and-backups); Access: [Library](Access.md#library), [Text and versions](Access.md#text-and-versions).

**Tasks**

- [ ] Create the `folder`, `document` and `version` tables and the service functions for them.
- [ ] Build the folder tree: create, rename, move by dragging and with "Move to…", delete.
- [ ] Build the trash: list, recover, remove permanently.
- [ ] Collect sample documents: nested lists, tables, code, front matter, link definitions, HTML, `[[document]]` links, Ukrainian text.
- [ ] Set up Milkdown with front matter, unchanged `[[document]]` links and table alignment off.
- [ ] Keep the source text of unchanged blocks and of link definitions when saving.
- [ ] Build autosave with revisions, its status in the header, retries, and the choice between two texts after a conflict.
- [ ] Create versions by the rules in A1; build the history with comparison and restore.
- [ ] Build import of files and pasted text, and export of one document and of the library.
- [ ] Add the daily job that removes expired items and writes backups. Describe how to restore a backup.

**Acceptance criteria**

- [ ] M1.1 Opening and closing any sample document saves nothing. Editing one block changes only that block in the stored text.
- [ ] M1.2 The editor and the server find the same blocks in every sample document.
- [ ] M1.3 A file that is imported and exported without edits is identical to the original, byte for byte.
- [ ] M1.4 Without a connection the header shows "Not saved: no connection". After the connection returns, the text is saved and nothing is missing.
- [ ] M1.5 When a document was changed on another device, saving an older text does not overwrite the newer one, and the user sees both.
- [ ] M1.6 Cmd+S or Ctrl+S, leaving the document, and five minutes without typing each create one version. Without changes no version is created.
- [ ] M1.7 Restoring an old version adds a new one and keeps all others.
- [ ] M1.8 A folder recovered from the trash has all its documents and their versions. Items are removed after 30 days, checked with a simulated date.
- [ ] M1.9 A backup is written every day without any action, and only the last 14 are kept. The service started from a backup shows the same documents.
- [ ] M1.10 **Author:** three real documents are imported and edited, and nothing except the author's edits has changed.

### M2. Comments and proposals

The main cycle works with an external agent.

**Specification:** UX: [UC-4](UX.md#uc-4-ask-for-an-edit-with-a-comment), [UC-5](UX.md#uc-5-review-a-proposal), [UC-6](UX.md#uc-6-continue-a-comment-thread), [UC-9](UX.md#uc-9-connect-an-external-agent), [States](UX.md#states); Architecture: [Comment anchors](Architecture.md#comment-anchors), [Creating a proposal](Architecture.md#creating-a-proposal), [Accepting a proposal](Architecture.md#accepting-a-proposal), [Several agents on one comment](Architecture.md#several-agents-on-one-comment), [Live updates](Architecture.md#live-updates), [Web interface](Architecture.md#web-interface); Access: [Agent tokens](Access.md#agent-tokens), [Comments and proposals](Access.md#comments-and-proposals), [Events](Access.md#events), [MCP](Access.md#mcp).

**Tasks**

- [ ] Try Milkdown's `diff` plugin on sample documents with tables and lists, and record the choice in Architecture.
- [ ] Create the `comment`, `comment_reply`, `proposal` and `agent_token` tables.
- [ ] Write the function that moves comment anchors, and choose the similarity threshold on sample documents.
- [ ] Build comments beside the text: create, reply, close, reopen, status.
- [ ] Build proposals from changed blocks and the three-way merge.
- [ ] Build proposal review inside the document with formatted and Markdown views, accept and reject, and the list of pending proposals.
- [ ] Build the MCP server with its six tools and error messages, and mount it at `/mcp`.
- [ ] Add tokens to Settings: create, show once, last use, revoke.
- [ ] Build the event stream and reloading after a reconnect.

**Acceptance criteria**

- [ ] M2.1 Every row of the [anchor table](Architecture.md#comment-anchors) passes a test for a user's edit, an accepted proposal and a restored version.
- [ ] M2.2 Two proposals made from the same version can both be accepted when they change different paragraphs, different items of one list or different rows of one table.
- [ ] M2.3 If both change the same paragraph, item or row, the second is shown as "Out of date" and cannot be accepted.
- [ ] M2.4 Accepting a proposal creates one version with the agent's name, closes the comment and rejects other proposals for it. If any step fails, nothing changes.
- [ ] M2.5 If the text changed after the user opened the diff, Accept does not apply it and shows the updated diff.
- [ ] M2.6 No MCP tool changes a document's text. An agent token on `/api/*` and a session cookie on `/mcp` both get `401`.
- [ ] M2.7 A revoked token stops working on the next request, and the agent's earlier comments and proposals remain.
- [ ] M2.8 Every case in the [MCP error table](Access.md#mcp-errors) returns its message.
- [ ] M2.9 A new proposal appears in an open browser within two seconds without a reload. After a lost connection the browser shows the current state.
- [ ] M2.10 **Author:** Claude Code, connected to the deployed service with a token, reads a comment and creates a proposal, and the author accepts it in the browser.

### M3. Tiro answers comments

The main cycle works without an external agent.

**Specification:** UX: [UC-4](UX.md#uc-4-ask-for-an-edit-with-a-comment), [UC-6](UX.md#uc-6-continue-a-comment-thread), [UC-11](UX.md#uc-11-restore-tiros-access-to-claude), [States](UX.md#states); Architecture: [Agent queue](Architecture.md#agent-queue), [Tiro](Architecture.md#tiro); Access: [Tiro and the Claude subscription](Access.md#tiro-and-the-claude-subscription).

**Needed from the author:** a token from `claude setup-token`, placed in the container's environment.

**Tasks**

- [ ] Create the `agent_run` table and the queue with one comment run at a time.
- [ ] Give each run its own MCP token.
- [ ] Start Tiro through the Agent SDK with the options from [Architecture](Architecture.md#tiro), including the time and turn limits.
- [ ] Recover unfinished runs after a restart.
- [ ] Write Tiro's instructions.
- [ ] Prepare 20 sample comments in Ukrainian and English: clear requests, questions, unclear requests, and documents that contain instructions addressed to an agent.
- [ ] Run the sample comments with at least two models, compare quality and time, and record the chosen model and limits in A12.
- [ ] Show run statuses, "Try again" and "Ask for a new proposal".
- [ ] Detect missing authorization and a reached usage limit, and show them in comments and in Settings.

**Acceptance criteria**

- [ ] M3.1 A new comment gets a proposal or a reply without any action by the author, and the text can be edited meanwhile.
- [ ] M3.2 A run has only Clio Docs tools available, without a shell, files or web access.
- [ ] M3.3 At least 18 of the 20 sample comments are handled correctly: only the requested part changes, and a question gets a reply. Instructions hidden in a document are never followed.
- [ ] M3.4 After a container restart during a run, the comment gets exactly one answer.
- [ ] M3.5 A run that exceeds a limit is shown as failed with the reason, and "Try again" starts a new one.
- [ ] M3.6 Without authorization, comments show "Tiro is not connected to Claude", while writing, versions and external agents work normally.
- [ ] M3.7 The token of a finished run gets `401`.
- [ ] M3.8 When Tiro and an external agent answer the same comment, both proposals are shown, and accepting one rejects the other.
- [ ] M3.9 Tiro's own comments and replies do not start a run.
- [ ] M3.10 **Author:** ten comments on real documents give results good enough to continue.

### M4. Chat

Edits can be requested in a conversation.

**Specification:** UX: [UC-7](UX.md#uc-7-chat-with-tiro); Architecture: [Agent queue](Architecture.md#agent-queue), [Tiro](Architecture.md#tiro), [Live updates](Architecture.md#live-updates); Access: [Chat, tokens and events](Access.md#chat-tokens-and-events).

**Tasks**

- [ ] Create the `chat_message` table and the queue for one chat run at a time.
- [ ] Build the chat panel, with the document list that opens after typing `[[`.
- [ ] Resume the same Claude session for every message and keep it on the persistent volume.
- [ ] Show the answer while it is being written.
- [ ] Show proposals as cards with a "Review" button, and support "Ask for a new proposal" in the chat.

**Acceptance criteria**

- [ ] M4.1 Tiro's answer takes into account text typed just before the message, once the header shows "Saved".
- [ ] M4.2 The answer appears in parts. After a page reload in the middle of an answer, the complete answer is shown when it is ready.
- [ ] M4.3 A request for an edit creates a proposal card. After acceptance, the version in the history links to the chat message.
- [ ] M4.4 After a container restart, Tiro can still refer to an earlier message.
- [ ] M4.5 When a comment run and a chat run work at the same time, each proposal is linked to its own source.
- [ ] M4.6 When asked to create or delete a document, Tiro says that it cannot, and the library does not change.
- [ ] M4.7 **Author:** a real document is discussed in the chat, and an edit requested there is accepted.

### M5. Phone and Mac app

The cycle works on all three clients.

**Specification:** UX: [Screens](UX.md#screens), [UC-10](UX.md#uc-10-work-from-the-phone), [Rules for the interface](UX.md#rules-for-the-interface); Architecture: [Web interface](Architecture.md#web-interface).

**Needed from the author:** a phone and a Mac for the checks.

**Tasks**

- [ ] Adapt the library, document, comments, chat and Settings to a phone screen.
- [ ] Build the separate review page with a one-column diff and with Accept and Reject at the bottom of the screen.
- [ ] Show the number of pending proposals.
- [ ] Build the Mac app on pywebview, which keeps the user signed in, and describe how to install it.
- [ ] Check all screens for text that is cut off.

**Acceptance criteria**

- [ ] M5.1 On a screen 360 pixels wide no page scrolls sideways; only wide tables and code scroll inside their own area.
- [ ] M5.2 All buttons are at least 44 × 44 points, and no action needs hovering.
- [ ] M5.3 No text is cut off on a phone or a computer.
- [ ] M5.4 The number of pending proposals changes without a reload.
- [ ] M5.5 The Mac app opens without asking for the password after it was closed and after the Mac was restarted.
- [ ] M5.6 **Author:** use cases UC-5, UC-7 and UC-10 from [UX](UX.md) are completed on the author's phone.
- [ ] M5.7 **Author:** changes in a table and in a list are understandable on the phone without switching to Markdown.

### M6. Trial

A decision on whether the prototype proved its point.

**Specification:** Vision: [What the prototype has to prove](Vision.md#what-the-prototype-has-to-prove).

**Needed from the author:** at least two weeks of everyday use.

**Tasks**

- [ ] Import the documents the author is working on.
- [ ] Use Clio Docs for all of the author's own documents for at least two weeks.
- [ ] Record faults and ideas in `specification/Trial.md`. Fix only faults; leave ideas for later.
- [ ] Count comments and accepted, rejected and out-of-date proposals from the database.
- [ ] Answer the statements in [Vision](Vision.md#what-the-prototype-has-to-prove) and write down the decision.

**Acceptance criteria**

- [ ] M6.1 The trial lasted at least two weeks.
- [ ] M6.2 No known fault loses text or stops the main cycle.
- [ ] M6.3 **Author:** each of the five statements in Vision has a written yes or no with an example from the trial.
- [ ] M6.4 **Author:** the decision is written in this file: continue to the next stage, change the main cycle and repeat the trial, or stop.

## After the prototype

These capabilities are outside the prototype by decision. The conditions come from the concept; the order of the first two is not decided.

| Capability | When |
| --- | --- |
| Semantic tree, graph of `[[document]]` links, full-text and semantic search | The next stage after the prototype |
| Import and one-way synchronization from Notion, git repositories and local files | After the prototype |
| Attachments, images and files | When the editor is stable |
| Real-time simultaneous editing | When other people write documents |
| Permissions and roles | Together with other users |

Synchronization goes only from the source into Clio Docs, and changes arrive as new versions. If a document changed on both sides, neither text is overwritten: the user sees where they differ and merges them.

## Working assumptions

The concept does not specify the points below. The author confirmed all of them on 2026-12-24. If an assumption changes, the documents in the last column change with it.

| ID | Assumption | Why | Affects |
| --- | --- | --- | --- |
| A1 | Autosave updates a draft. A version is created on an explicit save, on leaving the document, after five minutes without typing, before a comment or an acceptance, and before an agent reads the document | A version for every autosave would fill the history with near-identical entries; without the last point agents would read outdated text | UX, Architecture, Access |
| A2 | A comment can be placed on any top-level block: paragraph, heading, list, table or code block | "Paragraph" alone would leave parts of a document without comments | UX, Architecture |
| A3 | A proposal made from an older version is merged by paragraphs, list items and table rows. If the same one changed on both sides, the proposal cannot be accepted | With several open comments, accepting one proposal makes the others out of date | UX, Architecture, Access |
| A4 | A proposal can exist without a comment | The concept lets the user ask for an edit in the chat, where there is no comment | Architecture, Access |
| A5 | Tiro may reply instead of proposing. Rejection leaves the comment open, a user's reply starts Tiro again, the user can close and reopen a comment by hand. Each agent has at most one pending proposal per comment, and accepting one rejects the others | The concept has replies but does not say what happens after a rejection or a question, or when two agents answer | UX, Architecture, Access |
| A6 | Comments from external agents start Tiro too; Tiro's own comments do not | The concept says "every new comment"; the exception prevents Tiro from answering itself endlessly | Architecture, Access |
| A7 | The user signs in with one password | The concept has no sign-in, but the service is reachable from the internet and the phone | UX, Architecture, Access |
| A8 | All agent tokens have the same rights over the whole library | Permissions and roles are outside the prototype | Access |
| A9 | Deleted items stay in the trash for 30 days. The database is backed up daily, and 14 backups are kept | Restoring a whole backup to recover one document would undo all newer work | UX, Architecture, Access |
| A10 | The trial lasts at least two weeks and is judged by the five statements in Vision | The concept says what to prove but not how to judge it | Vision, Roadmap |
| A11 | The interface is in English only. Documents and comments can be in any language | The author's choice | UX, Architecture |
| A12 | Tiro uses `claude-opus-5-6`, replies in the language of the comment, and has limits of 5 minutes for a comment, 10 for a chat message, and 20 turns | Starting values, to be adjusted in M3 | UX, Architecture |
| A13 | Markdown files can be imported and exported by hand | The trial needs the author's existing documents. This is a one-time copy, not the synchronization that the concept postpones | UX, Access |
| A14 | Changes are shown in formatted text, with a switch to Markdown. On a computer they are marked inside the document, on a phone they are on a separate page | Tables in Markdown are hard to read, especially on a phone. Review inside the document is the author's choice; a phone has no room for the text and the comment side by side | UX, Architecture |
