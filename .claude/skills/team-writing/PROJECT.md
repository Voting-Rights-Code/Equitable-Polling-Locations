# Project notes for the team-writing skill

This file belongs to the project. Where it differs from `SKILL.md`, this file wins.

## 1. Readers

Part-time teammates who arrive mid-context, often weeks later. Reviewers check details exactly. Every detail must be right before it reaches them.

## 2. Who posts

The agent drafts. The owner posts, or tells the agent to post that text with an explicit go. Nothing goes to GitHub or the board, and nothing is pushed, without an explicit go. After the owner posts, the agent confirms on GitHub that the text landed as intended.

## 3. Where text goes

GitHub issues and pull requests. Every ticket has a card on the project board. Every close moves the card.

## 4. Rules that this project adds

1. Style basis: ASD-STE100 (Simplified Technical English). The owner chose it on 2026-09-12 over a shorter, compressed draft. Do not compress sentences into shorthand. Do cut detail that the reader does not need.
2. PR purpose: give the bucket path, or another example that a person can picture.
3. PR test plan: name each script that was not run, for example "`Basic_analysis.r` itself was not run".
4. Review replies: reply on the reviewer's thread. The reviewer resolves their own threads.
5. Sentences: mostly under 20 words. Active voice, present tense, no contractions. No idioms and no emphasis phrases; when a sentence needs an idiom, remove the idiom and do not look for a synonym. Keep technical names exactly as they are in the code.
6. Chat messages for the team and notes for the weekly meeting follow the same rules.
7. PR description: the first line of the Purpose section names the ticket. Write "Finishes #N" or "Part of #N", and then the name of the ticket. Example: "Finishes #380 (the deliverable-folder ticket)."
   1. "Finishes" means that no work remains on the ticket after this PR merges. The card of the ticket then moves.
   2. "Part of" means that work remains. The card does not move.
   3. The person who opens the PR decides. Ask them if it is not clear.
   4. Use "Closes #N" only in a PR into `main`. GitHub closes the ticket when that PR merges.
8. Follow-on work: work that can start only after a PR merges goes in a new ticket, "blocked by" the first ticket. Do not put it in a comment on the first ticket.

## 5. Lessons

1. 2026-11-27: a drafted message said that the precinct-snapshot-upload ticket (#340) was updated. It was sent before the edit, and the reviewer noticed. Make the edit, check it on GitHub, and then write the message.
2. A trailing note was once pasted into GitHub together with the text. Nothing follows the `END PASTE` line.
