# Clio Docs: concept and prototype scope

Dec 23, 2026 · @Vitalii

## Concept

Clio Docs is a personal document library with a web interface where the main action is to leave a comment and get an edit back from an agent. The document tree, the versions and the links between documents all serve this loop.

The product is developed separately from Stoa and is meant for a single user who authors the documents. Agents act as editors: the default agent is built into the product, others connect from outside.

The core loop:

1. The user writes or opens a document and leaves a comment on a paragraph, phrased as a prompt for the agent.
2. The agent reads the document and the comment and returns a proposed edit.
3. The user sees the difference between the current text and the proposal and accepts or rejects it.
4. An accepted edit becomes a new version of the document, and the comment is closed.

## Decisions made

| Decision | What it means | Why |
| --- | --- | --- |
| Markdown as the single source of truth | A document is stored as Markdown text; the editor only renders it | Agents work best with Markdown, versions are easy to compare, and `[[document]]` links will later give the semantic tree |
| The agent proposes, the user accepts | The agent never changes a document directly; it creates a proposal shown as a diff | The user controls every change, and the history records who made it and which comment caused it |
| One MCP entry point for all agents | The default agent is the first client of the same interface that external agents use | New agents connect with a token, with no extra development |
| A separate product, not part of Stoa | Its own service and its own database | The prototype does not depend on the agent portal; the data model (page, comment, version) stays reusable |

## Scope of the first prototype

The prototype has to prove one thing: the loop of comment, proposal, acceptance and version is comfortable for everyday work with one’s own documents.

- **Library.** A tree of folders and documents with create, rename, move and delete; everything is stored on the server in a database.
- **Editor.** Markdown editing on a ready-made editor component, with autosave.
- **Comments.** A comment is placed on a paragraph and looks like a prompt for the agent; it is either open or closed and can hold replies. When the paragraph is deleted, the comment closes automatically; when the paragraph is split into several, the comment stays on the first part.
- **Default agent.** The built-in agent Tiro runs on the user’s Claude subscription, which the user authorizes manually; it reacts to every new comment on its own and returns a proposed edit. Tiro is also available as a general chat in a side panel, one for the whole library: a message can reference a document, discuss it and ask for an edit, which arrives as a proposal in the same way.
- **Proposals.** Every proposal is shown as a diff against the current text and can be accepted or rejected.
- **Versions.** Every user save and every accepted proposal creates a version with an author and a timestamp; versions can be compared and rolled back.
- **Agent access.** An MCP server lets an external agent with a token read documents, leave comments and create proposals.

The interface is available in three ways: in a desktop browser, as a Mac app built on pywebview, and as a page adapted for mobile phones. All three show the same web interface and work with the same server. On a phone the main uses are reading, chatting with Tiro, and accepting or rejecting proposals.

## Out of the prototype

These capabilities are deliberately postponed to keep the prototype small.

| Capability | When to return to it |
| --- | --- |
| Semantic tree and a graph of links between documents, as in Obsidian | The next stage after the prototype; `[[document]]` links can already be written in the text |
| Real-time simultaneous editing | When other human authors appear; a single user working with agents through proposals does not need it |
| Access rights and roles | Together with other users |
| Attachments, images, files | After the editor is stable |
| Full-text and semantic search | Together with the semantic tree |

Import and synchronization are also postponed to the stage after the prototype. Documents will come from several sources through a common connector interface: Notion, git repositories, files on disk and others. Each source will be synchronized periodically in one direction, from the source into Clio Docs, and changes will arrive as new document versions. When a document has changed both in Clio Docs and in the source, the sync overwrites neither side: it reports a merge conflict, shows exactly where the changes diverge, and the user merges them.

## Technical stack

The stack is sized for a single user and deployment on the user’s own server.

| Layer | Choice | Why |
| --- | --- | --- |
| Server | Python, FastAPI | A simple asynchronous API that hosts the agent and MCP in one process |
| Database | SQLite through SQLAlchemy | A single file with no separate server; versions are stored as full text snapshots |
| Built-in agent Tiro | [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview) for Python | The same engine as Claude Code |
| External agent access | The official MCP SDK for Python | Mounted in the same service, access by token |
| Reacting to comments | An in-service background queue and SSE | A new comment starts the agent, and the proposal appears in the browser without a reload |
| Editor | Milkdown | A ready-made editor whose native format is Markdown |
| Interface | TypeScript without a heavy framework, a text diff library to show differences, responsive layout for phones, a Mac app on pywebview as a shell around the same web interface | One web interface serves the browser, the phone and the Mac app, so custom frontend code stays minimal |
| Deployment | Docker | Like the other services on the server |

## Data model

The prototype rests on five entities.

| Entity | What it stores |
| --- | --- |
| Folder | Name and place in the tree |
| Document | Name, folder, current version |
| Version | Full Markdown text, author (user or agent), time, the proposal it came from |
| Comment | Document, paragraph, prompt text, author, state, replies |
| Proposal | The comment it answers, the agent, the proposed text, state (pending, accepted, rejected) |

## Open questions

There are no open questions about the prototype.
