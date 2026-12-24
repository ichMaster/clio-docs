# Clio Docs: roadmap

This file shows the progress of the prototype, the order of work, what follows it, and the assumptions made where the concept is silent. It sets no deadlines.

## Progress

| Phase | Status | Started | Finished | Claude's working time |
| --- | --- | --- | --- | --- |
| Specifications | Done | 2026-12-24 18:13 | 2026-12-24 22:46 | 14 min |
| M0. Service | Not started | – | – | – |
| M1. Library and editor | Not started | – | – | – |
| M2. Comments and proposals | Not started | – | – | – |
| M3. Tiro answers comments | Not started | – | – | – |
| M4. Chat | Not started | – | – | – |
| M5. Phone and Mac app | Not started | – | – | – |
| M6. Trial | Not started | – | – | – |

- The status is Not started, In progress or Done. A phase is Done only when every point of its "Done when" has been checked. The author decides this for M6.
- Working time runs from the author's message to Claude's last action in reply. The time the author spends reading, testing or away is not counted. `python3 tools/claude_time.py` calculates it from the Claude Code session logs on the author's computer; `--since` and `--until` select one phase. The result is recorded here when the phase ends, because Claude Code deletes old logs.

## Order of work

The order gets the main cycle of comment, proposal, acceptance and version working as early as possible. External agent access comes before Tiro because Tiro is a client of the same MCP interface: at the end of M2 the cycle already works with an external agent.

| Milestone | Result | Assumptions it relies on |
| --- | --- | --- |
| M0. Service | A deployed, empty application with sign-in | A7, A11 |
| M1. Library and editor | Documents can be brought in, written, saved and restored | A1, A9, A11, A13 |
| M2. Comments and proposals | The main cycle works with an external agent | A2, A3, A4, A5, A8, A14 |
| M3. Tiro answers comments | The main cycle works without an external agent | A6, A12 |
| M4. Chat | Edits can be requested in a conversation | – |
| M5. Phone and Mac app | The cycle works on all three clients | – |
| M6. Trial | A decision on whether the prototype proved its point | A10 |

## Prototype milestones

### M0. Service

- FastAPI application, SQLite database with migrations, Docker image, HTTPS through the reverse proxy.
- Sign-in, sign-out on one or all devices, and sessions stored in the database.
- Interface texts in Ukrainian and English, with a language switch.
- Build, lint and test commands for the server and the interface, recorded in `CLAUDE.md`.

**Done when** the deployed service asks for a password on a computer and on a phone, in Ukrainian by default and in English after switching, and its data survives a container restart. A device that was signed out from another one has to enter the password again.

### M1. Library and editor

- Folder tree: create, rename, move, delete to the trash, recover.
- Milkdown editor with autosave that keeps the source text of unchanged blocks, `[[document]]` links and front matter.
- Import of Markdown files and pasted text; export of one document and of the whole library.
- Version history: list, compare, restore.
- Daily database backup.

**Done when** the author can import a real document, edit it, return to an earlier version, recover it from the trash, export it, and restore the database from a backup. A test edits one block in each sample document and confirms that nothing else changed.

### M2. Comments and proposals

- A trial of Milkdown's `diff` plugin, to choose how changes are shown.
- Comments on blocks, replies, reopening, and anchors that follow the text.
- Proposals made of changed blocks: merge with the current text, diff, accept, reject.
- MCP server with its six tools and error messages, and token management in Settings.
- Event stream, so that new proposals appear without a reload.

**Done when** Claude Code, connected with a token, reads a comment and creates a proposal, and the author accepts it in the browser. Two proposals made from the same version can both be accepted when they change different paragraphs, different items of one list or different rows of one table. Every row of the [anchor table](Architecture.md#comment-anchors) has a test.

### M3. Tiro answers comments

- Agent queue, run states, retry, recovery after a restart.
- Tiro through the Agent SDK, connected to `/mcp`, with built-in tools removed and a separate token for each run.
- Tiro's instructions, checked on a set of sample comments; choice of the model and the limits.
- Messages for missing authorization and reached usage limits.

**Done when** a new comment gets a proposal without any action by the author, and a container restart during a run neither loses the comment nor produces two proposals. When an external agent answers the same comment, both proposals are shown.

### M4. Chat

- One conversation for the whole library, with document references.
- Answers shown as they are written; proposals shown as cards in the conversation.

**Done when** the author can discuss a document in the chat, including text typed a moment earlier, ask for an edit and accept the resulting proposal, and the conversation continues after a restart.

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
| A11 | The interface is in Ukrainian and English, Ukrainian by default | The author's choice | UX, Architecture, Access |
| A12 | Tiro uses `claude-opus-5-6`, replies in the language of the comment, and has limits of 5 minutes for a comment, 10 for a chat message, and 20 turns | Starting values, to be adjusted in M3 | UX, Architecture |
| A13 | Markdown files can be imported and exported by hand | The trial needs the author's existing documents. This is a one-time copy, not the synchronization that the concept postpones | UX, Access |
| A14 | Changes are shown in formatted text, with a switch to Markdown | Tables in Markdown are hard to read, especially on a phone | UX, Architecture |
