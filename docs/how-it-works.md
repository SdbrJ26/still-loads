# How it works

## The test

For each dataset, we ask Hugging Face's `datasets` library for the first row,
the same way lm-evaluation-harness would. We use the newest version of the
library, an empty cache, and no account. The empty cache matters: the library
can fall back to an old saved copy, which would hide a failure.

The page shows the line of code for each test, so anyone can repeat it. A
failure usually appears as soon as that line runs. To be sure that a dataset loads, also
ask for its first row.

Some tasks do not name a configuration, although the dataset has several. Then
we pick the first one and read its first split. The line of code shows what we
picked.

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

Every dataset goes through the same questions:

```mermaid
flowchart TD
    accTitle: How one dataset gets its status
    accDescr: If the first row loads, the status is loads. An error that is not on the short list gives unsure. Only a listed error that happens twice for the same reason gives broken, gone, or locked.
    first{"Did the first<br>row load?"} -- Yes --> loads["Loads"]
    first -- No --> known{"Is the error on<br>our short list?"}
    known -- No --> unsure["Unsure"]
    known -- Yes --> second{"Second try:<br>same reason?"}
    second -- "No, it loaded" --> loads
    second -- "No, something else" --> unsure
    second -- Yes --> bad["Broken, gone, or locked"]
```

## The twice rule

One failure proves little. Every broken, gone, or locked dataset is tried again
later the same night, again with an empty cache. Both attempts must give the
same answer. If the second one loads, the dataset loads. If the two disagree,
it is "unsure".

## When Hugging Face has a problem

The library sometimes treats a failed request as "this file does not exist" and
then blames the dataset. So we watch every request. If one fails because of a
server error or a lost connection, that attempt can never make a dataset
broken, gone, or locked.

## The request limit

Hugging Face allows 500 requests every five minutes without an account. One
load needs about four. We stay under 450, which is why a full check takes a
while. If we are limited anyway, we wait five minutes and try again. "Too many
requests" says nothing about the dataset, so it can never make one "broken".

A check stops after 90 minutes. Datasets it did not reach are "unsure".

## Unclear nights

If tonight's answer is "unsure", the page keeps the last clear answer and shows
the date it was confirmed.

## Bad nights

If more than 5% of the datasets that loaded yesterday do not load tonight, the
problem is probably ours, not theirs. Nothing new is published. The page keeps
the last good results and says that the night was unreliable.

A person then decides:

1. Read `data/held.txt`. It lists every dataset that did not load, and why.
2. Look for a pattern.
   - Mostly "unsure": Hugging Face or our own check had a problem. Discard.
   - Mostly "broken" for one shared reason: something really changed, for example
     a new version of the library. `library` in `data/held.json` shows the
     version. Run the line of code for two or three of them. If they fail for you
     too, approve.
3. On GitHub, open Actions, then "Nightly check", then "Run workflow". Choose
   `approve` or `discard`.

Waiting a night is safe, because the page still shows the last good results. If
the next night is normal, the warning disappears by itself. But if the change is
real, every night is held again, and the page stays old until someone approves.

The very first results always wait for this review.

## When we are wrong

Add the dataset to `data/overrides.yml` and push. The page is rebuilt right away
and shows the dataset as "unsure", under review. This also works for results
that are still waiting for approval. Remove the line once the cause is fixed.

## Changed data

We record a fingerprint of each dataset's files, ignoring its description. If
the fingerprint changes, the row says when. Scores from before and after that
date may not be comparable.

## Working alternatives

An alternative is shown only if it loaded the same night. We do not compare its
contents with the original, unless it is the same dataset under its full name.

## The whole system

Orange boxes are kept or decided by a person. The rest runs by itself. The part
that reads other people's data cannot change anything.

```mermaid
flowchart TD
    accTitle: The whole system
    accDescr: Lists of datasets feed a check job that cannot write anything. A second job saves the results and builds the page. A person decides about bad nights and corrects mistakes that visitors report.
    tasks["Task files of<br>lm-evaluation-harness"] --> list
    extra["Hand-picked list"]:::person --> list
    subgraph check ["Check job: can read, cannot write"]
        list["Combined list"] --> pace["Stay under the<br>request limit"]
        pace --> try["Load the first row<br>empty cache, no account"]
        try -- "limit reached:<br>wait, try again" --> pace
        try -- "error on our short list" --> second["Second try<br>later that night"]
        try -- "loaded, or unclear error" --> compare
        second -- "same reason again" --> copy["Look for a<br>working copy"]
        second -- "different answer" --> compare
        copy --> compare{"Did more than 5%<br>newly fail?"}
        list --> details["Read downloads and<br>data fingerprint"]
        details --> compare
    end
    copies["Known copies"]:::person --> copy
    compare -- No --> save
    compare -- Yes --> hold["A person approves<br>or discards"]:::person
    subgraph publish ["Publish job: can write"]
        save["Save the results"] --> build["Build the page"]
    end
    hold -- approved --> save
    build --> page["Web page"]
    page --> report["Visitors report<br>mistakes"]
    report --> fix["A person corrects<br>the row"]:::person
    fix --> build
    style check fill:none,stroke:#888888,stroke-dasharray:4 4
    style publish fill:none,stroke:#888888,stroke-dasharray:4 4
    classDef person fill:#FAC775,stroke:#854F0B,color:#412402
```

## What we do not check

- Whether a benchmark is good, fair, or scored correctly.
- Every configuration of a dataset. We check one.
- Anything beyond the first row.
- Tasks that set their dataset name in code instead of in a task file.
