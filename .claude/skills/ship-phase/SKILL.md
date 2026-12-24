---
name: ship-phase
description: Deliver one ROADMAP phase from plan to release - a short plan the owner approves, code with tests, a try in the browser, an independent review, the owner's checks, the release. Resumes a phase that was interrupted.
argument-hint: "[vA.B]"
---

# Ship a phase

`/ship-phase v0.2` delivers phase v0.2 of [ROADMAP.md](../../../specification/ROADMAP.md). Without an argument, take the
first phase that is not closed. One run delivers one phase, because every phase ends with checks that only the owner can
make. If an earlier phase is not released, say so and stop: each phase is built on the previous ones.

Starting this skill is the owner's consent to commits and pushes, and to the release once the owner has confirmed the
manual checks. `CLAUDE.md` holds the rules for code, tests, contracts and commits; they are not repeated here.

## The phase file

Everything written down about a phase, apart from the ROADMAP and the commits, is in one file,
`specification/roadmap/implementation/vA.B.md`:

```markdown
# v0.2 — Library and editor

## Plan
1. {what this step delivers} — D0.2.1, D0.2.4
2. …

## Decisions
- 2027-01-10: {the owner's answer to a question, and what it changes}

## Review
{written by /review-phase}
```

It exists so that a new session can continue the phase. The state of the work is in the ticked DoD items and in
`git log`, so the file does not repeat it. When the phase file already exists, continue from the first step that has no
commit.

## 1. Plan, and wait for the owner

Read the phase with its linked specification sections, the earlier phase files, and the code the phase builds on. Where
the code and the specification disagree, find out which one is wrong: correct an outdated specification in the step that
touches it, and treat a broken contract as a fault.

Write the plan: usually 3 to 6 steps. A step is one commit that leaves every gate green and names the DoD items it
completes; together the steps cover every DoD item of the phase. In v0.1 the first step is the test setup, GitHub Actions
and `tools/check_criteria.py`.

Show the plan with:

1. the questions whose answers change what is built, each with your recommendation;
2. what the phase needs from the owner and when ("Needed from the owner" in the ROADMAP);
3. the **Live** checks, which use the owner's Claude subscription.

Wait for the owner's approval. Then set the phase to 🟡 In progress in the ROADMAP, with the time this skill was started,
and commit the phase file with it (`vA.B: plan`).

## 2. Build

Do the steps in order, one commit each: `vA.B: <what changed>`, with the DoD items in the body. Tick a DoD item in the
same commit as the code and the test that satisfy it. Push after every commit.

Work in this session. Start other agents only when two steps are large, independent and touch different files; then run
the gates on the merged result before the push.

If a step shows that the plan is wrong, change the plan in the phase file and tell the owner. Ask first only when the
change affects the phase's scope, a contract or a decision in the ROADMAP.

## 3. Try it in the browser

Automated tests miss what only shows in real use. Start the application with documents from `samples/`, open it in a
browser and go through the phase's use cases from [UX.md](../../../specification/features/UX.md), at computer and at phone
width. Look at the screens, not only at the result of each action. A fault found here gets a test that fails because of
it, then the correction.

If the phase has **Live** checks, run their command now and write the date and the result next to the DoD item.

## 4. Review

Run `/review-phase vA.B`. It corrects the HIGH and MEDIUM findings and records the LOW ones.

## 5. The owner's checks

List the phase's **Manual (owner)** items as numbered steps the owner can follow, with the address to open and what
should happen. Check yourself first what can be checked by reading, such as `/health` of the deployed service. Wait for
the answer. Tick an item only after the owner confirms it. Do nothing on the owner's server unless the owner asks.

v0.7 is the owner's trial and lasts at least two weeks. Prepare it, stop, and continue when the owner says it has ended.

## 6. Release

Run `/release-version A.B.0`, then tell the owner what the phase delivers, which LOW findings are recorded, how long
Claude worked on it, and what the next phase needs from them.
