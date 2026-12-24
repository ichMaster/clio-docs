---
name: review-and-fix-issues
description: Code-review a phase, a component or the current branch, write a criticality-ranked recommendations doc in specification/roadmap/implementation/, implement the fix-now items with regression tests, then record what was done in the SAME doc. Never releases.
---

# Skill: Review & Fix Issues

One loop over the codebase: **review → recommend → fix → record.**

1. Run a critical code review.
2. Write a single recommendations document that ranks findings by criticality and marks each **FIX NOW**
   or **DEFER →**.
3. Implement the fix-now items with regression tests.
4. **Update that same document in place**, marking what was fixed and adding a "Fixes applied" section.

The recommendations and the results live in **one document**.

This skill fixes only small, in-scope, high-value findings. It **never** bumps the version or cuts a
release (that stays with `/release-version`), and it never pulls deferred or larger work forward without
flagging it.

## Usage

```
/review-and-fix-issues [target]
```

- `/review-and-fix-issues v0.3`: review what the phase delivered (through its tag `v0.3.0` if released).
- `/review-and-fix-issues server`: scope the review to one area (`server` / `mcp` / `tiro` / `web` / `mac` / `tests`).
- `/review-and-fix-issues`: review the **current branch**, i.e. everything built so far.

## Instructions

### Step 0: Scope and a green baseline

1. **Resolve the target:**
   - a phase (`vA.B`) / a version (`vA`) or its tag: the commits whose subjects carry that phase's `CLIO-###` ids, plus
     the files they touched;
   - a component;
   - no argument: the whole working tree.
2. **Clean tree:** check `git status` is clean and note the branch.
3. **Green baseline:** run the gates of `CLAUDE.md` §Gates. If the suite is **red or flaky**, say so. Fix a clear flake first (small,
   its own commit) or raise it and ask. **Never review or fix on top of a red suite.**

### Step 1: Critical code review

Read the in-scope code and take the highest-risk areas first. Be **adversarial**: hunt for *real*
defects, not restatements of what works.

- **The author decides:**
  - Can any MCP tool, run of Tiro or REST address change a document's text without the owner's acceptance?
  - Does acceptance apply exactly the text the owner saw, and get `409` when the text changed?
- **No lost text:**
  - Can two windows, a retry or a late request overwrite newer text? Is `draft_revision` checked on every write path?
  - Are accept and restore one transaction, also when a step fails? Is a version ever updated or lost?
- **Unchanged Markdown:**
  - Does saving change a block the user did not edit: tables, `[[document]]` links, front matter, link definitions,
    HTML, line endings, the last newline?
  - Do the editor and the server number blocks the same way for every kind of block?
- **Anchors and the merge:**
  - Does a comment end up on another block after an edit, a split, a merge, a move, an acceptance or a restore?
  - Can the merge accept a proposal whose paragraph, list item or table row was changed on both sides?
- **Credentials:**
  - Does every `/api/*` address need a session and every `/mcp` request a valid token? Is a revoked token or an ended
    session refused on the next request? Is the token of a finished run refused?
  - Is `Origin` checked on every request that changes data? Can another address be locked out of sign-in?
- **Untrusted text:**
  - Can text from a document, a comment or an agent run a script, load an image from another site or add HTML to the
    page?
  - Does Tiro have any tool besides the Clio Docs ones?
- **The queue and runs:**
  - Does a restart lose a run or answer a comment twice? Can Tiro start itself? Are the time and turn limits applied?
  - Does a missing authorization or a reached limit give a readable status and leave everything else working?
- **Events:**
  - Does the interface show the current state after a lost connection? Do events carry document text?
- **Secrets and logging:**
  - Do passwords, tokens or document texts appear in logs, exceptions or `repr`? Is anything secret committed?
  - Do tests or gates call the real Claude or need a secret?
- **Tests:** does every ticked DoD item have a test that would really fail if the behavior broke, not only a matching
  name?
- **Spec drift:** does the code diverge from the ARCHITECTURE.md contracts, ACCESS.md, UX.md or the ROADMAP, or add what
  no phase asks for?

For each finding, capture:

