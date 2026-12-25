# Access — endpoints, permissions and MCP tools

**Status:** planned; built in v0.1–v0.5, see [Mapping to the roadmap](#mapping-to-the-roadmap).

This file lists every address the service answers on, who may call it and how the caller proves who they are. The REST addresses, events and MCP tools are contracts ([ARCHITECTURE.md](../ARCHITECTURE.md#contracts)). Marks such as (A7) refer to the [decisions](../ROADMAP.md#decisions-the-owner-2026-12-24) on points the [concept](clio-docs-concept-en.md) does not specify.

## Who can do what

| Action | User | Tiro | External agent | Not signed in |
| --- | --- | --- | --- | --- |
| Read documents and comments | Yes | Yes | Yes | No |
| Leave comments and replies | Yes | Yes | Yes | No |
| Create proposals | No | Yes | Yes | No |
| Accept or reject proposals | Yes | No | No | No |
| Create, edit, move or delete documents and folders | Yes | No | No | No |
| Import and export Markdown | Yes | No | No | No |
| Use the trash | Yes | No | No | No |
| See history and restore versions | Yes | No | No | No |
| Chat with Tiro | Yes | – | No | No |
| Manage agent tokens | Yes | No | No | No |

Tiro and external agents have the same rights. Every token gives access to the whole library; there are no per-token or per-document permissions in the prototype (A8).

## Authentication

| Caller | Proof | Accepted on |
| --- | --- | --- |
| User | Session cookie, issued after entering the password | `/api/*` |
| External agent | `Authorization: Bearer <token>` | `/mcp` |
| Tiro | The same header, with a token the server creates for each run, keeps only in memory and discards when the run ends | `/mcp` |

An agent token is not accepted on `/api/*`, and a session cookie is not accepted on `/mcp`. This is what prevents an agent from accepting its own proposal.

### User session

- There is one password (A7). Only its hash is stored, in `CLIO_PASSWORD_HASH`.
- The cookie `__Host-clio_session` holds a random value; the database stores a hash of this value and the address of the service, together with the device. It is `HttpOnly`, `Secure` and `SameSite=Lax`, and the session expires after 30 days without use. The time of the last use is written at most once a minute, and the cookie is renewed with it. At an address without HTTPS the cookie is named `clio_session` and is not `Secure`, because browsers would refuse it otherwise. That is `CLIO_HOME_URL` (A15), and `CLIO_PUBLIC_URL` on the same computer for development and tests.
- The user can end one session or all of them, for example after losing a phone. An ended session stops working on the next request.
- After five wrong passwords from one network address, further attempts from that address have to wait: one minute, then twice as long after each further wrong password, up to one hour. The right password or a day without attempts resets this. The numbers are kept in memory, so a restart resets them too. The limit is not shared between addresses, so another person's attempts cannot lock the user out.
- Requests that change data must have an `Origin` header equal to `CLIO_PUBLIC_URL`, or to `CLIO_HOME_URL` when they arrive on the port of the home network. Other websites therefore cannot send them on the user's behalf.
- The two addresses have separate sessions: the value of a cookie from one is not accepted at the other, under any name. Settings lists the sessions of both.

### Agent tokens

- A token is 32 random bytes with the prefix `clio_`, so it can be recognized in logs and by secret scanners.
- The database stores only its SHA-256 hash. The token is shown once, when it is created.
- A revoked token stops working on the next request, because every request is checked.
- The token's name is the author name on everything the agent creates. The name comes from the token, not from the request, so an agent cannot use another name. Two valid tokens cannot have the same name, and "Tiro" is reserved. A new token with the name of a revoked one continues the work of that agent.
- The time of the last use is written at most once a minute.

The check uses the MCP SDK's `TokenVerifier`. The SDK is built for OAuth and requires an `issuer_url`; Clio Docs has no OAuth server, so clients that can connect only through an OAuth sign-in are not supported. Clients that let the user set a request header are.

### Tiro and the Claude subscription

Tiro uses the user's own Claude subscription. The user authorizes it by hand:

1. Run `claude setup-token` on a computer that has Claude Code and a browser, and approve the request.
2. Put the printed token into `CLAUDE_CODE_OAUTH_TOKEN` in the container's environment.
3. Restart the container.

[DEPLOY.md](../../docs/DEPLOY.md#connect-tiro-to-claude) has the commands. Things to know:

- The token is valid for one year and needs a paid Claude plan (Pro, Max, Ultra, Team or Enterprise).
- `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` must not be set in the container. They take precedence over the subscription token. The server also empties both for the `claude` program.
- The web interface must not offer a Claude sign-in. Anthropic does not allow third-party developers to offer claude.ai login or its rate limits in their products without prior approval ([Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)). The prototype is for its author's own use. Before anyone else uses Clio Docs, switch to an API key or check the current terms.

### Why Tiro could not answer

A comment carries the reason of the last failed run in `failure`. The interface has a text for each code:

| Code | Reason |
| --- | --- |
| `not_connected` | Claude does not accept the authorization, or there is none |
| `usage_limit` | The usage limit of the subscription is reached |
| `too_long` | The run exceeded the time limit |
| `too_many_turns` | The run exceeded the turn limit |
| `no_answer` | The run ended without a proposal or a reply |
| `interrupted` | The service was stopped three times during this run |
| `unavailable` | Everything else, for example no network or an error of Claude |

## Web pages

| Address | Response | Access |
| --- | --- | --- |
| `GET /` | The web interface | Public; contains no data |
| `GET /d/{document_id}` | The web interface with a document open | Public; contains no data |
| `GET /d/{document_id}/history` | The web interface with the history of a document | Public; contains no data |
| `GET /f/{folder_id}` | The web interface with a folder of the library open | Public; contains no data |
| `GET /proposals/{proposal_id}` | The web interface with the review of one proposal. On a computer a waiting proposal opens in its document, at `/d/{document_id}#proposal-{proposal_id}` | Public; contains no data |
| `GET /trash`, `/proposals`, `/chat`, `/settings` | The web interface on that screen | Public; contains no data |
| `GET /assets/*` | Scripts and styles | Public |
| `GET /health` | `{"status": "ok"}` | Public |
| `GET /.well-known/oauth-protected-resource/mcp` | Description of the MCP address, published by the MCP SDK | Public; contains no data |

FastAPI also publishes `/docs`, `/redoc` and `/openapi.json` by default, without authentication. They are switched off.

## REST API

All addresses need the user's session, except `POST /api/login`. Requests and responses are JSON. A name has 1 to 200 characters, a text at most 5 million.

### Session

| Method and address | Purpose |
| --- | --- |
| `POST /api/login` | Check `password` and set the cookie. `401` with `wrong_password`, or `429` with `too_many_attempts` and `retry_after` in seconds |
| `POST /api/logout` | End this session |
| `POST /api/logout-all` | End all sessions, including this one |
| `GET /api/sessions` | Signed-in devices, the last used first: `id`, `device_name`, `created_at`, `last_used_at`, `current` for the caller's own |
| `DELETE /api/sessions/{id}` | End one session |
| `GET /api/session` | `valid`, and in `tiro` whether Claude answers Tiro: `connected`, `not_connected` or `usage_limit`, as the last run has shown |

### Library

| Method and address | Purpose |
| --- | --- |
| `GET /api/tree` | All folders and documents, without text; for each document the time and the author of its last version, and the numbers of `open_comments` and `waiting_proposals` |
| `POST /api/folders` | Create a folder: `name`, `parent_id` |
| `PATCH /api/folders/{id}` | Rename (`name`) or move (`parent_id`, `null` for the top level). `409` with `folder_into_itself` for a move into itself or a folder inside it |
| `DELETE /api/folders/{id}` | Move to the trash with everything inside |
| `POST /api/documents` | Create a document: `name`, `folder_id`, `text` (optional, used for import) (A13) |
| `GET /api/documents/{id}` | Draft text, `draft_revision`, `current_version_id` |
| `PATCH /api/documents/{id}` | Rename (`name`) or move (`folder_id`, `null` for the top level) |
| `DELETE /api/documents/{id}` | Move to the trash with its versions, comments and proposals (A9) |
| `GET /api/documents/{id}/export` | Download the text as an `.md` file |
| `GET /api/export` | Download the whole library as a ZIP archive of `.md` files in folders |
| `GET /api/trash` | Deleted folders and documents, the last deleted first: `kind` (`folder` or `document`), `id`, `name`, the folder it `was_in`, the number of `documents` in a folder, and the date of permanent removal |
| `POST /api/trash/{kind}/{id}/recover` | Return an item to its folder, or to the top level if the folder no longer exists or is in the trash itself |
| `DELETE /api/trash/{kind}/{id}` | Remove one item permanently |
| `DELETE /api/trash` | Empty the trash |

### Text and versions

| Method and address | Purpose |
| --- | --- |
| `PUT /api/documents/{id}/draft` | Autosave: `text`, `draft_revision`. Returns the new revision. `409` with `document_changed` and the current `document` if the revision is out of date and the text differs |
| `GET /api/documents/{id}/versions` | List of versions, the last one first, without text: `number`, author, `reason`, `restored_number`, `created_at`, and for an accepted proposal `proposal_id` and the `comment_text` it answered |
| `POST /api/documents/{id}/versions` | Create a version from the draft: `reason` (`saved`, `left` or `conflict`), and optionally `draft` with `text` and `draft_revision` to autosave in the same step. A page that is being closed adds the `previous_text` of a request it has no answer to yet; if the draft has exactly this text, its revision does not matter |
| `GET /api/versions/{id}` | One version with its text |
| `POST /api/documents/{id}/restore` | Create a new version from an old one: `version_id`. Returns the document with its new text |

### Comments and proposals

| Method and address | Purpose |
| --- | --- |
| `GET /api/documents/{id}/comments` | Comments in the order of the text, with status, replies and proposals; `?state=open` (default), `closed` or `all`. `status` is one of the [states](UX.md#states): `open`, `waiting`, `working`, `ready`, `out_of_date`, `replied`, `failed`, `rejected` or `closed`; `failure` is the [reason](#why-tiro-could-not-answer) of a failed run or `null`. `block_index` belongs to the text of the returned `draft_revision` and is `null` if the block was deleted |
| `POST /api/documents/{id}/comments` | Create a comment: `draft_revision`, `block_index`, `block_text`, `text`. Queues Tiro. `409` with `document_changed` if the revision is out of date, because the number could then mean another block; `422` with `no_such_block` if the document has no block with this text |
| `POST /api/comments/{id}/replies` | Reply: `text`. Queues Tiro. `409` with `comment_closed` |
| `POST /api/comments/{id}/close` | Close; rejects its pending proposals |
| `POST /api/comments/{id}/reopen` | Reopen a closed comment. `409` with `block_deleted` if its block no longer exists; then a `place` with `draft_revision`, `block_index` and `block_text` is needed. Does not queue Tiro |
| `POST /api/comments/{id}/retry` | Queue Tiro again after a failure; without one it does nothing. `409` with `comment_closed` |
| `GET /api/proposals` | The pending proposals of all documents outside the trash, the oldest first |
| `GET /api/proposals/{id}` | The `current` text, the `merged` one, `conflicts` with the `current` and the `proposed` part of each and the number of the `block` in the current text after which it is shown (0 for the beginning), and `draft_revision`. Without a merged text the proposal is out of date or already decided |
| `POST /api/proposals/{id}/accept` | Accept: `draft_revision` as the user saw it. Returns the document with its new text. `409` with `document_changed`, `proposal_out_of_date` or `proposal_decided`, and the current `proposal` |
| `POST /api/proposals/{id}/reject` | Reject. `409` with `proposal_decided` if it was accepted |
| `POST /api/proposals/{id}/redo` | Reject an out-of-date proposal and ask Tiro for a new one, in the comment or, from v0.5, in the chat it came from. `409` with the current `proposal`: `proposal_without_comment` for one of an external agent without a comment, because the server cannot start that agent; `document_changed` if the proposal can be accepted now; `proposal_decided` |

### Chat, tokens and events

| Method and address | Purpose |
| --- | --- |
| `GET /api/chat/messages` | The conversation, newest page first |
| `POST /api/chat/messages` | Send a message: `text`, `document_ids`. Queues Tiro |
| `GET /api/agent-tokens` | The valid tokens: name, time of creation and of the last use; never the tokens themselves |
| `POST /api/agent-tokens` | Create a token: `name`. The only response that contains the token, with the address for the agent, `mcp_address`. It is always the public one, because `/mcp` refuses the home address. `409` with `name_taken` |
| `DELETE /api/agent-tokens/{id}` | Revoke |
| `GET /api/events` | The SSE stream |

### Events

| Event | Sent when |
| --- | --- |
| `ready` | The stream has begun. Changes from before are not sent, so the interface reads what is open once more |
| `tree.changed` | A folder or document is created, renamed, moved or deleted |
| `document.changed` | A document gets a new draft or version; carries `document_id` and `draft_revision` |
| `comment.changed` | A comment is created, answered, closed or reopened, or its status changes; carries `document_id` and `comment_id` |
| `proposal.changed` | A proposal is created, accepted or rejected; carries `document_id` and `proposal_id` |
| `chat.delta` | Tiro writes the next part of a chat answer |
| `chat.message` | A chat message is complete |
| `agent.status` | A run shows that Tiro has lost or regained the connection to Claude; carries `state`, as `tiro` in `GET /api/session` |

### Errors

| Code | Meaning |
| --- | --- |
| `401` | No valid session (`not_signed_in`), or a wrong password (`wrong_password`) |
| `403` | Wrong `Origin` header (`wrong_origin`) |
| `404` | The object or the address does not exist (`not_found`) |
| `409` | The object changed since the caller read it, or a proposal is out of date. The body contains the current state |
| `422` | The request is malformed (`invalid_request`) |
| `429` | Too many sign-in attempts from this address (`too_many_attempts`) |

The body of every error has a `code`, for example `proposal_out_of_date`, and no text for the user. The interface shows its own message for each code.

## MCP

The address is `{CLIO_PUBLIC_URL}/mcp`, with the Streamable HTTP transport.

| Tool | Parameters | Result |
| --- | --- | --- |
| `list_documents` | – | Folders and documents with their IDs, without the trash |
| `read_document` | `document_id`, `first_block` (1 by default) | `version_id` and the text as numbered blocks. Saves the draft as a version first, so the text is current (A1). A document of more than about 100,000 characters comes in parts: `next_block` is the `first_block` of the next one, or `null` at the end |
| `list_comments` | `document_id`, `state` (`open` by default, `closed` or `all`) | `version_id` and the comments with the block numbers of that version, replies and proposals. Saves the draft first, like `read_document` |
| `create_comment` | `document_id`, `version_id`, `block_index`, `text` | The new comment's ID |
| `reply_to_comment` | `comment_id`, `text` | The new reply's ID |
| `create_proposal` | `document_id`, `base_version_id`, `changes`, `comment_id` (optional), `note` (optional) | The new proposal's ID |

- Blocks are numbered from 1. Link definitions are returned without a number and cannot be changed by an agent.
- `changes` lists only the blocks to change, each at most once. Each entry has an `action` (`replace`, `insert_after` or `delete`), a `block` number from `read_document`, and `text` except for `delete`. Block `0` with `insert_after` means the start of the document.
- `comment_id` is left out when the edit was not requested in a comment (A4).
- A new proposal replaces a pending one only from the same agent for the same comment (A5).
- A comment made by an external agent also starts Tiro (A6).
- There are no tools for accepting proposals, for creating or deleting documents, or for reading version history.

Example for Claude Code:

```bash
claude mcp add --transport http clio https://docs.example.com/mcp \
  --header "Authorization: Bearer clio_…"
```

### MCP errors

A missing or revoked token gets `401` for the whole request. All other cases are reported as a tool error (`ToolError` in the SDK), whose text the agent can read and act on:

| Case | What the message tells the agent |
| --- | --- |
| The document does not exist or is in the trash | Call `list_documents` |
| The version does not belong to the document | Call `read_document` and use its `version_id` |
| The block number does not exist in that version | The valid range |
| The comment does not exist or belongs to another document | Call `list_comments` |
| `create_comment`: the block has been deleted since that version | Read the document again |
| `create_proposal` or `reply_to_comment`: the comment is closed | Do not try again |
| `create_proposal`: the changes leave the text as it was, or it has them already | Send a reply instead, if there is something to say |
| `create_proposal`: a block is changed twice | Put everything for one block into one change |
| `create_proposal`: the text for a block is empty | Use `delete` to remove a block |
| `create_proposal`: a neighbouring block would become a part of the new text, for example after an unclosed code fence | Write a text that stands alone, or replace the other block too |
| `create_proposal`: without a deleted block, the blocks before and after it would become one, such as two lists | Put the text of both into a replacement of one, and delete the other too |

A run of Tiro gets two more:

| Case | What the message tells Tiro |
| --- | --- |
| The run was stopped, or its comment was closed | Nothing was saved; stop now |
| `reply_to_comment` or `create_proposal` for another comment | The one comment that it was asked to answer |

A proposal made from an older version of the same document is not an error; it is merged as described in [ARCHITECTURE.md](../ARCHITECTURE.md#accepting-a-proposal) (A3).

### Mounting `/mcp` in FastAPI

`server/mcp_server.py` keeps no sessions (`stateless_http`), answers with plain JSON and opens no streams. A restart of the service therefore breaks no connected agent, and nothing goes on after a token is revoked.

Four points from the MCP SDK documentation are easy to miss:

- FastAPI dependencies do not run for a mounted application. Authentication declared for the REST API does not protect `/mcp`; the `TokenVerifier` has to be configured on the MCP server itself.
- The FastAPI application must run `mcp.session_manager.run()` in its own lifespan. Otherwise the first request fails.
- Mounted at `/`, the MCP application matches every path and answers everything that is not found elsewhere. It is therefore registered only for its two addresses, `/mcp` and the description of it.
- By default the SDK accepts only requests addressed to localhost and answers others with `421`. `transport_security` lists the public host name and `127.0.0.1`, which Tiro uses. A request with an `Origin` header gets `403`, because no web page may use this address.

## Other protection

- The service is reachable over HTTPS from devices in the owner's Tailscale network and, when the owner sets `CLIO_HOME_URL`, over HTTP from the home network ([Deployment](../ARCHITECTURE.md#deployment)). It is not reachable from the internet. HTTP is not encrypted: another device in the home network could read the password and the documents. The owner accepted this on 2026-12-25 (A15).
- A `Content-Security-Policy` header allows scripts and images only from the service itself. Without it, an image address in an agent's text could send data to another server when the document is displayed. Images from other sites are therefore not shown; the editor shows their address instead.
- Passwords, tokens and document text are not written to logs.

## Mapping to the roadmap

| Phase | What is built |
| --- | --- |
| [v0.1](../ROADMAP.md#v01--service) | User session, web pages, Session addresses, errors, other protection |
| [v0.2](../ROADMAP.md#v02--library-and-editor) | Library, Text and versions |
| [v0.3](../ROADMAP.md#v03--comments-and-proposals) | Agent tokens, Comments and proposals, Events, MCP with its errors and mounting |
| [v0.4](../ROADMAP.md#v04--tiro-answers-comments) | Tiro and the Claude subscription, `retry` and `redo`, `agent.status`, the state of the connection to Claude in `GET /api/session` |
| [v0.5](../ROADMAP.md#v05--chat) | Chat addresses, `chat.delta` and `chat.message` |
