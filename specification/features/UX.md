# UX — screens and use cases

**Status:** planned; built in v0.1–v0.6, see [Mapping to the roadmap](#mapping-to-the-roadmap).

This file describes what the user sees and does in the prototype. Marks such as (A1) refer to the [decisions](../ROADMAP.md#decisions-the-owner-2026-12-24) on points the [concept](clio-docs-concept-en.md) does not specify, confirmed by the owner.

## Actors

| Actor | What they do |
| --- | --- |
| User | Writes documents, leaves comments, chats with Tiro, accepts or rejects proposals. There is exactly one user. |
| Tiro | The built-in agent. Answers every new comment and every chat message. |
| External agent | Any agent connected over MCP with a token. Reads documents, leaves comments, creates proposals. |

## Screens

| Screen | Contents |
| --- | --- |
| Sign-in | One password field (A7). |
| Library | The folder tree and the trash. On a computer it is the left panel; on a phone it is a separate page. |
| Document | The editor in the middle with a number beside every block; comments beside the blocks they belong to, or under them on a narrow screen; history and download buttons. |
| Proposal review | The diff between the current text and the proposal, with Accept and Reject. On a computer it is part of the Document screen: the changes are marked in the text, and the buttons are in the comment beside it. On a phone it is a separate page. Shown in formatted text, with a switch to Markdown (A14). |
| Pending proposals | All proposals waiting for a decision, across the library. |
| History | The list of versions with author and time, comparison of two versions, rollback. |
| Chat | One conversation with Tiro for the whole library. A side panel on a computer, a full page on a phone. |
| Settings | Tokens for external agents, the state of the connection to Claude, signed-in devices, export of the library. |

## Language

The interface is in English only (A11). Documents and comments can be in any language, and Tiro replies in the language of the comment (A12).

## Use cases

### UC-1. Sign in

1. The user opens the address of the service and enters the password.
2. The library opens. The browser stays signed in until the session expires or the user signs out.

If the password is wrong, the page says so and keeps the field in focus. After repeated failures the page says when the next attempt is possible.

If a device is lost, the user opens Settings on another one and signs out that device or all devices.

### UC-2. Organize the library

1. The user creates a folder or a document in the selected folder and types its name.
2. The user renames an item in place, or moves it by dragging it or by choosing "Move to…".
3. The user deletes an item, and it moves to the trash. For a folder, a confirmation first states how many documents it contains.
4. The user can return an item from the trash for 30 days. After that it is removed permanently (A9). Removing an item earlier or emptying the trash needs a confirmation.

"Move to…" must exist beside dragging, because dragging in a tree is unreliable on a phone.

### UC-3. Write and edit a document

1. The user opens a document and types. Formatting appears directly in the text.
2. The text is saved automatically. The header shows "Saving…", then "Saved".
3. A version is added to the history when the user presses Cmd+S or Ctrl+S, leaves the document, or stops typing for five minutes (A1).

- **No connection:** the header shows "Not saved: no connection". The text stays in the editor, and saving is retried until it succeeds.
- **The document was changed on another device:** the editor does not overwrite the newer text. It shows both texts as a diff and asks which one to keep.
- **Links:** the user can type `[[document]]`. The text is kept exactly as typed; it does not work as a link in the prototype.
- **Images:** an image from another site is not loaded; its address is shown instead.

### UC-4. Ask for an edit with a comment

This is the main use case.

1. The user selects a paragraph, or any other block such as a heading, list or table (A2), by pressing the number beside it.
2. The user writes an instruction, for example "Make this shorter and drop the second example", and sends it.
3. The comment appears beside the paragraph with the status "Waiting for Tiro", then "Tiro is working".
4. The status changes to "Proposal ready" without a page reload. The user continues with UC-5.

- **The user keeps writing meanwhile:** the editor is never locked while Tiro works.
- **Tiro needs clarification or the comment is a question:** Tiro answers with a reply instead of a proposal (A5). The user continues with UC-6.
- **Tiro fails:** the comment shows "Tiro could not answer", the reason and a "Try again" button. The comment stays open.
- **The paragraph is deleted:** the comment closes automatically.
- **The paragraph is split:** the comment stays on the first part.

### UC-5. Review a proposal

1. The user opens the proposal with "Review" in the comment, the chat or the list of pending proposals. On a computer the document opens at the changed text; on a phone the review page opens (A14).
2. The user sees the instruction, the agent's name and the diff against the current text. On a computer the diff is in the document itself, in place of the changed blocks, and the rest of the document stays visible. On a phone the page shows only the changed blocks and a link to the whole document.
3. The user accepts. The document shows the new text, the history gets a version with the agent as author, and the comment closes.

- **The user rejects:** the document does not change. The comment stays open, so the user can reply with a more precise instruction (A5).
- **The document changed after the proposal was made, in other paragraphs:** the diff is shown against the current text and the proposal can be accepted as usual (A3).
- **The changes became different after the user opened them:** nothing is accepted. The new changes are shown, and the user can accept them.
- **The same paragraph, list item or table row was changed:** the proposal is marked "Out of date" and Accept is disabled. The user sees where the two texts disagree and can choose "Ask for a new proposal" (A3). Tiro then answers in the same comment or in the chat. For a proposal that an external agent made without a comment, only Reject is available.
- **Several agents answered the comment:** the comment lists their proposals with the agents' names, and the text shows the changes of the selected one. Accepting one rejects the others (A5).
- **The proposal has no comment:** the instruction, if there is one, and the buttons are in a card beside the first changed block.
- **The user accepted by mistake:** the user returns to the previous version through UC-8 and can reopen the comment (UC-6).

### UC-6. Continue a comment thread

1. The user writes a reply under an open comment, for example after rejecting a proposal.
2. Tiro reads the whole thread and returns a new proposal or a reply (A5).
3. A new proposal replaces the pending one from the same agent, so an agent never has two proposals waiting in one comment (A5).

The user can close a comment at any time without accepting anything (A5). Closed comments are hidden by default and can be shown from the document's menu, with the reason they were closed. A comment that closes while its document is open stays there with "Reopen" until the user leaves the document.

The user can reopen a closed comment. If its paragraph no longer exists, the user first chooses another one. Reopening does not start Tiro; a reply does.

### UC-7. Chat with Tiro

1. The user opens the chat and writes a message. Typing `[[` opens a list of documents to reference.
2. Tiro reads the latest saved text, including changes that are not in the history yet. The answer appears as it is being written.
3. If the user asks for an edit, Tiro creates a proposal. The chat shows it as a card with the document name and a "Review" button that opens UC-5.

There is one conversation for the whole library. Tiro cannot create, move or delete documents; if asked, it says so.

### UC-8. Compare and roll back versions

1. The user opens the history. Each entry shows the time and the author; an agent's entry also links to its proposal and comment.
2. The user selects a version to see how it differs from the current text, or selects two versions to compare them.
3. The user chooses "Restore this version". The old text becomes a new version, so nothing is removed from the history.

### UC-9. Connect an external agent

1. In Settings, the user creates a token and gives it a name, for example "Claude Code on my laptop".
2. The token and the MCP address are shown with a copy button. The page states that the token will not be shown again.
3. The user adds them to the agent's configuration. Settings shows when the token was last used.
4. Comments and proposals from this agent appear under the token's name.
5. The user revokes the token at any time. The agent loses access immediately; its earlier comments and proposals remain.

### UC-10. Work from the phone

1. The user opens the same address on the phone. A counter shows how many proposals are waiting.
2. The user opens a proposal, reads the diff in one column and accepts or rejects it with buttons at the bottom of the screen.
3. The user can also read documents, leave comments and chat with Tiro.

Reading, chat and decisions on proposals are the priority on a phone. Editing text works, but the layout is not optimized for long writing.

### UC-11. Restore Tiro's access to Claude

1. The authorization expires, is revoked or was never set up. New comments show "Tiro is not connected to Claude" with a link to Settings.
2. Settings shows the same state with the steps to authorize again. The user performs them on the server, as described in [ACCESS.md](ACCESS.md#tiro-and-the-claude-subscription).
3. The user presses "Try again" on the affected comments.

If the subscription's usage limit is reached, the message says so instead of asking for a new authorization. Writing, versions and external agents work normally in both cases.

### UC-12. Bring documents in and take them out

1. In the library, the user chooses "Import Markdown" and selects one or more `.md` files, or pastes Markdown text. Each file becomes a document in the selected folder, named after the file (A13).
2. The user downloads a document as an `.md` file, or the whole library from Settings as a ZIP archive with the same folders.

The text of an imported document is stored exactly as it was in the file. A file that is not valid UTF-8 text is refused, and the message names it. This is a one-time copy: later changes in the file do not reach Clio Docs.

## States

A comment has two stored states, open and closed. The status shown to the user is more detailed:

| Status | Meaning | What the user can do |
| --- | --- | --- |
| Open | No agent has answered, or the last entry is the user's | Reply, close |
| Waiting for Tiro | In the queue | Reply, close |
| Tiro is working | A run is in progress | Reply, which makes Tiro begin again with the whole thread; close |
| Proposal ready | A proposal is pending | Review, reply, close |
| Proposal out of date | The same part of the text changed after the proposal was made | Ask for a new proposal, reply, close |
| Tiro replied | The last entry is the reply of an agent, here Tiro | Reply, close |
| Tiro could not answer | The run failed; the card says why | Try again, reply, close |
| Tiro is not connected to Claude | The run failed because the authorization is missing or has ended (UC-11) | Open Settings, try again, reply, close |
| Proposal rejected | The user rejected the last proposal | Reply, close |
| Closed | A proposal was accepted, the paragraph was deleted, or the user closed the comment | Read, reopen |

While Tiro has not answered yet, the comment says so even if the user rejects an older proposal or an external agent replies in the meantime. Only a pending proposal that is newer than the request comes before it, because it waits for the user.

A proposal is pending, accepted or rejected. Closing a comment rejects its pending proposal (A5).

## Rules for the interface

- The user can always tell who wrote a text: the user, Tiro or a named external agent.
- Additions and deletions in a diff differ by more than colour: deleted text is struck through and added text is underlined.
- Every error message says what happened, whether text was lost, and what to do next.
- Actions on a phone need no hover, and buttons are at least 44 × 44 points.
- The Mac app shows the same interface as the browser and adds no features of its own.

## Mapping to the roadmap

| Phase | Use cases |
| --- | --- |
| [v0.1](../ROADMAP.md#v01--service) | UC-1 |
| [v0.2](../ROADMAP.md#v02--library-and-editor) | UC-2, UC-3, UC-8, UC-12 |
| [v0.3](../ROADMAP.md#v03--comments-and-proposals) | UC-4 to UC-6 with an external agent, UC-9 |
| [v0.4](../ROADMAP.md#v04--tiro-answers-comments) | UC-4 to UC-6 with Tiro, UC-11 |
| [v0.5](../ROADMAP.md#v05--chat) | UC-7 |
| [v0.6](../ROADMAP.md#v06--phone-and-mac-app) | UC-10 |
