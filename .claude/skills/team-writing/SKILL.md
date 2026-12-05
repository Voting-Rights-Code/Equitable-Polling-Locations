---
name: team-writing
description: Use when about to draft, revise, or post any text that a person will read outside this session - a ticket or issue, a PR description, a review reply, a close comment, a status update, or anything the user will paste - and when about to tell someone that work is done, fixed, or verified.
---

# Writing for people who were not in the session

**Core principle:** the reader arrives without your context, often weeks later. They must be able to find what they need, understand it, and act on it. Check every fact before you write it. Give the user text that they can paste as it is.

Style basis: ASD-STE100 (Simplified Technical English). The same rules satisfy ISO 24495-1 (plain language).

**First, read `PROJECT.md` in this skill's folder, if it exists.** It names this project's readers, says who posts, and can add or change rules. Where it differs from this file, it wins.

## 1. Sentence rules

1. One idea per sentence. Full sentences. No arrows, no shorthand.
2. One word per meaning. If a thing is "the deliverable folder", it is never also "the subfolder" or "the directory".
3. Name things, not numbers. Never a bare "#380". Write "the deliverable-folder ticket (#380)". The same for commits, steps, and options: say what it is, then give the id.
4. Exact references: absolute dates (2026-11-28), exact commit hashes (the first eight characters or more), file paths with line numbers.
5. People by @handle in text for the team.
6. Numbered sections and numbered lists, so that a reader can answer "section 4, item 2".
7. A CAUTION block before anything that can destroy data or mislead a reader:

   > **CAUTION:** `scripts/migrate.sh` deletes the old folder when it finishes.

## 2. Summary first

1. Every message starts with what it means for the reader, in plain words. Detail follows.
2. In a PR, mark a section that a reviewer must not miss: "Read this section first, @handle". It says what changes in their daily work and how to object.
3. In chat with the user: the verdict or decision first, then the evidence, then what you need from them. When they say they are not following, restate in simpler words. Do not add detail.

## 3. Shapes

Use these parts, in this order, as numbered sections. Write "None." in a part that has nothing to say; do not drop the part.

### 3.1 Ticket

The ticket body is the spec. Agree the design first; write no spec before that. The spec lives in the body of the ticket that started the work, not in a repository file. Use numbered sections. When the design changes after review, add a section, "Changes from the review"; do not rewrite what was there.

### 3.2 PR description

1. **Purpose** - what and why, with a path or an example that a person can picture.
2. **Changes from each review round** - one numbered item for each reviewer point: what they said, what was done.
3. **What changed, by file.**
4. **What this changes in your workflow** - marked "Read this section first, @handle" when someone must act.
5. **Test plan** - checked boxes, each with the exact command, the commit, and the counts. A box says what was NOT run: "`nightly_export.sh` itself was not run".
6. **Limits.**
7. **Out of scope** - each item with the ticket that owns it.

### 3.3 Close comment

1. **Verified** - what was verified, on which branch and commit, point by point against the ticket's own list.
2. **Not checked.**
3. **Leftover** - any small item that remains, and who owns it.

Never close blind. If a point on the ticket's own list is not done, tell the user before you draft a close. A close also moves the board card, when the project has a board.

### 3.4 Review reply

Reply on the reviewer's thread. The reviewer resolves their own threads. Agree plainly when the reviewer is right. Check the facts again before you disagree: never tell a reviewer that they are wrong when they are not.

## 4. Checks before text leaves the session

1. Check every factual claim against the disk or the tracker before you write it. A report from another agent is not evidence until you have verified it yourself.
2. Each statement is one of: verified, taken from one run, or read from code and not executed. Say which when it matters. When you could not check a claim, tell the user which one, above the paste block.
3. Never write "done" before the thing is done. (A drafted "the ticket is updated" once went out before the edit, and the reviewer noticed.)
4. Before text goes to an exact reader, make a fact audit: list each claim and how it is known.
5. For a decision or a large PR, run an adversarial review with four agents, each with a different angle: the code paths, the other side of the system, actually running it, and the case against the decision. In the first round, ask "who else writes these files?" and "how would this defeat the tests?". Verify their findings yourself.

## 5. Handoff to the user

1. You draft; the user posts. Nothing goes to a team surface, and nothing is pushed, without an explicit go.
2. Wrap each text to paste as shown below. Put notes for the user above the first block. Nothing follows the last END line. (A trailing note was once pasted into the tracker.)

   ```
   ===== BEGIN PASTE: <what it is and where it goes> =====
   <the text>
   ===== END PASTE =====
   ```

3. After the user posts, confirm on the tracker that the text landed as intended.
