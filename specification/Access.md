# Clio Docs: endpoints and access

This file lists every address the service answers on, who may call it and how the caller proves who they are. Marks such as (A7) refer to the [working assumptions](Roadmap.md#working-assumptions), which the concept does not specify.

## Who can do what

| Action | User | Tiro | External agent | Not signed in |
| --- | --- | --- | --- | --- |
| Read documents and comments | Yes | Yes | Yes | No |
| Leave comments and replies | Yes | Yes | Yes | No |
| Create proposals | No | Yes | Yes | No |
| Accept or reject proposals | Yes | No | No | No |
| Create, edit, move or delete documents and folders | Yes | No | No | No |
| See history and restore versions | Yes | No | No | No |
| Chat with Tiro | Yes | – | No | No |
| Manage agent tokens | Yes | No | No | No |

Tiro and external agents have the same rights. Every token gives access to the whole library; there are no per-token or per-document permissions in the prototype (A8).

## Authentication

| Caller | Proof | Accepted on |
| --- | --- | --- |
| User | Session cookie, issued after entering the password | `/api/*` |
| External agent | `Authorization: Bearer <token>` | `/mcp` |
| Tiro | The same header, with a token the server creates at each start and keeps only in memory | `/mcp` |

An agent token is not accepted on `/api/*`, and a session cookie is not accepted on `/mcp`. This is what prevents an agent from accepting its own proposal.

### User session

- There is one password (A7). Only its hash is stored, in `CLIO_PASSWORD_HASH`.
- The cookie is `HttpOnly`, `Secure` and `SameSite=Lax`, and expires after 30 days without use.
- After five wrong passwords, each further attempt has to wait, starting at one minute.
- Requests that change data must have an `Origin` header equal to `CLIO_PUBLIC_URL`. Other websites therefore cannot send them on the user's behalf.

### Agent tokens

- A token is 32 random bytes with the prefix `clio_`, so it can be recognized in logs and by secret scanners.
- The database stores only its SHA-256 hash. The token is shown once, when it is created.
- A revoked token stops working on the next request.
- The token's name is the author name on everything the agent creates. The name comes from the token, not from the request, so an agent cannot use another name.

The check uses the MCP SDK's `TokenVerifier`. The SDK is built for OAuth and requires an `issuer_url`; Clio Docs has no OAuth server, so clients that can connect only through an OAuth sign-in are not supported. Clients that let the user set a request header are.

### Tiro and the Claude subscription

Tiro uses the user's own Claude subscription. The user authorizes it by hand:

1. Run `claude setup-token` on a computer that has Claude Code and a browser, and approve the request.
2. Put the printed token into `CLAUDE_CODE_OAUTH_TOKEN` in the container's environment.
3. Restart the container.

Things to know:

- The token is valid for one year and needs a paid Claude plan (Pro, Max, Ultra, Team or Enterprise).
- `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` must not be set in the container. They take precedence over the subscription token.
- The web interface must not offer a Claude sign-in. Anthropic does not allow third-party developers to offer claude.ai login or its rate limits in their products without prior approval ([Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)). The prototype is for its author's own use. Before anyone else uses Clio Docs, switch to an API key or check the current terms.

## Web pages

| Address | Response | Access |
| --- | --- | --- |
| `GET /` | The web interface | Public; contains no data |
| `GET /d/{document_id}` | The web interface with a document open | Public; contains no data |
| `GET /proposals`, `/chat`, `/settings` | The web interface on that screen | Public; contains no data |
| `GET /assets/*` | Scripts and styles | Public |
| `GET /health` | `{"status": "ok"}` | Public |

FastAPI also publishes `/docs`, `/redoc` and `/openapi.json` by default, without authentication. Switch them off in production.

## REST API

All addresses need the user's session, except `POST /api/login`. Requests and responses are JSON.

### Session

| Method and address | Purpose |
| --- | --- |
| `POST /api/login` | Check the password and set the cookie |
| `POST /api/logout` | End the session |
| `GET /api/session` | Whether the session is valid, and whether Tiro is connected to Claude |

### Library

| Method and address | Purpose |
| --- | --- |
| `GET /api/tree` | All folders and documents, without text |
| `POST /api/folders` | Create a folder: `name`, `parent_id` |
| `PATCH /api/folders/{id}` | Rename or move |
| `DELETE /api/folders/{id}` | Delete with everything inside |
| `POST /api/documents` | Create a document: `name`, `folder_id` |
| `GET /api/documents/{id}` | Text, draft revision, current version |
| `PATCH /api/documents/{id}` | Rename or move |
| `DELETE /api/documents/{id}` | Delete with its versions, comments and proposals |

### Text and versions

| Method and address | Purpose |
| --- | --- |
| `PUT /api/documents/{id}/draft` | Autosave: `text`, `draft_revision`. `409` if the revision is out of date |
| `GET /api/documents/{id}/versions` | List of versions, without text |
| `POST /api/documents/{id}/versions` | Create a version from the draft |
| `GET /api/versions/{id}` | One version with its text |
| `POST /api/documents/{id}/restore` | Create a new version from an old one: `version_id` |

### Comments and proposals

| Method and address | Purpose |
| --- | --- |
| `GET /api/documents/{id}/comments` | Comments with replies and status; `?state=open` by default |
| `POST /api/documents/{id}/comments` | Create a comment: `block_index`, `block_text`, `text`. Queues Tiro |
| `POST /api/comments/{id}/replies` | Reply: `text`. Queues Tiro |
| `POST /api/comments/{id}/close` | Close; rejects its pending proposal |
| `POST /api/comments/{id}/retry` | Queue Tiro again: after a failure, or for a new proposal when there is a conflict |
| `GET /api/proposals` | Proposals across the library; `?state=pending` by default |
| `GET /api/proposals/{id}` | Current text, merged text, conflicts, `current_version_id`, `draft_revision` |
| `POST /api/proposals/{id}/accept` | Accept: `current_version_id`, `draft_revision` as the user saw them. `409` if the text has changed or there is a conflict |
| `POST /api/proposals/{id}/reject` | Reject |

### Chat, tokens and events

| Method and address | Purpose |
| --- | --- |
| `GET /api/chat/messages` | The conversation, newest page first |
| `POST /api/chat/messages` | Send a message: `text`, `document_ids`. Queues Tiro |
| `GET /api/agent-tokens` | Names, creation and last-use times; never the tokens |
| `POST /api/agent-tokens` | Create a token: `name`. The only response that contains the token |
| `DELETE /api/agent-tokens/{id}` | Revoke |
| `GET /api/events` | The SSE stream |

### Events

| Event | Sent when |
| --- | --- |
| `tree.changed` | A folder or document is created, renamed, moved or deleted |
| `document.changed` | A document gets a new version |
| `comment.changed` | A comment is created, answered or closed, or its status changes |
| `proposal.changed` | A proposal is created, accepted or rejected |
| `chat.delta` | Tiro writes the next part of a chat answer |
| `chat.message` | A chat message is complete |
| `agent.status` | Tiro loses or regains the connection to Claude |

### Errors

| Code | Meaning |
| --- | --- |
| `401` | No valid session |
| `403` | Wrong `Origin` header |
| `404` | The object does not exist |
| `409` | The object changed since the caller read it, or a proposal has a conflict. The body contains the current state |
| `422` | The request is malformed |
| `429` | Too many sign-in attempts |

## MCP

The address is `{CLIO_PUBLIC_URL}/mcp`, with the Streamable HTTP transport.

| Tool | Parameters | Result |
| --- | --- | --- |
| `list_documents` | – | Folders and documents with their IDs |
| `read_document` | `document_id` | `version_id` and the current text as numbered blocks |
| `list_comments` | `document_id`, `state` | Comments with block numbers and replies |
| `create_comment` | `document_id`, `version_id`, `block_index`, `text` | The new comment's ID |
| `reply_to_comment` | `comment_id`, `text` | The new reply's ID |
| `create_proposal` | `document_id`, `base_version_id`, `text`, `comment_id` (optional), `note` (optional) | The new proposal's ID |

- `create_proposal` takes the full new text of the document, not a fragment.
- A comment made by an external agent also starts Tiro (A6).
- There are no tools for accepting proposals, for creating or deleting documents, or for reading version history.

Example for Claude Code:

```bash
claude mcp add --transport http clio https://docs.example.com/mcp \
  --header "Authorization: Bearer clio_…"
```

### Mounting `/mcp` in FastAPI

Four points from the MCP SDK documentation are easy to miss:

- FastAPI dependencies do not run for a mounted application. Authentication declared for the REST API does not protect `/mcp`; the `TokenVerifier` has to be configured on the MCP server itself.
- The FastAPI application must run `mcp.session_manager.run()` in its own lifespan. Otherwise the first request fails.
- Mounted at `/`, the MCP application matches every path, so it must be added after all other routes, including the static files.
- By default the SDK accepts only requests addressed to localhost and answers others with `421`. `transport_security` must list both the public host name and `127.0.0.1`, which Tiro uses.

## Other protection

- The service is reachable only over HTTPS, through the reverse proxy. The container's port is not published to the internet.
- A `Content-Security-Policy` header allows scripts and images only from the service itself. Without it, an image address in an agent's text could send data to another server when the document is displayed.
- Passwords, tokens and document text are not written to logs.
