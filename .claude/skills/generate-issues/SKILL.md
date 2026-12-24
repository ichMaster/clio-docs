---
name: generate-issues
description: Decompose one ROADMAP phase (vA.B) into a dependency-ordered issues file at specification/roadmap/implementation/vA.B-issues.md, grounded in the real current code. The output feeds /upload-issues (GitHub flow) or /execute-issues-file (offline flow).
---

# Skill: Generate Phase Issues

Decompose one ROADMAP **phase** (`vA.B`) into a small, dependency-ordered **issues file** at
`specification/roadmap/implementation/vA.B-issues.md`. The file is the input to `/upload-issues` → `/execute-issues`
(GitHub flow), or straight to `/execute-issues-file` (offline flow).

## Usage

```
/generate-issues <phase>
```

- `/generate-issues v0.2` or `/generate-issues 0.2`: ROADMAP phase **v0.2** (library and editor) → `specification/roadmap/implementation/v0.2-issues.md`

One file per phase. Issue ids (`CLIO-###`) are **globally sequential** across phase files **and across
regeneration runs**. Never reset them.

## Instructions

### Step 0: Read inputs

1. Normalize the argument to `vA.B` and check it exists as a `### vA.B` heading in
   [specification/ROADMAP.md](../../../specification/ROADMAP.md). For anything else, name it and ask.
2. Read ROADMAP.md §`vA.B`: the phase's **Goal**, description, **Specification** links, **Tasks**, **DoD** (every
   item has an id `DA.B.n`; note which are **Live** and which **Manual (owner)**) and **Tests**, plus the version
   heading (`## vA`) with its invariants, and ROADMAP.md §Rules for the DoD and tests and §Decisions.
3. Read [specification/ARCHITECTURE.md](../../../specification/ARCHITECTURE.md) for the mechanisms and
   **Contracts** the phase touches, the sections of [UX.md](../../../specification/features/UX.md) and
   [ACCESS.md](../../../specification/features/ACCESS.md) that the phase links to, and [specification/MISSION.md](../../../specification/MISSION.md) for the
   principles and **non-goals**. The scope fence is the phase itself plus the non-goals: never pull a later
   phase's work in early, and never add what no phase asks for.
4. Read `CLAUDE.md` for the gates (§Gates) and the design contracts that must not drift.
5. **Find the next free `CLIO-###` id. Never restart the numbering.** Check both sources and continue
   from the higher:

   ```bash
   # (a) GitHub: survives a wiped working tree (skip if the repo has no remote)
   gh issue list --state all --limit 1000 --json title \
     --jq '.[].title | capture("CLIO-(?<n>[0-9]+)").n' 2>/dev/null | sort -n | tail -1

   # (b) local issues files: covers ids drafted but not uploaded
   grep -rhoE 'CLIO-[0-9]+' --include='*-issues.md' specification/roadmap/implementation/ 2>/dev/null \
     | grep -oE '[0-9]+' | sed 's/^0*//' | sort -n | tail -1
   ```

   Pass the directory with `--include`, not a `*-issues.md` glob. Under zsh an unmatched glob aborts the
   command before `2>/dev/null` applies, and `specification/roadmap/implementation/` may not exist yet.

   The next id is `max(a, b) + 1`, zero-padded to three digits. Start at `CLIO-001` only if both sources
   come back empty. Say in the report which sources were checked: with no remote, or with `gh`
   unauthenticated, (b) alone governs.
6. If `specification/roadmap/implementation/vA.B-issues.md` already exists, ask whether to overwrite or append.
   Create the folder if it doesn't exist (`mkdir -p`).

### Step 0.5: Reconcile with the real implementation

Ground the phase in what was actually built and fixed, not only in what the specification describes. Review
fixes and hardening in earlier phases may have moved the code away from the docs.

1. Read the **real current code** this phase builds on: `server/`, `web/`, `mac/`, `tests/`, `samples/`, `tools/`,
   the dependency files, `.env.example` and `.github/workflows/`. Note the actual module and function names,
   signatures, table and column names, addresses and environment variables. Before v0.1 there is no code: say so in
   the report and rely on the specification.
