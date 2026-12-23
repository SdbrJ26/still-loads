# Security

## Report a problem

Please report security problems privately, not in a public issue:

1. Open the [Security page](https://github.com/SdbrJ26/still-loads/security) of this project.
2. Choose "Report a vulnerability".

Say what you found, how to repeat it, and what someone could do with it. One
person runs this project, so a reply can take a few days.

If a dataset has the wrong status, that is not a security problem. Use the
"Report a mistake" link in its row.

## What to look for

Still Loads reads names, settings, error messages, and data written by
strangers. These problems matter most:

- a dataset or task file that makes the checker run code
- a name or error message that runs as code on the web page
- a way to change the results or the page without permission
- private information in the published results

## How it is protected

- The checker uses no accounts, passwords, or tokens.
- It refuses versions of the `datasets` library older than 4, because those can
  run code that comes with a dataset.
- The job that reads other people's data cannot write to this repository. A
  separate job publishes the results, and takes only the files it expects.
- The page shows all names and errors as plain text, and allows only its own
  script.
- Folder names from the computer that ran the check are removed from errors.

AI wrote most of this code. Another AI reviewed it, including its security. No human
security expert has reviewed it.

The [threat model](THREAT_MODEL.md) lists what could go wrong and what stops it.

## Supported version

Only the newest version on the `main` branch gets fixes.
