# Clio Docs: vision

Clio Docs is a personal document library where the author improves a text by leaving a comment on a paragraph and getting an edit back from an AI agent. The author sees every edit as a diff and decides whether it goes into the document.

This file says why the product exists and what it must achieve.

Other specifications: [Concept](concept/Clio%20Docs%20Concept.md) (the decisions), [UX](UX.md) (screens and use cases), [Architecture](Architecture.md) (processes, data and mechanisms), [Access](Access.md) (endpoints and permissions), [Roadmap](Roadmap.md) (phases and assumptions).

## Problem

A person who edits their own documents with an AI agent today has three practical difficulties:

- **The request and the text are in different places.** The author writes in an editor and asks for changes in a chat window, then copies text between them and explains each time which paragraph is meant.
- **Changes are hard to check.** An agent that returns a whole rewritten document does not show what it changed, and an agent that writes directly to a file changes the text before the author has agreed.
- **The reason for a change is lost.** After a few rounds there is no record of which request led to which edit, or whether the author or an agent wrote a given version.

## Who it is for

One user, who writes the documents and runs the service on their own server. Agents are editors, not authors: Tiro, the built-in agent, answers every new comment, and other agents can connect with a token.

## What the product does

1. The author leaves a comment on a paragraph, written as an instruction to the agent.
2. The agent reads the document and the comment and returns a proposed edit.
3. The author sees the difference from the current text and accepts or rejects it.
4. An accepted edit becomes a new version of the document, and the comment closes.

The folder tree, version history and chat exist to support these four steps. A feature that does not make them faster, clearer or safer does not belong in the prototype.

## Principles

| Principle | Consequence |
| --- | --- |
| The author decides | No agent, including Tiro, can change a document. Agents create proposals; only the author accepts them. |
| Markdown is the document | The stored text is plain Markdown. The author can bring Markdown files in and download any document or the whole library. |
| Every change can be explained | Each version records its author, its time and, for an agent's edit, the proposal and the comment or chat message it came from. |
| All agents use the same interface | Tiro connects through the same MCP interface as an external agent and gets no extra abilities. |
| Small enough for one person to run | One service, one database file, one web interface, in Ukrainian and English, for the computer, the phone and the Mac app. |

## What the prototype has to prove

The prototype answers one question: is the cycle of comment, proposal, acceptance and version comfortable for everyday work with one's own documents?

The answer comes from the author using it for real documents, not from a feature list. The prototype succeeds if the author can say yes to all of these after the trial period described in the [Roadmap](Roadmap.md):

- I write and edit my documents in Clio Docs without going back to my previous editor.
- I ask for edits through comments, without copying text into a separate chat.
- I can tell what a proposal changes from the diff alone.
- I accept proposals from my phone when I am away from the computer.
- I have never lost text, and I could always get an earlier version back.

## What it is not

- **Not a part of Stoa.** It has its own service and its own database.
- **Not a team tool.** There is one user; roles, permissions and simultaneous editing are outside the prototype.
- **Not an autonomous writer.** Agents do not create, delete or rewrite documents on their own.
- **Not a file store.** Attachments and images are outside the prototype.

## After the prototype

If the prototype proves the cycle, the product grows in two directions. Documents will be connected through `[[document]]` links, a semantic tree and search. They will also arrive from other sources, such as Notion, git repositories and local files, through one-way synchronization that never overwrites the author's changes. The order is in the [Roadmap](Roadmap.md).
