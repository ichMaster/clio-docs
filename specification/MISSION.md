# Mission — Clio Docs

## In one sentence

Clio Docs is a personal document library where the author improves a text by leaving a comment on a paragraph, gets an edit back from an AI agent, and decides whether it goes into the document.

## The problem

A person who edits their own documents with an AI agent today has three practical difficulties:

- **The request and the text are in different places.** The author writes in an editor and asks for changes in a chat window, then copies text between them and explains each time which paragraph is meant.
- **Changes are hard to check.** An agent that returns a whole rewritten document does not show what it changed, and an agent that writes directly to a file changes the text before the author has agreed.
- **The reason for a change is lost.** After a few rounds there is no record of which request led to which edit, or whether the author or an agent wrote a given version.

## What we are building

A self-hosted service with a web interface for the browser, the phone and a Mac app. Everything in it serves one cycle:

1. The author leaves a comment on a paragraph, written as an instruction to the agent.
2. The agent reads the document and the comment and returns a proposed edit.
3. The author sees the difference from the current text and accepts or rejects it.
4. An accepted edit becomes a new version of the document, and the comment closes.

The folder tree, version history and chat exist to support these four steps. A feature that does not make them faster, clearer or safer does not belong in the prototype.

## For whom

One user, the **owner**, who writes the documents and runs the service on their own server. Agents are editors, not authors: Tiro, the built-in agent, answers every new comment, and other agents can connect with a token.

## Principles

- **The author decides.** No agent, including Tiro, can change a document. Agents create proposals; only the author accepts them.
- **Markdown is the document.** The stored text is plain Markdown. The author can bring Markdown files in and download any document or the whole library.
- **Every change can be explained.** Each version records its author, its time and, for an agent's edit, the proposal and the comment or chat message it came from.
- **All agents use the same interface.** Tiro connects through the same MCP interface as an external agent and gets no extra abilities.
- **Small enough for one person to run.** One service, one database file, one web interface for the computer, the phone and the Mac app.
- **Simplicity first.** Complexity is added only by phases, not all at once.

## What the prototype has to prove

The prototype (v0) answers one question: is the cycle of comment, proposal, acceptance and version comfortable for everyday work with one's own documents?

The answer comes from the author using it for real documents, not from a feature list. The prototype succeeds if the author can say yes to all of these after the trial in [v0.7](ROADMAP.md#v07--trial):

- I write and edit my documents in Clio Docs without going back to my previous editor.
- I ask for edits through comments, without copying text into a separate chat.
- I can tell what a proposal changes from the diff alone.
- I accept proposals from my phone when I am away from the computer.
- I have never lost text, and I could always get an earlier version back.

If the prototype proves the cycle, the product grows in two directions. Documents will be connected through `[[document]]` links, a semantic tree and search. They will also arrive from other sources, such as Notion, git repositories and local files, through one-way synchronization that never overwrites the author's changes. See [Deferred](ROADMAP.md#deferred).

## Non-goals

- **Not a part of Stoa.** It has its own service and its own database.
- **Not a team tool.** There is one user; roles, permissions and simultaneous editing are outside the prototype.
- **Not an autonomous writer.** Agents do not create, delete or rewrite documents on their own.
- **Not a file store.** Attachments and images are outside the prototype.
- **Not a search or sync tool yet.** Full-text and semantic search, the link graph and import connectors come after the prototype.

## Glossary

- **Owner** — the single user: writes the documents, runs the service, accepts or rejects proposals. In the interface and the use cases: the user.
- **Agent** — a program that reads documents and proposes edits over MCP with a token.
- **Tiro** — the built-in agent. Runs on the owner's Claude subscription and answers every new comment and chat message.
- **External agent** — any other agent the owner connects with a token, for example Claude Code.
- **Block** — a top-level Markdown element: paragraph, heading, list, table or code block. Blocks are numbered from 1.
- **Comment** — an instruction or question attached to a block, open or closed, with replies.
- **Anchor** — the block number, block text and version that say where a comment belongs.
- **Proposal** — an agent's edit waiting for the owner: pending, accepted or rejected.
- **Out of date** — a pending proposal whose block was changed after it was made; it cannot be accepted.
- **Draft** — the autosaved text of a document that is not yet a version.
- **Version** — a full Markdown snapshot with its author, time and originating proposal.
- **Run** — one execution of Tiro for a comment or a chat message.
