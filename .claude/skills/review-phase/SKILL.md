---
name: review-phase
description: Independent code review of a phase, an area or everything since the last release. Agents that did not write the code look for faults; HIGH and MEDIUM findings are corrected with regression tests, LOW ones are only recorded in the phase file. Never releases.
argument-hint: "[vA.B | server | mcp | tiro | web | mac | tests | open]"
---

# Review a phase

- `/review-phase v0.3` reviews the commits of phase v0.3. `/ship-phase` runs it before the owner's checks.
- `/review-phase mcp` reviews one area as it is now.
- `/review-phase` reviews everything since the last release tag.
- `/review-phase open` corrects the HIGH and MEDIUM findings that the phase files still list as held.

Start with a clean tree and green gates.

## 1. Find

The reviewer must not be the one who wrote the code. Start a new agent for it, not a fork, because a fork knows the
reasons behind the code and repeats its assumptions. One reviewer is enough for most phases; use two when the phase has
two large halves, such as the server and the interface. For `open` there is nothing to find; go to step 2.

Give the reviewer the commit range or the files, the specification sections the phase links to, the ARCHITECTURE.md
contracts and the risks below. Leave out your own opinion of the code. The reviewer reads and runs tests but changes
nothing. Ask for every fault it finds, each with a place (`file:line`), the inputs or the order of events that cause it,
the wrong result, and a severity. Do not ask only for serious faults: the choice is made in step 2.

| Severity | Meaning |
| --- | --- |
| HIGH | Text is lost or changed without the owner's action, access without the right credential, a secret exposed, or the service does not start or stops answering |
| MEDIUM | A feature gives a wrong result in a case that will really occur, or a ticked DoD item is not true |
| LOW | Everything else |

### Risks of Clio Docs

- **The author decides.** An MCP tool, a run of Tiro or a REST address that changes a document's text without the owner's
  acceptance. An acceptance that applies a text other than the one the owner saw, or misses the `409` when it changed.
- **Lost text.** Two windows, a retry or a late request that overwrite newer text; a write path that does not check
  `draft_revision`; acceptance or restoring that stops halfway; a version that is changed or lost.
- **Unchanged Markdown.** Saving that changes a block the owner did not edit: tables, `[[document]]` links, front matter,
  link definitions, HTML, line endings, the last newline. The editor and the server numbering blocks differently.
- **Anchors and the merge.** A comment that ends up on another block after an edit, a split, a merge, a move, an
  acceptance or a restore. A proposal accepted although its paragraph, list item or table row changed on both sides.
- **Credentials.** An `/api/*` address without the session check, an `/mcp` request without a valid token; a revoked
  token, an ended session or the token of a finished run that still works; a request that changes data without the
  `Origin` check; one address that can lock another out of sign-in.
- **Untrusted text.** Text from a document, a comment or an agent that runs a script, loads an image from another site or
  adds HTML to the page. A tool available to Tiro besides the Clio Docs ones.
- **The queue.** A restart that loses a run or answers a comment twice; Tiro starting itself; time and turn limits that are
  not applied; a missing authorization that stops more than Tiro.
- **Events.** An interface that shows old state after a lost connection; document text in an event that should not carry it.
- **Secrets and logs.** Passwords, tokens or document texts in logs, exceptions or the repository; a test or gate that
  calls the real Claude.
- **Tests that prove nothing.** A test that has the DoD id in its name but would pass if the behaviour broke.
- **Specification.** Code that differs from the contracts, ACCESS.md, UX.md or the ROADMAP, or adds what no phase asks for.

## 2. Correct HIGH and MEDIUM

Confirm each finding before acting on it, best with a test that fails because of it. Drop a finding that cannot be
confirmed.

Correct every HIGH and MEDIUM finding now: one commit each, `fix(<area>): <what was wrong>`, with the test that failed.
Do not correct LOW findings, even easy ones; they are recorded so that the owner can choose.

If a correction needs a decision, ask the owner. If the owner postpones it, the finding is held, with the reason. A phase
with a held HIGH or MEDIUM finding is released only when the owner has agreed to exactly that.

## 3. Record

Write the result under `## Review` in `specification/roadmap/implementation/vA.B.md`; for an area or the whole branch, use
the file of the latest phase. Commit and push it.

```markdown
## Review

2027-01-20, commits a1b2c3d..e4f5a6b, one reviewer.

| # | Severity | Finding | Result |
| --- | --- | --- | --- |
| 1 | HIGH | {what goes wrong and when} | corrected in 1a2b3c4 |
| 2 | MEDIUM | {…} | held: {the owner's reason, date} |
| 3 | LOW | {…} | recorded |
```

Tell the owner what was corrected, what is held and which LOW findings are recorded. For a phase that is already
released, suggest `/release-version` with the next `C`; do not run it.
