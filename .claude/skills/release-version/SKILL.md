---
name: release-version
description: Release a finished phase (A.B.0) or a correction after it (A.B.C) - check that it is ready, update VERSION, RELEASE.txt and the ROADMAP, commit, tag and push.
argument-hint: "<A.B.C>"
---

# Release a version

`/release-version 0.2.0` releases phase v0.2; `/release-version 0.2.1` releases corrections made after it. A release
needs the owner's explicit request: this command typed by the owner, or `/ship-phase` after the owner confirmed the manual
checks.

## 1. Check that it is ready

Refuse, and say what is missing, unless all of this is true:

1. The tree is clean and pushed, and the new version is higher than the latest tag.
2. Every gate in `CLAUDE.md` §Gates is green, and CI passed for the last commit
   (`gh run list --commit "$(git rev-parse HEAD)"`).
3. For `A.B.0`: every DoD item of the phase is ticked, **Live** and **Manual (owner)** ones included.
4. No HIGH or MEDIUM finding in the phase file is held without the owner's agreement to release with it.

## 2. Update the files

- **`VERSION`** — the bare version, `0.2.0`. Also the version in `README.md`, if there is one.
- **`RELEASE.txt`** — a new block under the header `Clio Docs — Release notes`, above the older ones, in plain text. Say
  what the user can do now or what was corrected, from the commits since the last tag:

  ```
  Version 0.2.0 (2027-01-21)
  ---------------------------
  - Documents can be imported, written, saved and restored
  ```

- **`specification/ROADMAP.md`**
  - For `A.B.0`: the phase's **Status:** line becomes ``✅ Closed — released `A.B.0`.`` In "Progress by phase" fill in
    Finished, Release, and Claude's working time from
    `python3 tools/claude_time.py --since <Started> --until <Finished>`, rounded to minutes. Do it now, because Claude Code
    deletes old session logs.
  - For a correction: the releases become a range, `A.B.0`–`A.B.C`.
  - The version's **Status:** line and its row in the status table: ✅ when all its phases are closed, otherwise 🟡.

## 3. Commit, tag, push

Commit only these files as `Release vA.B.C`, create an annotated tag `vA.B.C`, and push the commit and the tag. Tell the
owner the version, the commit and the release notes.