- a **concrete failure scenario** (inputs → wrong result or crash);
- a `file:line` anchor;
- a **severity**: 🔴 HIGH / 🟠 MEDIUM / 🟡 LOW;
- a **proposed fix**.

Cross-check against ROADMAP.md and ARCHITECTURE.md. If a gap is already scheduled for a later phase, note that instead of
treating it as new.

### Step 2: Write the recommendations document (the plan)

Write **one** doc at `specification/roadmap/implementation/<scope>-code-review.md`, e.g. `v0.4-code-review.md`,
`server-code-review.md`, or `branch-code-review.md` for the whole tree. Include:

- a header: date, reviewer, **scope**, method;
- a **criticality-ranked summary table**: `# | Severity | Finding | Recommendation | Status`.
  Recommendation is `FIX NOW` or `DEFER → <home>`; Status starts as `⏳ pending`;
- for each finding, its failure scenario and proposed fix;
- a short **"What's solid"** section, to keep the review balanced;
- **suggested next actions**.

Decide **FIX NOW vs DEFER** honestly:

- **FIX NOW** means real, small, self-contained, high-value and in scope now: a missing session check, a
  lost edit, a run answered twice, a secret in a log.
- **DEFER →** means larger work, or work a later phase already owns. Give the home: a later phase (`v0.4`…`v0.7`),
  `backlog` (no phase owns it) or `cleanup (/simplify)`. Do **not** pull it forward.

Commit the doc as the plan (`docs: vA.B code review`) **and push it** if a remote exists. The review is worth
keeping even if the fix pass is interrupted.

### Step 3: Implement the FIX NOW items, with tests

For each **FIX NOW** finding, in criticality order:

1. Implement the fix following `CLAUDE.md` and ARCHITECTURE.md. Keep it minimal.
2. **Add a regression test that would have caught the bug**, with the test agent in the place of Claude. For a race,
   drive the interleaving explicitly.
3. **Validate:** the gates green. Commit only passing code.
4. **Commit** one focused change per finding: `fix(<area>): … (code review #N)`, with the running model's
   `Co-Authored-By` trailer. **Then push.** Never leave a landed fix unpushed.
5. **A contract change** updates ARCHITECTURE.md and the pinning test in the **same** commit.

If a fix turns out bigger than "fix now" (it touches a contract broadly or needs a design decision),
**stop and re-classify it as DEFER** in the doc, with the reason, and move on. Don't half-land it.

### Step 4: Update the SAME document (the result)

Edit the doc **in place**:

- **Status column:** flip it to `✅ FIXED — <commit>` for each applied fix; keep `⏳ deferred` for the rest.
- **"Fixes applied" section:** for each fix, give the change, the regression test and the verification
  (final gate status).
- **"Architecture impact" note:** add one for any fix that **changed a documented contract or
  design-relevant behavior**, and make sure ARCHITECTURE.md reflects it. The next
  `/generate-issues` or `/reconcile-issues` reads these notes.
- **"Suggested next actions":** update them. Fixes on an already-released phase suggest a patch release
  (`/release-version A.B.1`); deferred items are carried into their phase.

Commit the update (`docs: vA.B code review — fixes applied`) **and push**.

### Step 5: Report

Summarize:

- findings by severity;
- which were **fixed** (with commits) and which **deferred** (with homes);
- the final gate status.

If fixes landed on an already-released phase, suggest `/release-version A.B.<next>`, but do **not** run
it. Offer a deeper pass with `/code-review high` for confirmation.

## Important Rules

- **One document, updated in place.** Recommendations and results share a single doc.
- **Fix only the FIX NOW items.** Never pull deferred work forward without re-classifying it in the doc.
- **Every fix ships a regression test.** No test calls the network or the real Claude.
- **Green before, green after.** Commit only code that passes the gates.
- **Record architecture deltas.** A contract change updates ARCHITECTURE.md and its test in
  the same commit, and gets an "Architecture impact" note.
- **Never release.** No version bump, no tag.
- **Never leave work unpushed** (when a remote exists). This skill can stop mid-way, so "the next step will
  push it" is not a safe assumption.
- **Ask on genuine ambiguity**: an unclear scope, or a borderline fix-now-vs-defer call.
