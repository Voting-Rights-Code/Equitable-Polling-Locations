# One-off analyses

This folder has one guide for each one-off analysis. A guide explains the question the analysis answers, how it answers it, the decisions made along the way, and what was shared, and with whom. It ends with how to run the analysis again. Start with the index below.

## Index

| Guide | What it answers | Location | Shared |
|---|---|---|---|
| [Precinct analysis](precinct_analysis.md) | Which voters drive more than 15 or 20 minutes to their polling location, under the current precincts and under the model's optimal assignment? | Monongalia County, WV | July 2026 |
| [Tarrant closure analysis](tarrant_closure_analysis.md) | Did the county close polling locations at a higher rate where more Latine voters live, and does a race-blind selection do the same? | Tarrant County, TX | Sept 2026 |

When you add a guide, add a row here.

## Two terms

These docs use two terms with one meaning each.

1. **One-off analysis.** A full analysis outside the main workflow. It has its own inputs, run order and deliveries. The main workflow runs the model and then `Basic_analysis.r`; see [result_analysis.md](../result_analysis.md). Example: the Monongalia precinct analysis.
2. **Single delivery.** A delivery that is made one time, to ask the client a question, and that no script runs again. A one-off analysis can include single deliveries. Example: the image of Monongalia precincts 2, A and B, made to ask the county how those precincts are split.

A one-off analysis that builds on `Basic_analysis.r`, such as the Tarrant closure analysis, uploads with the main pattern. A one-off analysis that does something different, such as the Monongalia precinct analysis, also adds a deliverable folder and a record of its inputs. Both rules, and where a single delivery's bucket path is recorded, are in [One-off analyses](../analysis_storage.md#one-off-analyses) in `analysis_storage.md`. The guides link to it and do not repeat it.


## Template for a guide

Copy these sections into a new file, `docs/one_off_analyses/<analysis_name>.md`. Keep the order. Write "None." in a section that has nothing to say.

**Write for the person who will check this analysis or run it again.** They are familiar with the repo and with how the tool works. They might not have worked on this analysis. Tell them what the code does, what goes in, what comes out, and which choices change the results. Leave out explanations meant for a client or the public.

A guide is about the analysis first: why it was done and what it does. Only the last section is about how to run it. Make each section as long as the work needs. A small analysis can have one paragraph per section. [precinct_analysis.md](precinct_analysis.md) is an example of a large one.

```markdown
# <Name of the analysis>

<The question, who asked it, what we found, and who saw the results and when.>

## The question

<What was asked, by whom, and why.>

## How we answer it

<The method in plain words.>

## The process

<An explanation of the code, from the inputs to the deliverables.>

## Choices and limits

<The assumptions, and what they mean for the results.>

## What was delivered

<What the code produces when it is run, what each output shows, and who received results.>

## To run it again

<The scripts, the inputs and the order, so that a delivery can be checked or rebuilt.>
```

If an analysis does not fit this template, it has probably become part of the main workflow. Document it in `result_analysis.md` instead.
