# Decisions

A dated log of what was decided, why, and what went wrong. Newest last.

## 23 December 2026: how to test a dataset

Three ways were considered.

| Approach | Result |
|---|---|
| Ask Hugging Face's own checking server | Rejected. It gives the same answer for "deleted" and "needs approval". |
| Look for old loader files | Rejected. It misses other kinds of failure, and wrongly flags datasets that load with extra settings. |
| Load the first row for real | Chosen. Anyone can repeat the result with one line of code. |

## 23 December 2026: the first number was wrong

The first count said 37 of 411 datasets were broken. It came from a text search
through the task files. It included names that no task loads, and six datasets
that load because the task passes extra settings.

Loading every suspect for real gave 29. The list is now built by reading the
task files properly, including the templates they share. That finds 409 datasets.

**Lesson:** do not publish a number that no real load has confirmed.

## 23 December 2026: when a failure counts

- The same failure must happen twice in one night, for the same reason, each
  time with an empty cache.
- Only errors on a short list count. Everything else is "unsure".
- "Too many requests" never counts. In an early test, 19 datasets failed only
  because of the request limit.
- If more than 5% of the datasets that loaded yesterday fail tonight, a person
  must look first.

## 23 December 2026: what the independent review found

A second AI reviewed the finished code and injected about 2,300 failures. It
found two serious mistakes that 86 passing tests had missed:

1. **An override was ignored while results waited for approval.** A person could
   mark a result as wrong, and approving would still publish it. Overrides now
   apply when the page is built.
2. **We could blame a dataset for our own choice.** If a task named a split but no
   configuration, we picked a configuration that might not have that split, then
   called the dataset broken. Now we read the first split of what we picked, and
   the page shows what that was. No dataset in the first full run was affected.

It also found that:

- the library can hide a server error and blame the dataset, so we now watch
  every request;
- a very slow night would have been cut off with nothing saved, so a check now
  stops after 90 minutes and keeps what it has;
- errors could contain folder names from the computer that ran the check, so
  those are removed.

**Lesson:** tests written by the author of the code share the author's blind
spots.

## 23 December 2026: a new kind of failure

The first full run had 8 "unsure" results.

- Three were image datasets. We were trying to open the pictures. Now we only
  check that they arrive.
- Four, all from `proxectonos`, are really broken. Their settings name files that
  do not exist. Three ask for `dev` or `validation`, but the file is called `val`.
  The fourth asks for `train.csv`, but the file is `XStoryCloze_train_gl.tsv`.
  This kind of error is now on the list.
- One, `xinrongzhang2022/InfiniteBench`, stays "unsure". lm-evaluation-harness
  passes a setting for it that we do not copy, so our failure is not theirs.

## Known limits

- On 23 December 2026 the nightly job ran on GitHub for the first time, started
  by hand. It gave the same result as our own computer for all 417 datasets. A
  run started by the schedule had not happened yet on that day.
- A split written as `test[:1]` would be reported as missing. No dataset on the
  list uses this.

## 23 December 2026: results before launch

Two full runs of 417 datasets gave the same answers, apart from the three image
datasets fixed in between. The datasets that did not load were then checked once
more with the final code.

| Status | Datasets |
|---|---|
| Loads | 364 |
| Broken | 40 |
| Locked | 10 |
| Gone | 2 |
| Unsure | 1 |

Of the 40 broken datasets, 33 come from the lm-evaluation-harness task files.
The other 7 are on the hand-picked list.

The project's owner then compared 20 rows of the page with what the library
says: 12 broken, 2 gone, 2 locked, 1 unsure, and 3 that load. All 20 matched. The
sample was chosen to include every status, so it does not measure an error rate.

## 23 December 2026: what the security audit found

An AI audited the whole project. It found eight weaknesses and no sign that
anyone had used them.

The most important one was our own mistake. The nightly job is split in two, so
that the part that reads strangers' data cannot publish anything. But the tool
that installs our libraries shares a download cache between jobs by default. An
attacker who took over the first job could have used it to reach the second.

All eight are fixed. The [threat model](../THREAT_MODEL.md) lists what protects
the project now, and what we chose to accept.

**Lesson:** a wall between two parts only works if nothing else connects them.
Check the defaults of every tool that both sides use.
