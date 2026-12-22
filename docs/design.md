# Still Loads: design

Status: approved by the owner on 23 December 2026. "Still Loads" is a working name.

## What it is

A public web page that answers one question every night: can a researcher still load this AI benchmark? It lists each benchmark dataset, whether it loads, why not if it fails, and a working alternative where one is known.

## Why build it

AI researchers score models on shared datasets, mostly hosted on Hugging Face. Datasets stop loading when the loading library changes, when an owner deletes them, or when access is restricted. People find out only when their own run crashes.

Measured on 23 December 2026, using the 407 datasets that tasks in `lm-evaluation-harness`, a widely used testing tool, actually load:

| Finding | Count |
|---|---|
| Broken: old loader file that the current library rejects | 27 |
| Broken: old short name that the current library rejects (`xnli`, `paws-x`) | 2 |
| **Broken in total** | **29 (7%)** |
| Deleted or private | 2 |
| Need access approval | 9 |

How sure this is: all 29 failed in real loads with `datasets` 5.2.0, using the same settings the tool uses. Six more datasets have an old loader file, but the tool passes extra settings that avoid it, and all six loaded. Most of the remaining datasets have not been loaded yet, so 29 is a minimum. An earlier draft said 37 of 411. That came from a text search that counted names no task loads and missed the extra settings.

For the owner, the aim is career value: a live public result, fixes accepted by well-known projects, and a system small enough to explain without AI help.

## Goals for the first two weeks

1. The page is live and updates itself every night at no cost.
2. It covers all datasets in the `lm-evaluation-harness` task files, plus a short hand-picked list.
3. Seven nights pass with no healthy dataset marked broken.
4. At least three fixes or reports are sent to the projects affected.
5. The owner can explain every status and rule without AI help.

## Non-goals

- Judging whether a benchmark is good, fair, or correctly scored.
- Hosting or repairing datasets.
- Posting to other projects automatically. The owner approves and sends every report.
- Accounts, logins, email alerts, or a public API.
- Checking every configuration of every dataset. Version 1 checks one per dataset.

## What would make it a failure

A false "broken" label. One wrong accusation costs more trust than ten missed problems, so every unclear result is shown as "unsure".

## Approaches considered

| Approach | For | Against |
|---|---|---|
| A. Ask Hugging Face's own checking server | One request per dataset | Gives the same answer for "deleted" and "needs approval", and shows their view, not a researcher's |
| B. Load the first row for real, every night | Shows exactly what a researcher would see, and catches new kinds of failure | Slower, and must respect request limits |
| C. Only look for old loader files | Fastest | Would have missed the short-name failures, and would have wrongly flagged the six that load with extra settings |

**Chosen: B.** It is the only one whose result anyone can repeat with one line of code. The assistant made this choice, and approving this document approves it.

## Statuses

| Status | Meaning | Rule |
|---|---|---|
| Loads | The first row was read | One success is enough |
| Broken | A permanent error | The error matches a known permanent type, twice in the same night, each time with an empty cache |
| Locked | Needs access approval | The library reports a gated dataset, twice in the same night |
| Gone | Deleted or private | The library reports that it does not exist, twice in the same night; the page says "deleted or private" because outsiders cannot tell which |
| Unsure | Anything else | Request limits, timeouts, server errors, and any error type not seen before |

"Unsure" never replaces an earlier confirmed status. The row keeps that status and shows the date it was last confirmed. A new error type stays "unsure" until the owner adds a rule for it.

Known permanent errors at launch: an old loader file, an old short name, a missing configuration or split, and missing data files.

**Changed data** is a separate mark, not a status. The checker records a fingerprint of the data files, ignoring the description page. If the fingerprint changes, the row shows "data changed on" with the date.

## Safeguards against false alarms

- **Request limits.** Hugging Face allows 500 anonymous requests per 5 minutes and reports how many remain. The checker slows down before reaching the limit. In testing, 19 datasets failed only because this limit was hit, so a limit error is never "broken".
- **Empty cache.** The library can fall back to an old saved copy and hide a failure. Every check starts empty.
- **Bad-night stop.** If more than 5% of the datasets that loaded yesterday fail tonight, nothing new is published. The page keeps yesterday's results and says so. The owner reviews, then publishes or discards. A new library version could trigger this for real. The first run has no "yesterday", so the owner reviews it by hand before launch.
- **Mistake link.** Every row links to a ready-filled GitHub issue. The owner can switch any row to "unsure" at once by adding it to a small override file.

