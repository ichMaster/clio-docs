# Clio Docs: architecture

This file describes how the prototype is built: processes, data, and the mechanisms behind comments, proposals and versions. Endpoints and authentication are in [Access](Access.md). Marks such as (A1) refer to the [working assumptions](Roadmap.md#working-assumptions), which the concept does not specify.

## Overview

One FastAPI process serves the web interface, the REST API, the event stream and the MCP server, and runs the queue that starts Tiro. All data is in one SQLite file.

```mermaid
flowchart LR
    subgraph clients[Clients]
        B[Browser on a computer]
        P[Browser on a phone]
        M[Mac app, pywebview]
        X[External agents]
    end
    subgraph container[Docker container]
        subgraph app[FastAPI process]
            W[Static web files]
            R[REST API]
            E[SSE stream]
            C[MCP server at /mcp]
            S[Service functions]
            Q[Agent queue]
        end
        T[Tiro: claude subprocess]
        D[(SQLite file)]
    end
    A[Claude API]

    B & P & M --> W & R
    E --> B & P & M
    X -->|token| C
    R --> S
    C --> S
    S --> D
    S --> Q
    S --> E
    Q -->|starts| T
    T -->|token, 127.0.0.1| C
    T --> A
```

Three rules hold the design together:

1. **REST handlers and MCP tools call the same service functions.** Rules such as "accepting a proposal closes its comment" exist in one place.
2. **Tiro reaches documents only through `/mcp`,** like any external agent. The Agent SDK can also run MCP tools inside the application's process; that option is not used, because it would give Tiro a separate path.
3. **No MCP tool can change a document.** Accepting a proposal is possible only through the REST API with the user's session.

## Technology

| Part | Choice | Notes |
| --- | --- | --- |
| Language | Python 3.11 or later | Required by the MCP SDK 2.x |
| Server | FastAPI on uvicorn, one worker | The queue and the event stream keep state in the process, so a second worker would not see it |
| Database | SQLite through SQLAlchemy, migrations with Alembic | WAL mode and foreign keys switched on |
| MCP server | `mcp` 2.x | The server class is `MCPServer`; examples written for 1.x use a different API |
| Tiro | `claude-agent-sdk` for Python | Includes the `claude` program it starts |
| Editor | Milkdown 7 | Reads and writes Markdown |
| Interface | TypeScript without a framework, a text diff library | Built to static files that FastAPI serves |
| Mac app | pywebview | Opens the service's address in a window |

Versions checked on 2026-12-24: `mcp` 2.4.1, `claude-agent-sdk` 0.2.205, Milkdown 7.27.0, pywebview 6.2.1. Pin exact versions; patch releases of the Agent SDK can contain breaking changes.

## Main flow

```mermaid
sequenceDiagram
    actor U as User
    participant W as Web interface
    participant S as FastAPI process
    participant T as Tiro
    U->>W: Writes a comment on a paragraph
    W->>S: POST comment
    S->>S: Save draft as a version, store comment, queue a run
    S-->>W: SSE: comment waiting
    S->>T: Start with the comment ID
    T->>S: MCP read_document, list_comments
    T->>S: MCP create_proposal
    S-->>W: SSE: proposal created
    U->>W: Reviews the diff and accepts
    W->>S: POST accept
    S->>S: One transaction: new version, proposal accepted, comment closed
    S-->>W: SSE: document changed, comment closed
```

## Data model

The first five tables are the entities from the concept.

| Table | Main columns |
| --- | --- |
| `folder` | id, name, parent_id |
| `document` | id, name, folder_id, current_version_id, draft_text, draft_revision |
| `version` | id, document_id, text, author_type (user or agent), author_name, created_at, proposal_id |
| `comment` | id, document_id, author_type, author_name, text, state (open, closed), block_index, block_text, anchor_version_id, created_at, closed_at |
| `proposal` | id, document_id, comment_id (optional), base_version_id, agent_name, text, note, state (pending, accepted, rejected), created_at, decided_at |

The mechanisms below need four more:

| Table | Purpose |
| --- | --- |
| `comment_reply` | Replies in a comment thread: comment_id, author, text, time |
| `chat_message` | The conversation with Tiro: author, text, time, linked proposal |
| `agent_run` | One execution of Tiro for a comment or a chat message: state (queued, running, done, failed), error, times |
| `agent_token` | Tokens of external agents: name, hash, created, last used, revoked |

`comment_id` in `proposal` is optional because an edit requested in the chat has no comment (A4). `version` rows are never updated; they are removed only when their document is deleted.

## Mechanisms

### Drafts and versions

The concept asks for both autosave and a version for every save. Storing a full copy of the text every few seconds would fill the history with near-identical entries, so the two are separated (A1):

- **Autosave** writes to `document.draft_text` and increases `draft_revision`. The request carries the revision the editor started from; if it is out of date, the server answers `409` and nothing is overwritten.
- **A version** is created from the draft when the user saves explicitly, leaves the document or stops typing for five minutes, and also just before a comment is stored or a proposal is accepted. If the draft equals the current version, no version is created.

Agents read the current version, never the draft.

### Markdown in the editor

Milkdown parses Markdown into its own structure and writes it back out, and the result is not always the original text. A test with Milkdown 7.27.0 showed two effects:

- `[[Other document]]` becomes `\[\[Other document]]`. This would damage links that the concept allows the user to write. Replacing the `text` handler in Milkdown's `remarkStringifyOptionsCtx` prevented it in the same test. The replacement must be in place before the first real document is edited.
- Some formatting is normalized, for example `| --- |` in tables becomes `| - |`. A second save produced no further changes.

Therefore opening a document must not save it. The editor sends a draft only after the user changes something. The proposal diff compares Markdown texts, so agents' proposals are not passed through Milkdown before comparison.

### Comment anchors

Markdown has no paragraph identifiers, and adding markers to the text would break the rule that the text is plain Markdown. The anchor is stored in the comment instead: the number of the block, its text and the version it refers to. A block is any top-level Markdown element (A2).

When a new version is created, the server compares the blocks of the old and new versions and moves the anchor of every open comment:

| What happened to the block | Result |
| --- | --- |
| Unchanged or moved | The anchor follows it |
| Edited | The anchor stays on the edited block |
| Split into several | The anchor goes to the first part |
| Merged into another block | The anchor goes to the merged block |
| Deleted | The comment closes |

The comparison must decide whether a block was edited or was deleted and replaced by another one. It uses text similarity with a fixed threshold, chosen from test documents. The same function handles user edits, accepted proposals and rollbacks.

### Accepting a proposal

A proposal stores the full proposed text and the version it was made from. Several comments are often open at once, so accepting one proposal makes the others out of date. The server therefore merges by blocks, using the base version, the current text and the proposed text (A3):

- If the blocks changed by the proposal are unchanged in the current text, the merge succeeds, and the user sees the diff between the current and the merged text.
- If both changed the same block, the proposal has a conflict and cannot be accepted. The user can ask for a new one.

Acceptance runs in one transaction: save the draft as a version, merge, create the version with the agent as author, mark the proposal accepted, close the comment and move the other anchors. If the text changed after the user opened the diff, the server answers `409` and the interface shows the updated diff, so the user never accepts text they have not seen.

### Agent queue

- A new comment or a user's reply creates an `agent_run` row and adds it to an `asyncio` queue. Tiro's own comments and replies do not start a run (A6).
- At most one comment run and one chat run are active at a time. Anthropic's hosting guide suggests 1 GiB of memory per running agent as a starting point, so the server needs about 2 GiB for agents.
- A comment run is done when it has created a proposal or a reply. Otherwise it is marked failed with a reason. Each run has a time limit and a turn limit.
- At start-up, runs left in the queued or running state are queued again, because the in-process queue is lost on restart. Before restarting a comment run, the server checks whether it had already created its proposal or reply.

### Tiro

For each run, the server starts the Agent SDK with these options:

| Option | Value | Reason |
| --- | --- | --- |
| `tools` | `[]` | Removes built-in tools such as the shell and file access; only MCP tools remain |
| `mcp_servers` | `http://127.0.0.1:<port>/mcp` with Tiro's token | The same interface as external agents |
| `allowed_tools` | `["mcp__clio__*"]` | Runs these tools without a permission request |
| `permission_mode` | `"dontAsk"` | Anything else is refused instead of waiting for an answer |
| `strict_mcp_config` | `True` | Ignores MCP servers from other configuration |
| `setting_sources` | `[]` | Ignores user and project settings files |

A comment run starts a new session and gets the comment's ID. The chat is one session that is resumed for every message. Session files are on disk under `CLAUDE_CONFIG_DIR`, which must be on the persistent volume.

Document text can contain instructions addressed to an agent, for example in pasted web content. Tiro may follow them by mistake, but it has no tools beyond reading, commenting and proposing, and the user sees each proposal before it takes effect.

### Live updates

The browser opens one SSE connection. Events carry identifiers and states, not document text; the interface then requests what it needs through REST. Parts of Tiro's chat answer are the exception and are sent directly. After a reconnect the interface reloads the open document, comments and proposals, so the server does not store past events.

## Web interface

One TypeScript application serves all three clients, with a responsive layout for phones. Version and proposal diffs are computed in the browser from two texts that the server returns.

The Mac app is a small pywebview program that opens the service's address. It must start with `private_mode=False`: the default is private mode, which discards cookies, so the user would have to sign in at every launch.

## Deployment

The service runs in one Docker container behind an HTTPS reverse proxy. One persistent volume holds the SQLite file and Claude's session files. The proxy must not buffer `/api/events`, and uvicorn must trust the proxy's forwarded headers.

| Variable | Purpose |
| --- | --- |
| `CLIO_PUBLIC_URL` | The public address, used for cookies, the MCP host allowlist and the address shown in Settings |
| `CLIO_DATA_DIR` | Directory on the persistent volume |
| `CLIO_PASSWORD_HASH` | Hash of the user's password |
| `CLIO_SECRET_KEY` | Key for signing session cookies |
| `CLAUDE_CODE_OAUTH_TOKEN` | Tiro's authorization, see [Access](Access.md#tiro-and-the-claude-subscription) |
| `CLAUDE_CONFIG_DIR` | Directory for Claude's session files, on the persistent volume |

Back up the database with SQLite's `VACUUM INTO` or its backup function. Copying the file while the service is running can produce a damaged copy.

## Planned repository layout

```text
server/     FastAPI application: REST, MCP, services, models, agent queue
web/        TypeScript interface
mac/        pywebview program
tests/      Server tests
```

## Main risks

| Risk | How the design handles it |
| --- | --- |
| Comment anchors move to the wrong paragraph | One function with its own tests for every row of the anchor table, before the interface is built on it |
| The editor changes Markdown the user did not touch | No save without a user change; a test that opens and saves sample documents and compares the text |
| Claude subscription access changes or ends | External agents use the same interface and do not depend on it; Tiro can use an API key without code changes |
| Diffs of long documents are hard to read | Unchanged parts are folded; the trial in the Roadmap checks this on real documents |
