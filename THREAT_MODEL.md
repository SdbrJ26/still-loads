# Threat model

What could go wrong with Still Loads, who could cause it, and what stops them.
Written on 23 December 2026, after a security audit of the whole project. The
weaknesses it found were fixed the same day and are listed under
[Protected](#protected).

To report a problem, see [SECURITY.md](SECURITY.md).

## What we protect

In order of importance:

1. **The truth of the results.** People may stop using a dataset because of this page.
2. **The repository and the page.** Whoever can write to them can publish anything under this name.
3. **The people who use it:** visitors to the page, and anyone who runs the checker on their own computer.
4. **The nightly run.** If it stops, the page gets old.

There are no user accounts, passwords, payments, or personal data to steal.

## Who could cause harm

| Who | What they control |
|---|---|
| A dataset owner | The data, settings, and configuration names of their dataset, and so the text of some errors |
| A contributor to lm-evaluation-harness | Task files, and so dataset names and load settings, once their change is accepted there |
| Someone who takes over a library we use | Code that runs in our jobs |
| Anyone with a GitHub account | Issues and pull requests here |
| Someone who takes over the owner's GitHub account | Everything |

## Where trust changes

```mermaid
flowchart LR
    accTitle: Trust boundaries
    accDescr: Task files, datasets, and libraries are not trusted. They are handled by a check job that cannot write. Only five result files pass to a publish job that can write to the repository and the page.
    subgraph outside ["Not trusted"]
        tasks["Task files"]
        data["Datasets and<br>their settings"]
        libs["Newest datasets<br>library"]
    end
    subgraph check ["Check job: read only"]
        run["Load and sort"]
    end
    subgraph publish ["Publish job: can write"]
        save["Save and build"]
    end
    tasks --> run
    data --> run
    libs --> run
    run -- "five result files" --> save
    save --> page["Repository<br>and page"]
    style outside fill:none,stroke:#888888,stroke-dasharray:4 4
    style check fill:none,stroke:#888888,stroke-dasharray:4 4
    style publish fill:none,stroke:#888888,stroke-dasharray:4 4
```

The line between the two jobs is the most important one. Only five result files
may cross it.

## Threats

### Open

None that we know of.

### Protected

| Threat | What stops it |
|---|---|
| A dataset brings its own code | Library versions older than 4 are refused. Newer ones do not run dataset code. |
| A dataset's settings point at files on the checking machine, or at internal addresses | The library refused local files in a test. Web addresses failed because the part that opens them (`requests` and `aiohttp`) is not installed. Pictures and sound are not opened. |
| A name or error runs as code on the page | All text is escaped, and the page allows only its own script |
| A token is stolen | The check job has no token that can write, and the loading process gets no Hugging Face or GitHub variables |
| Code that takes over the check job reaches the publish job | The jobs share no download cache. The publish job takes only five named files from the results and ignores the rest. |
| A task file uses a folder path as a dataset name | Only `name` or `owner/name` is accepted, and each load starts in an empty folder |
| One dataset hangs, crashes, or uses up the memory | Each one runs in its own process with a time limit and a memory limit |
| An error message contains a command for GitHub's job log | Every further line of a message gets a prefix, so GitHub does not see a command |
| A small task file grows enormously when it is saved | Oversized settings are skipped, and the Sunday refresh stops after 10 minutes |
| A link in `fixes.yml` is a script | Only `https://` links are accepted, and the page blocks scripts from elsewhere |
| The `main` branch is overwritten or deleted | A GitHub rule blocks both |
| Someone changes a workflow step we use | Every step is pinned to an exact version |
| A pull request runs harmful code | It runs without write access and without secrets |
| Published errors reveal the name of the person running the checker | Local folder names are removed |
| A temporary failure is published as "broken" | See [How it works](docs/how-it-works.md) |

### Accepted

| Threat | Why we accept it |
|---|---|
| Code that takes over the check job invents results | Limited by the 5% rule, by the public change log, and because anyone can repeat a test |
| The newest `datasets` release is harmful | Testing the newest version is the purpose. It runs only in the job that cannot write. |
| A dataset owner changes only their own row | It is their dataset |
| The owner of many datasets breaks more than 5% at once | The page waits for a person, as intended |
| Hugging Face or GitHub is taken over | We cannot defend against the services we run on |

## Assumptions

- The owner's GitHub account uses two-factor authentication. This was not checked.
- GitHub keeps jobs with different permissions apart.
- `datasets` keeps its promise not to run dataset code.
- `requests` and `aiohttp` stay uninstalled. With them, a dataset might make the checker open other web addresses.

## When to update this file

- A job gets a new permission, token, or secret.
- We read a new kind of file, or show new text from strangers.
- We add a way for visitors to send something in.
- Someone reports a security problem.
