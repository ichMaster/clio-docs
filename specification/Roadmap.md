# Clio Docs: roadmap

This file gives the order of work for the prototype, what follows it, and the assumptions made where the concept is silent. It has no dates.

## Order of work

The order gets the main cycle of comment, proposal, acceptance and version working as early as possible. External agent access comes before Tiro because Tiro is a client of the same MCP interface: at the end of M2 the cycle already works with an external agent.

| Milestone | Result | Assumptions it relies on |
| --- | --- | --- |
| M0. Service | A deployed, empty application with sign-in | A7 |
| M1. Library and editor | Documents can be written, saved and restored | A1, A9 |
| M2. Comments and proposals | The main cycle works with an external agent | A2, A3, A4, A5, A8 |
| M3. Tiro answers comments | The main cycle works without an external agent | A6 |
| M4. Chat | Edits can be requested in a conversation | – |
| M5. Phone and Mac app | The cycle works on all three clients | – |
| M6. Trial | A decision on whether the prototype proved its point | A10 |

## Prototype milestones

### M0. Service

- FastAPI application, SQLite database with migrations, Docker image, HTTPS through the reverse proxy.
- Sign-in, sign-out and session cookie.
- Build, lint and test commands, recorded in `CLAUDE.md`.

**Done when** the deployed service asks for a password on a computer and on a phone, and its data survives a container restart.

### M1. Library and editor

- Folder tree: create, rename, move, delete.
- Milkdown editor with autosave, and the fix that keeps `[[document]]` links unchanged.
- Version history: list, compare, restore.
- Database backup.

**Done when** the author can move a real document into Clio Docs, edit it, return to an earlier version, and restore the database from a backup. A test confirms that opening a document does not change its text.

### M2. Comments and proposals

- Comments on blocks, replies, and anchors that follow the text.
- Proposals: merge with the current text, diff, accept, reject.
- MCP server with its six tools, and token management in Settings.
- Event stream, so that new proposals appear without a reload.

**Done when** Claude Code, connected with a token, reads a comment and creates a proposal, and the author accepts it in the browser. Two proposals for different paragraphs, made from the same version, can both be accepted. Every row of the [anchor table](Architecture.md#comment-anchors) has a test.

### M3. Tiro answers comments

- Agent queue, run states, retry, recovery after a restart.
- Tiro through the Agent SDK, connected to `/mcp`, with built-in tools removed.
- Tiro's instructions: when to propose, when to reply, change only what the comment asks for.
- Messages for missing authorization and reached usage limits.

**Done when** a new comment gets a proposal without any action by the author, and a container restart during a run neither loses the comment nor produces two proposals.

### M4. Chat

- One conversation for the whole library, with document references.
- Answers shown as they are written; proposals shown as cards in the conversation.

**Done when** the author can discuss a document in the chat, ask for an edit and accept the resulting proposal, and the conversation continues after a restart.

### M5. Phone and Mac app

- Phone layout for reading, chat, the list of pending proposals and the diff.
- Mac app on pywebview that keeps the user signed in.

**Done when** the author can complete UC-5, UC-7 and UC-10 from [UX](UX.md) on a phone, and the Mac app opens without asking for the password again.

### M6. Trial

The author uses Clio Docs for all their own documents for at least two weeks. During this time only faults are fixed; ideas for new features are written down. At the end, the author answers the questions in [Vision](Vision.md#what-the-prototype-has-to-prove).

**Done when** there is a written decision: continue to the next stage, change the main cycle and repeat the trial, or stop.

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

The concept does not specify the points below. The author confirmed the choices in the second column on 2026-12-24. If one of them changes later, the documents in the last column change with it.

| ID | Assumption | Why | Affects |
| --- | --- | --- | --- |
| A1 | Autosave updates a draft. A version is created on an explicit save, on leaving the document, after five minutes without typing, and before a comment or an acceptance | A version for every autosave would fill the history with near-identical entries | UX, Architecture |
| A2 | A comment can be placed on any top-level block: paragraph, heading, list, table or code block | "Paragraph" alone would leave parts of a document without comments | UX, Architecture |
| A3 | A proposal made from an older version is merged by blocks. If the same block changed on both sides, it cannot be accepted | With several open comments, accepting one proposal makes the others out of date | UX, Architecture, Access |
| A4 | A proposal can exist without a comment | The concept lets the user ask for an edit in the chat, where there is no comment | Architecture, Access |
| A5 | Tiro may reply instead of proposing. Rejection leaves the comment open, a user's reply starts Tiro again, the user can close a comment by hand, and a comment has at most one pending proposal | The concept has replies but does not say what happens after a rejection or a question | UX, Architecture, Access |
| A6 | Comments from external agents start Tiro too; Tiro's own comments do not | The concept says "every new comment"; the exception prevents Tiro from answering itself endlessly | Architecture, Access |
| A7 | The user signs in with one password | The concept has no sign-in, but the service is reachable from the internet and the phone | UX, Architecture, Access |
| A8 | All agent tokens have the same rights over the whole library | Permissions and roles are outside the prototype | Access |
| A9 | Deletion is permanent after a confirmation; there is no trash folder | The smallest option; database backups cover mistakes | UX, Access |
| A10 | The trial lasts at least two weeks and is judged by the five statements in Vision | The concept says what to prove but not how to judge it | Vision, Roadmap |
