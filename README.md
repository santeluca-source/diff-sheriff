# Diff Sheriff 🛡️

[![CI](https://github.com/santeluca-source/diff-sheriff/actions/workflows/ci.yml/badge.svg)](https://github.com/santeluca-source/diff-sheriff/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/diff-sheriff.svg)](https://pypi.org/project/diff-sheriff/)
[![Python](https://img.shields.io/pypi/pyversions/diff-sheriff.svg)](https://pypi.org/project/diff-sheriff/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/santeluca-source/diff-sheriff/blob/main/LICENSE)

**Know where to look before you review the diff.**

Diff Sheriff is a tiny local CLI that summarizes your Git changes, points reviewers at files that deserve a closer look, and explains every risk hint. Your code stays on your machine. No API key, account, or runtime dependency.

![diff-sheriff run in a terminal: six changed files ranked by review risk](https://raw.githubusercontent.com/santeluca-source/diff-sheriff/main/docs/demo.svg)

Plain-text version of the same kind of report:

```text
$ diff-sheriff
Diff Sheriff: 4 files, +86 / -12 lines, risk 45/100

RISK  FILE             ADD  DEL  NOTES
  45  .env.production   +4   -0  Sensitive path: check for credentials or private keys
  20  uv.lock          +18   -7  Lockfile changed: review dependency updates
   0  README.md         +5   -0  —
   0  src/api.py       +59   -5  —

Risk is a review hint based on transparent heuristics, not a quality or security verdict.
```

## Install

Requires Python 3.10+ and Git. Install from PyPI with [pipx](https://pipx.pypa.io/):

```bash
pipx install diff-sheriff
```

Or with pip:

```bash
python -m pip install diff-sheriff
```

Or try it once without installing, with [uv](https://docs.astral.sh/uv/):

```bash
uvx diff-sheriff
```

## Use

```bash
diff-sheriff                              # unstaged working-tree diff
diff-sheriff --staged                     # staged changes
diff-sheriff --base origin/main           # committed changes since a ref
diff-sheriff --format json                # machine-readable output
diff-sheriff --format markdown            # paste into a PR description
diff-sheriff --fail-on 40                 # CI gate; exits 1 at or above score
```

`--base` compares committed changes since the ref and excludes uncommitted edits. The tool prints a note when it detects those edits. Staged changes are excluded from the default view and called out in a note.

## Develop

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## What the score means

The score is an explainable nudge, not an assessment of code quality. It is based on file paths and changed-line counts:

- Credential-looking filenames: **45 points** (`.env`, `.env.production`, `*.pem`, `id_rsa`, …; `.env.example`, `.env.sample` and `.env.template` are not flagged)
- CI, container, or infrastructure paths: **25 points**
- Dependency lockfiles: **20 points**
- Dependency manifests: **5 points**
- 500+ touched lines: **15 points**
- 100+ removed lines: **10 points**
- Larger diffs add a capped review-scope adjustment to the report score.

Signals can overlap. A high score means “take a closer look,” not “this change is unsafe.” No file contents are uploaded or sent anywhere. Diff Sheriff does not inspect source code for vulnerabilities, and filename heuristics can miss secrets or flag examples. Review the actual diff.

## Why this exists

Code review is easier when reviewers know where to start. Diff Sheriff gives a lightweight map of a change before the human review begins, while keeping the analysis local and the rules visible.

## Contributing

Issues and pull requests are welcome. Keep the tool small, offline, and explicit about why a file is flagged. Please include a short rationale for new heuristics and avoid rules that depend on a particular language or hosting service.

## License

MIT. See [LICENSE](LICENSE).
