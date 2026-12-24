---
name: upload-issues
description: Upload one phase's issues file to GitHub one by one with version, phase, size and area labels and dependency comments, then write vA.B-github-report.md.
---

# Skill: Upload Phase Issues to GitHub

Upload the issues of one phase file to GitHub one by one, with labels and dependencies.

## Usage

```
/upload-issues <phase-issues-file>
```

Example: `/upload-issues @specification/roadmap/implementation/v0.2-issues.md`

The file is the breakdown of one ROADMAP phase (`vA.B`) into `CLIO-###` issues, written by `/generate-issues`. If it does not exist yet, run `/generate-issues vA.B` first.

## Instructions

### Step 1: Read the issues file

Read the provided file (e.g., `specification/roadmap/implementation/v0.2-issues.md`).

Determine from the file name and heading:
- **Phase** `vA.B` (e.g. `v0.2`) and **version** `A` (e.g. `0`)

Parse the **Issues Summary Table** to extract for each issue:
- `ID` (e.g., CLIO-001)
- `Title`
- `Size` (S, M, L)
- `Area` (`server`, `mcp`, `tiro`, `web`, `mac`, `config`, `tests`, `docs`, `ops`)
- `Phase` (the ROADMAP phase it implements, e.g. `v0.2`)
- `Dependencies` (list of CLIO-xxx IDs)

Then parse each **detailed issue section** (heading with CLIO-xxx) to extract:
- `Description`
- `What needs to be done` (full content)
- `Dependencies`
- `Expected result`
- `Acceptance criteria` (checklist with the DoD ids from ROADMAP.md)

### Step 2: Confirm with user

Show the user a summary of what will be created:
- Number of issues
- Phase label (e.g., `v0.2::phase`)
- Full list of labels that will be created
- That the repository is public, so the issue texts will be public too
- Ask for confirmation before proceeding (called from `/ship-phase`, its confirmation is enough)

### Step 3: Create labels (if they don't exist)

Every issue gets four labels:

| Label | Example | Use |
|-------|---------|-----|
| `vA::version:A` | `v0::version:0` | all issues of a version |
| `vA.B::phase` | `v0.2::phase` | all issues of a phase; `/execute-issues` and `/ship-phase` select by it |
| `vA::size:S`, `M` or `L` | `v0::size:M` | size |
| `vA::area:<area>` | `v0::area:server` | component |

Create only the labels that this file needs:

```bash
gh label create "v0::version:0"   --color "0E8A16" --description "Version v0 — The prototype" 2>/dev/null || true
gh label create "v0.2::phase"     --color "5319E7" --description "Phase v0.2 — Library and editor" 2>/dev/null || true

gh label create "v0::size:S" --color "28A745" --description "One function or file" 2>/dev/null || true
gh label create "v0::size:M" --color "FFC107" --description "A feature across a few files" 2>/dev/null || true
gh label create "v0::size:L" --color "DC3545" --description "A new component or a contract change" 2>/dev/null || true

gh label create "v0::area:server" --color "1D76DB" 2>/dev/null || true
gh label create "v0::area:web"    --color "6F42C1" 2>/dev/null || true
# ... mcp / tiro / mac / config / tests / docs / ops as needed
```

### Step 4: Create issues ONE BY ONE

**IMPORTANT:** Issues must be created one at a time, sequentially. After creating each issue:
1. Show the user the result (issue number, URL)
2. Proceed to the next issue immediately (do not wait for confirmation between issues)

For each issue (in order from the summary table):

1. Build the issue body in markdown:

```markdown
## Description
{description from the detailed section}

## What needs to be done
{full content from the detailed section}

## Dependencies
{dependency list, with references to already-created issue numbers}

## Expected result
{expected result from the detailed section}

## Acceptance criteria
{checklist from the detailed section}

---
**ID:** {CLIO-xxx}
**Size:** {S/M/L}
**Version:** vA
**Area:** {server/mcp/tiro/web/mac/config/tests/docs/ops}
**Phase:** {vA.B from ROADMAP}
```

2. Create the issue with a single `gh issue create` command (one issue per command, never batch):

```bash
gh issue create \
  --title "CLIO-xxx: {title}" \
  --label "vA::version:A,vA.B::phase,vA::size:{S/M/L},vA::area:{area}" \
  --body "$(cat <<'BODY'
{issue body}
BODY
)"
```

3. Record the mapping: CLIO-xxx -> GitHub issue #number

4. Report to user: `Created CLIO-xxx -> #{number}: {title}`

5. If the issue has dependencies on already-created issues, add a comment:

```bash
gh issue comment {issue-number} --body "Blocked by #{dep-issue-number} (CLIO-xxx)"
```

6. Move to the next issue.

### Step 5: Generate report

After all issues are created, generate a report file at:
`specification/roadmap/implementation/vA.B-github-report.md`

Content:

```markdown
# Phase vA.B -- GitHub Issues Report

**Uploaded:** {date}
**Repository:** {github repo URL}
**Total issues:** {count}

## Issue Mapping

| CLIO ID | GitHub # | Title | Phase | Labels | URL |
|---------|----------|-------|-------|--------|-----|
| CLIO-001 | #1 | Tests and GitHub Actions | v0.1 | v0::version:0, v0.1::phase, v0::size:M, v0::area:config | {url} |
| ... | ... | ... | ... | ... | ... |

## Labels Created

{the labels created in this run, or "none: all existed already"}
```

Commit the issues file, the report and the ROADMAP's status change together and push:

```bash
git add specification/roadmap/implementation/vA.B-issues.md specification/roadmap/implementation/vA.B-github-report.md specification/ROADMAP.md
git commit -m "docs(vA.B): the phase's issues and the GitHub report" -m "Co-Authored-By: <the running model> <noreply@anthropic.com>"
git push
```

### Step 6: Report to user

Show the user:
- Total issues created
- Link to the GitHub issues page
- Path to the generated report file

## Error Handling

- If `gh` is not authenticated, tell the user to run `gh auth login`
- If the repo has no GitHub remote yet, tell the user to create one (`gh repo create`) before uploading
- If an issue already exists with the same title, skip it and note in the report
- If label creation fails, continue (labels may already exist)
- On any failure, report what was created so far and what remains
