# Still Loads

Can you still load this AI benchmark? Still Loads checks every night.

**[See the results](https://sdbrj26.github.io/still-loads/)**

AI researchers score models on shared datasets, mostly hosted on Hugging Face.
Datasets stop loading when the loading library changes, when an owner deletes
them, or when access is restricted. People usually find out when their own run
crashes. This project loads the first row of each dataset every night and
publishes the result on one page.

It covers the datasets used by the tasks in
[lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness),
plus a few well-known ones listed in [data/extra.yml](data/extra.yml).

## One night

```mermaid
flowchart TD
    accTitle: One night of Still Loads
    accDescr: GitHub starts the check, every dataset is loaded and given a status. A normal night is published by itself. A bad night waits for a person.
    start["GitHub starts the check"] --> load["Load the first row<br>of every dataset"]
    load --> status["Give each one a status"]
    status --> compare{"Did more than 5%<br>newly fail?"}
    compare -- No --> publish["Publish the results"]
    compare -- Yes --> hold["A person approves<br>or discards them"]:::person
    publish --> page["Web page"]
    hold -- approved --> page
    classDef person fill:#FAC775,stroke:#854F0B,color:#412402
```

The orange box is the only step that waits for a person.
[How it works](docs/how-it-works.md) has two more drawings.

## AI wrote this code

A person directs the project, reviews its results, and sends every report. AI
wrote nearly all of the code. This is how it is checked:

- Tests replay real error messages, including the one for "too many requests".
- A live test loads datasets whose correct answer is already known.
- A person repeats 20 results by hand before launch.
- Anything unclear is shown as "unsure", never as "broken".

[How it works](docs/how-it-works.md) explains every rule in plain words.
[Decisions](docs/decisions.md) records what was decided, and what went wrong.

## Found a mistake?

Every row on the page has a "Report a mistake" link. A wrong "broken" is the
most serious kind of bug here, so those reports come first.

## Run it yourself

You need [uv](https://docs.astral.sh/uv/). No account or token is needed.

```
uv run python -m stillloads.cli check --only openai/gsm8k ybisk/piqa
uv run pytest -m "not live"
```

The first command loads two datasets and prints what happened. The second runs
the tests that need no network.

## Licence

MIT
