# How it works

## The test

For each dataset, we ask Hugging Face's `datasets` library for the first row,
the same way lm-evaluation-harness would. We use the newest version of the
library, an empty cache, and no account. The empty cache matters: the library
can fall back to an old saved copy, which would hide a failure.

The page shows the line of code for each test, so anyone can repeat it.

## What each status means

| Status | Meaning |
|---|---|
| Loads | We read the first row. |
| Broken | It fails with an error that will not go away by itself. |
| Gone | It was deleted or made private. From outside, we cannot tell which. |
| Locked | The owner must approve each person who wants to use it. |
| Unsure | We did not get a clear answer. |

Only errors on a short list in
[classify.py](../stillloads/classify.py) can make a dataset broken, gone, or
locked. A new kind of error is "unsure" until a person has looked at it.

## The twice rule

One failure proves little. Every broken, gone, or locked dataset is tried again
later the same night, again with an empty cache. Both attempts must give the
same answer. If the second one loads, the dataset loads. If the two disagree,
it is "unsure".

## The request limit

Hugging Face allows 500 requests every five minutes without an account. One
load needs about four. We stay under 450, which is why a full check takes a
while. If we are limited anyway, we wait five minutes and try again. "Too many
requests" says nothing about the dataset, so it can never make one "broken".

## Unclear nights

If tonight's answer is "unsure", the page keeps the last clear answer and shows
the date it was confirmed.

If more than 5% of the datasets that loaded yesterday do not load tonight, the
problem is probably ours, not theirs. Nothing new is published. The page keeps
yesterday's results and says so, and a person decides what to do:

1. Read `data/held.json` to see what happened.
2. On GitHub, open Actions, then "Nightly check", then "Run workflow".
3. Choose `approve` to publish the results, or `discard` to drop them.

The very first results always wait for this review.

## Changed data

We record a fingerprint of each dataset's files, ignoring its description. If
the fingerprint changes, the row says when. Scores from before and after that
date may not be comparable.

## Working alternatives

An alternative is shown only if it loaded the same night. We do not compare its
contents with the original, unless it is the same dataset under its full name.

## What we do not check

- Whether a benchmark is good, fair, or scored correctly.
- Every configuration of a dataset. We check one.
- Anything beyond the first row.
- Tasks that set their dataset name in code instead of in a task file.