2. Read the earlier phases' `specification/roadmap/implementation/*-execution-report.md` and `*code-review*.md`,
   especially their **"Fixes applied"** and **"Architecture impact"** notes.
3. Where ARCHITECTURE.md or ROADMAP.md is stale relative to a landed fix, the **code is ground truth** for
   this phase's issues. Note the drift, and put the ARCHITECTURE.md correction into the issue that touches
   that contract.
4. For owner-run tasks (the server and the reverse proxy, the token from `claude setup-token`, the phone, the Mac),
   check what can be checked read-only, e.g. requesting `/health` of the deployed service, and ask the owner about
   the rest. A task that is already done becomes a verification-only issue, not new work.

### Step 1: Decompose the phase

Turn the phase's tasks into a small set of issues, typically **2–5**. An owner-heavy phase may be a
single issue. Don't pad. Each issue is a coherent, independently verifiable slice:

- **Size** by complexity:
  - **S:** one function or file.
  - **M:** a feature across a few files.
  - **L:** a new component or a contract change.
- **Area**, one of:
  - `server`: `server/` except the two below (service functions, REST, events, tables and migrations).
  - `mcp`: the MCP server and agent tokens.
  - `tiro`: the agent queue, the Agent SDK options, Tiro's instructions.
  - `web`: `web/` (the interface, the editor, its Vitest and Playwright tests).
  - `mac`: `mac/`.
  - `config`: dependency files, `.env.example`, `.gitignore`, `.github/workflows/`, the Dockerfile.
  - `tests`: shared test equipment (`samples/`, the test agent, the MCP test client, `tools/check_criteria.py`).
  - `docs`: the `specification/` files, `docs/`, README.md, CLAUDE.md.
  - `ops`: steps the owner performs (the server, the proxy, tokens, the phone, the Mac).
- **Order by dependency.** The first issue is usually the one everything builds on. In v0.1 that is the test setup,
  GitHub Actions and `tools/check_criteria.py`: they come before the first feature.
- **Tests in every code issue.** Name the DoD ids the issue satisfies and the tests that prove each of them
  (`d0_2_1` in pytest, `D0.2.1` in Vitest and Playwright). Keep decisions in pure functions so they can be tested
  with plain data: anchors, the merge, versions, permissions. Claude is replaced by the test agent, the clock is
  injected, each server test has its own SQLite file, and **no test touches the network or needs a secret**.
- **Every DoD id of the phase is covered.** Each `DA.B.n` appears in the acceptance criteria of at least one issue.
- **Live DoD checks** go into the acceptance criteria as **Live:** items with the command that runs them. They use
  the owner's Claude subscription, so they are never part of the gates.
- **Manual DoD checks** from ROADMAP.md go into the acceptance criteria as **Manual (owner):** items. The
  executor cannot pass them on its own.
- **Contract changes:** a change to anything in ARCHITECTURE.md **§Contracts** carries the ARCHITECTURE.md
  update and the test that pins it, in the **same** issue.
- **Owner-run (`ops`) issues:**
  - List the exact commands from ROADMAP.md.
  - Mark which checks Claude can run read-only from the Mac.
  - Name any repo artifact the issue produces (e.g. `server/.env.example`).
- **Stay within the phase.** No comments in v0.2, no Tiro before v0.4, no phone layout beyond what works by itself
  before v0.6, nothing from MISSION.md's non-goals or ROADMAP.md §Deferred.

### Step 2: Write the issues file

Write `specification/roadmap/implementation/vA.B-issues.md` in English. Use **exactly** this format:

````markdown
# vA.B — Issues

Issues for phase **vA.B — {title}** (version **vA — {version title}**), derived from the Tasks and DoD in
[ROADMAP.md](../../ROADMAP.md) §vA.B and the contracts in [ARCHITECTURE.md](../../ARCHITECTURE.md). This file
covers one phase; ids continue from the previous phase (CLIO-{prev} → **CLIO-{first}…{last}**).

{1–3 sentences: what the phase delivers, what it builds on, what it leaves for later phases.}