## The page

One page, readable on a phone, in light and dark mode. From top to bottom:

1. Name, one-sentence purpose, and when the last check finished.
2. Counts for each status. Selecting one filters the list.
3. A search box.
4. The list, broken first, then by monthly downloads. Each row shows status, dataset name, reason in plain words, and monthly downloads.
5. Opening a row shows the exact error, one line of code to repeat the test, the date it was first seen, a working alternative, and any fix that was sent.
6. A short "How this works" section, including the statement that AI wrote the code and how it was checked.

Status is always shown in words, never by colour alone. The full list must be readable without JavaScript; only search and filtering need it.

Sorting by downloads matters because most broken datasets are rarely used, and readers should see the important ones first.

## Working alternatives

- **Old short names:** the checker looks up the full name and tests it the same night.
- **Everything else:** a hand-kept file lists each alternative with its evidence, for example "`lm-evaluation-harness` now uses `baber/piqa`".
- An alternative is shown only if it loaded that night. The page states that its contents were not compared with the original.

## How it runs

```
list of datasets  ->  nightly checker  ->  results files  ->  web page
(task files +         (loads the first     (latest status     (plain HTML)
 hand-picked list)     row of each)         + change log)
```

- **Where:** GitHub Actions runs the check, and GitHub Pages hosts the page. Both are free for public projects.
- **When:** once a night, away from the start of the hour, when GitHub's queue is busiest.
- **Results files:** one file holds the latest status, and one holds a log of status changes only. The nightly update also prevents GitHub from switching the schedule off, which it does after 60 days without activity.
- **Language:** Python, because the loading library is Python. The page is plain HTML with one small script.
- **How long:** about 25 minutes. Each dataset needs 3 to 4 limited requests to load and one for its fingerprint, measured on six datasets.
- **Dataset list:** rebuilt weekly from the task files. A dataset that leaves the task files leaves the page, but its history stays in the log. Version 1 loads each dataset the way the tool does: the configuration, split, and file settings of the first task that names a configuration, or of the first task if none does. If no configuration is named, it checks the first available. A few tasks set their dataset name in code instead of in the task file, and version 1 misses those.
- **Project home:** a public repository on the owner's GitHub account, under the MIT licence. It is created only when the owner says so.

## Safety

- No passwords, tokens, or accounts. The checker sees what an anonymous visitor sees.
- Version 4 or later of the library is required, because older versions can run code that comes with a dataset.
- Dataset names and error messages come from strangers, so the page always displays them as plain text.
- The nightly job may write only to this project's results and page.

## How we know it is right

Known answers, confirmed by real loads on 23 December 2026:

| Dataset | Expected |
|---|---|
| `openai/gsm8k` | Loads |
| `ybisk/piqa` | Broken, old loader file |
| `xnli` | Broken, old short name |
| `Idavidrein/gpqa` | Locked |
| `miulab/tmlu` | Gone |

- Automatic tests replay saved error messages, including the request-limit error, and check the status each one receives.
- A live test checks the datasets above before each release. If one was repaired in the meantime, the test needs updating, and that is not a failure.
- Before launch, the owner repeats the one-line test by hand for 20 rows: every kind of status, and at least 10 marked broken.

## Two-week outline

- **Week 1:** checker, known-answer tests, page, and the first nightly run.
- **Week 2:** watch the nightly runs, do the 20-row check, add alternatives for the ten most-downloaded broken datasets, send the first three reports, then announce it.

## Stop or continue

Six weeks after launch, continue if at least one outside project accepts a fix, or at least three strangers open an issue or link to the page. Otherwise leave it running, write up what was learned, and move on.

If it continues, possible next steps are status badges for dataset pages, more source projects such as `lighteval`, and the larger score checker from the research report.

## Known risks

- **Hugging Face may repair many of these at once.** The page would still catch deleted, locked, and changed datasets, but with less to show.
- **The audience is small.** Success is accepted fixes, not stars.
- **GitHub's shared machines may already have used up the anonymous request limit.** If so, the check spreads over several hours. The last resort is a free read-only Hugging Face token, which the owner would create.

## Left to the builder

- Page styling within the rules above, file layout, and the choice of small helper libraries.
- The exact pacing within the request limit.
- How the fingerprint is stored. Hugging Face's file listing gives a content ID for each file, which was confirmed on `openai/gsm8k`.
- How the owner approves results after a bad night, as long as it takes one step.
