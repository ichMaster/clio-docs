# Development pipeline

How a phase of the [ROADMAP](../specification/ROADMAP.md) is built, and why the pipeline has this shape. It replaced a
pipeline of ten skills on 2026-12-25, after a review of what those skills had produced in the Lumi project.

## How a phase is delivered

The owner types `/ship-phase v0.2`. Claude then goes through six steps and stops for the owner at 1 and at 5, and
in between only if a decision is needed.

1. **Plan.** Claude reads the phase, the specification and the code, and writes 3 to 6 steps. Each step is one commit and
   names the DoD items it completes. **The owner answers the questions and approves the plan.**
2. **Build.** One commit per step, with its tests. Every gate is green before each commit, and DoD items are ticked in the
   same commit.
3. **Try.** Claude opens the application in a browser and goes through the phase's use cases. **Live** checks run here.
4. **Review.** An agent that did not write the code looks for faults. HIGH and MEDIUM findings are corrected with tests;
   LOW findings are only recorded.
5. **The owner's checks.** **The owner goes through the Manual items and confirms them.**
6. **Release.** Version, release notes, tag, push.

If the work is interrupted, the same command continues it.

| Skill | Use |
| --- | --- |
| [`/ship-phase [vA.B]`](../.claude/skills/ship-phase/SKILL.md) | Delivers one phase, or continues it |
| [`/review-phase [target]`](../.claude/skills/review-phase/SKILL.md) | Part of `/ship-phase`; also by itself for an area, for everything since the last release, or for held findings (`open`) |
| [`/release-version <A.B.C>`](../.claude/skills/release-version/SKILL.md) | Part of `/ship-phase`; by itself for corrections after a release |

## Where things are recorded

| What | Where |
| --- | --- |
| What a phase must do, and what is done | DoD items in the ROADMAP, ticked or not |
| Plan, the owner's answers, review findings | One file per phase, `specification/roadmap/implementation/vA.B.md` |
| What was changed and why | Commits: `v0.2: …` for steps, `fix(<area>): …` for corrections |
| What a release brings | `RELEASE.txt` |
| Time | "Progress by phase" in the ROADMAP |

## Why not issues

The old pipeline turned a phase into an issues file, copied each issue to GitHub, implemented it, closed it with a summary
and wrote an execution report. Lumi has 83 issues files from that pipeline. Its repository shows:

1. **A phase is small enough to be done whole.** In the later phases, all code of a phase took about 35 minutes from the
   first commit to the last (median). None of the 357 issues in the files is recorded as failed, so splitting the work
   smaller had nothing left to improve.
2. **Nobody worked from the GitHub issues.** Half of the 370 issues were closed within about 20 minutes of being created,
   and almost all comments were written by the pipeline. Thirteen stayed open for more than a day: four waited for the
   owner, four took two days, and five belonged to a cancelled phase and were forgotten for 127 days.
3. **The same content was written many times:** in the ROADMAP, the issues file, the GitHub issue, its closing comment, the
   execution report and the release notes. The folder has 277 files with 331,000 words.

The phases in this ROADMAP already list their tasks and numbered DoD items. A short plan adds the only thing missing: the
order of work.

**When to use GitHub issues.** For faults and wishes that come up while using Clio Docs, written by hand. The plan of a phase
does not go there.

## What was removed

| Old skill or rule | What happened to it | Reason |
| --- | --- | --- |
| `generate-issues` | A short plan inside `/ship-phase` | See above |
| `upload-issues` | Removed | See above |
| `reconcile-issues` | Removed | It left one correction in 83 issues files. Claude reads the code when it plans, right before the work |
| `execute-issues`, `execute-issues-file` | Step 2 of `/ship-phase` | Most of their text described how to work step by step. Current models plan their own work, and detailed scripts written for earlier models can make the result worse |
| Waves of parallel agents in separate worktrees | Removed; allowed when two steps are large and independent | Lumi's three phases with parallel agents were not visibly faster than the two similar ones without, and in one of them merging the work caused conflicts |
| Execution and GitHub reports | Removed | Commits, tests and ticked DoD items hold the same facts |
| `review-and-fix-issues` | `/review-phase`, with an independent reviewer | See below |
| `harden-findings` | Part of `/review-phase` | Only 10 of 62 MEDIUM findings had been left for later. Now HIGH and MEDIUM are corrected at once, and `/review-phase open` handles the held ones |
| `ship-solution`, lists and ranges of phases | Removed | `ship-solution` does not appear in the available session logs. Every phase ends with the owner's checks, so several phases cannot run without a stop |
| "Important Rules" at the end of nine skills | Removed | They repeated the skill's own text and `CLAUDE.md` |

The ten skills had 1,750 lines; the three have about 220.

## What stays, and why

These do not depend on how capable the model is.

1. **Deterministic checks:** gates, CI, DoD ids in test names, `tools/check_criteria.py`. They show that something works
   without relying on anyone's statement.
2. **An independent review.** In Lumi, the 4 phases reviewed by separate agents had 11 of the 12 HIGH findings; the 28
   phases reviewed by the session that wrote the code had 1. Those 4 phases may also have been harder, so the numbers do
   not prove the whole difference, but it is too large to ignore.
3. **A regression test for every corrected fault.**
4. **The list of risks** in `/review-phase`. It describes what can go wrong in this product, which a model cannot know.
5. **The owner's decisions:** the plan, the manual checks, the release, everything on the owner's server.

One step is new: trying the application in a browser. In Lumi, 70 of 180 corrections did not come from a review, and their
descriptions show many faults that appear only in real use, such as page layout, audio devices and unexpected model
answers.

## When to change this

- **Several people work on the code:** move the plan's steps to GitHub issues, so that work can be divided.
- **Phases no longer fit in one session:** make the phases in the ROADMAP smaller before adding more process.
- **Reviews find little in two or three phases in a row:** review only phases that change a contract.
- **A new model:** read the three skills again and remove instructions that are no longer needed.

## Sources

- The history of the public Lumi repository up to 2026-12-24: commits, GitHub issues, the files in
  `specification/roadmap/implementation/`, and the Claude Code session logs kept since 2026-11-25. Times are measured
  between commits, not as working time. Lumi is one project with one owner, so the numbers are observations, not an
  experiment.
- Anthropic's guides for moving prompts to newer models, in the `claude-api` skill of Claude Code (`prompt-audit`,
  `harness-audit`, `model-migration`), read on 2026-12-25.