## Issues Summary Table

| # | ID | Title | Size | Area | Phase | Dependencies |
|---|----|-------|------|------|-------|--------------|
| 1 | CLIO-{first} | {title} | M | server | vA.B | -- |
| 2 | CLIO-{…} | {title} | S | tests | vA.B | CLIO-{first} |

**Size legend:** S = one function or file · M = a feature across a few files · L = a new component or a contract change

---

## Dependency Tree

```
CLIO-{first} ({gate})
  |
  +-- CLIO-{…} (…)
  |
  +-- CLIO-{…} (…)  => {phase DoD}
```

**Parallelization hints:** {what must go first; what is independent}.

---

## vA.B — {title}

### CLIO-{id} — {Title}

**Description:**
{1–3 sentences; name the files it touches.}

**What needs to be done:**
- {bullet}

**Dependencies:** {CLIO ids, or None}

**Expected result:**
{one sentence}

**Acceptance criteria:**
- [ ] {functional criterion} ({DA.B.n})
- [ ] **Tests:** {the tests added, by kind — unit, contract, integration, interface, browser — with the DoD ids in their names}
- [ ] **Contract:** {contract + the test that pins it + the ARCHITECTURE.md or ACCESS.md update} — *(only if a contract changes)*
- [ ] **Gates:** {the gates of `CLAUDE.md` §Gates that apply}
- [ ] **Live:** {DoD id + the command that checks it with the real Claude} — *(only for items marked Live)*
- [ ] **Manual (owner):** {DoD id + the check from ROADMAP.md §vA.B} — *(only where the DoD needs the owner)*

---

{repeat the `### CLIO-{id} …` block per issue}

## vA.B scope notes

**Critical path:** CLIO-{…} → … → CLIO-{…}.
**Phase DoD (ROADMAP.md §vA.B):** {each `DA.B.n` → the issue that satisfies it}.
**Contracts touched:** {contracts + their tests, or "none"}.
**Owner steps:** {what the owner must do on the server, the phone, the Mac or with the Claude subscription, or "none"}.
**Not in this phase:** {nearby work that belongs to a later phase or to no phase}.
**Generated later:** `vA.B-github-report.md` (on upload), `vA.B-execution-report.md` (on execution).
````

### Step 2.5: Mark the phase in progress

In `specification/ROADMAP.md`, set the phase's `**Status:**` line to `🟡 In progress — issues generated
(CLIO-{first}…{last}).` If its version's `**Status:**` line (and its row in the status table at the top) says
🔲 Planned, make it 🟡 In progress too. In the **Progress by phase** table set the phase's status to 🟡 In progress and
**Started** to the current date and time (`date '+%Y-%m-%d %H:%M'`), unless it already has a start. Nothing else in the
ROADMAP changes here.

### Step 3: Report

Show the user the file path, the issue count, the `CLIO-###` range, the critical path, and which id
sources were checked. Suggest the next step:

```
/upload-issues @specification/roadmap/implementation/vA.B-issues.md   # GitHub flow
/execute-issues-file vA.B                                     # offline flow
```

Do **not** create GitHub issues or commit here. This skill only writes the local file (and the ROADMAP's status and start time), so the user can
read and edit it first.

## Important Rules

- **One file per phase**, at `specification/roadmap/implementation/vA.B-issues.md`.
- **Ids are globally sequential** (`CLIO-###`) across phase files and regeneration runs. Resolve the next id
  as `max(GitHub, local issues files) + 1`.
- **Tests in every code issue**, with the DoD ids in their names and without the real Claude. Manual DoD checks are
  labeled **Manual (owner):**, checks with the real Claude **Live:**.
- **Contract change = ARCHITECTURE.md + the pinning test**, all in the same issue.
- **Stay within the phase** and outside MISSION.md's non-goals. Simplicity beats completeness.
- **Honor the DoD.** Together, the issues must satisfy the phase DoD in ROADMAP.md §vA.B.
- **Ask on ambiguity.** If a task is under-specified, ask before inventing scope.
- **Don't touch GitHub.** `/upload-issues` does that.
