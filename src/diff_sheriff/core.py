"""Git diff collection and explainable risk heuristics."""

from __future__ import annotations

import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class FileChange:
    path: str
    added: int = 0
    removed: int = 0
    binary: bool = False
    reasons: list[str] | None = None

    @property
    def risk(self) -> int:
        return min(100, sum(_reason_points(reason) for reason in (self.reasons or [])))

    def to_dict(self) -> dict:
        result = asdict(self)
        result["risk"] = self.risk
        return result


@dataclass
class Report:
    files: list[FileChange]
    warnings: list[str]
    base: str | None = None

    @property
    def added(self) -> int:
        return sum(item.added for item in self.files)

    @property
    def removed(self) -> int:
        return sum(item.removed for item in self.files)

    @property
    def score(self) -> int:
        if not self.files:
            return 0
        touched = self.added + self.removed
        scope_points = min(20, max(0, (touched - 100) // 100) + len(self.files) // 5)
        return min(100, max((item.risk for item in self.files), default=0) + scope_points)

    def to_dict(self) -> dict:
        return {
            "base": self.base,
            "summary": {"files": len(self.files), "added": self.added, "removed": self.removed, "risk": self.score},
            "files": [item.to_dict() for item in self.files],
            "warnings": self.warnings,
        }


def _reason_points(reason: str) -> int:
    if reason.startswith("Sensitive path"):
        return 45
    if reason.startswith("Lockfile"):
        return 20
    if reason.startswith("Dependency manifest"):
        return 5
    if reason.startswith("Large"):
        return 15
    if reason.startswith("Deletion"):
        return 10
    if reason.startswith("Infrastructure"):
        return 25
    return 5


def _risk_reasons(path: str, added: int, removed: int) -> list[str]:
    lower = path.lower().replace("\\", "/")
    name = Path(lower).name
    reasons: list[str] = []
    secret_names = ("id_rsa", "id_ed25519", "credentials", "secrets", "private.key")
    env_file = name == ".env" or (name.startswith(".env.") and not any(word in name for word in ("example", "sample", "template")))
    if env_file or any(token in name for token in secret_names) or name.endswith((".pem", ".p12", ".pfx")):
        reasons.append("Sensitive path: check for credentials or private keys")
    if name in {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "poetry.lock", "uv.lock", "pipfile.lock", "cargo.lock", "go.sum", "composer.lock"}:
        reasons.append("Lockfile changed: review dependency updates")
    elif name in {"package.json", "pyproject.toml", "requirements.txt", "cargo.toml", "go.mod", "gemfile", "composer.json"}:
        reasons.append("Dependency manifest changed")
    if lower.endswith(".tf") or any(part in lower for part in (".github/workflows/", "terraform", "dockerfile", "kubernetes", "k8s/")):
        reasons.append("Infrastructure or CI configuration changed")
    if added + removed >= 500:
        reasons.append(f"Large change: {added + removed} lines touched")
    if removed >= 100:
        reasons.append(f"Deletion-heavy change: {removed} lines removed")
    return reasons


def collect_diff(base: str | None = None, staged: bool = False) -> tuple[str, list[str]]:
    inside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True)
    if inside.returncode or inside.stdout.strip() != "true":
        raise RuntimeError("not a Git repository (run diff-sheriff inside a Git working tree)")
    # Pin options that user config could change: path quoting, prefixes, external diff tools.
    command = [
        "git", "-c", "core.quotePath=false", "diff", "--no-ext-diff", "--no-color",
        "--find-renames", "--unified=0", "--src-prefix=a/", "--dst-prefix=b/",
    ]
    if staged:
        command.append("--cached")
    if base:
        command.extend([f"{base}...HEAD", "--"])
    else:
        command.append("--")
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        # Keep the first line only: git can print its whole usage text on bad arguments.
        message = (result.stderr.strip().splitlines() or ["git diff failed"])[0]
        raise RuntimeError(message)
    warnings: list[str] = []
    if not base and not staged:
        staged_result = subprocess.run(["git", "diff", "--cached", "--quiet"], capture_output=True)
        if staged_result.returncode == 1:
            warnings.append("Staged changes are excluded. Use --staged to include them.")
    return result.stdout, warnings


_ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}


def _unquote(text: str) -> str:
    """Decode a Git C-style quoted path ("a/citt\\303\\240"); return plain text unchanged."""
    if not (len(text) >= 2 and text.startswith('"') and text.endswith('"')):
        return text
    raw = bytearray()
    body = text[1:-1]
    index = 0
    while index < len(body):
        char = body[index]
        if char == "\\" and index + 1 < len(body):
            octal = re.match(r"[0-7]{3}", body[index + 1:])
            if octal:
                raw.append(int(octal.group(0), 8))
                index += 4
                continue
            raw.append(_ESCAPES.get(body[index + 1], ord(body[index + 1])))
            index += 2
            continue
        raw.extend(char.encode("utf-8"))
        index += 1
    return raw.decode("utf-8", errors="replace")


def _strip_prefix(path: str, prefix: str) -> str:
    # Git appends a tab to ---/+++ names that contain spaces.
    path = _unquote(path.rstrip("\t"))
    return path[len(prefix):] if path.startswith(prefix) else path


def _path_from_git_line(rest: str) -> str:
    """Best-effort path from 'a/X b/Y' when no ---/+++ or rename header names the file."""
    if rest.startswith('"'):
        tokens = re.findall(r'"(?:[^"\\]|\\.)*"|\S+', rest)
        return _strip_prefix(tokens[-1], "b/") if tokens else rest
    # Same path on both sides (mode change, binary): "a/" + P + " b/" + P.
    size = (len(rest) - 5) // 2
    if size > 0 and rest[size + 2:size + 5] == " b/" and rest[2:size + 2] == rest[size + 5:]:
        return rest[size + 5:]
    head, sep, tail = rest.rpartition(" b/")
    return tail if sep else rest


def parse_diff(diff: str, warnings: list[str] | None = None, base: str | None = None) -> Report:
    files: list[FileChange] = []
    current: FileChange | None = None
    in_header = False
    old_path: str | None = None
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            current = FileChange(path=_path_from_git_line(line[len("diff --git "):]))
            files.append(current)
            in_header, old_path = True, None
        elif current is None:
            continue
        elif in_header:
            # Header lines come before the first hunk; content lines like "--- x" never reach here.
            if line.startswith("@@"):
                in_header = False
            elif line.startswith("rename to "):
                current.path = _unquote(line[len("rename to "):])
            elif line.startswith("--- "):
                old_path = None if line == "--- /dev/null" else _strip_prefix(line[4:], "a/")
            elif line.startswith("+++ "):
                if line == "+++ /dev/null":
                    if old_path:
                        current.path = old_path
                else:
                    current.path = _strip_prefix(line[4:], "b/")
            elif line.startswith(("Binary files ", "GIT binary patch")):
                current.binary = True
        elif line.startswith("@@"):
            continue
        elif line.startswith("+"):
            current.added += 1
        elif line.startswith("-"):
            current.removed += 1
    for item in files:
        item.reasons = _risk_reasons(item.path, item.added, item.removed)
    return Report(files=files, warnings=warnings or [], base=base)


def _notes(item: FileChange) -> str:
    notes = list(item.reasons or [])
    if item.binary:
        notes.append("binary file")
    return "; ".join(notes) or "—"


def render_text(report: Report) -> str:
    """Plain aligned table for terminals."""
    lines = [
        f"Diff Sheriff: {len(report.files)} files, +{report.added} / -{report.removed} lines, risk {report.score}/100",
    ]
    if not report.files:
        lines.append("No changes found.")
    else:
        rows = [(str(item.risk), item.path, f"+{item.added}", f"-{item.removed}", _notes(item))
                for item in sorted(report.files, key=lambda f: (-f.risk, f.path))]
        header = ("RISK", "FILE", "ADD", "DEL", "NOTES")
        widths = [max(len(row[col]) for row in [header, *rows]) for col in range(4)]
        lines.append("")
        for row in [header, *rows]:
            cells = [row[0].rjust(widths[0]), row[1].ljust(widths[1]), row[2].rjust(widths[2]), row[3].rjust(widths[3])]
            lines.append("  ".join(cells + [row[4]]).rstrip())
    if report.warnings:
        lines += [""] + [f"note: {warning}" for warning in report.warnings]
    lines += ["", "Risk is a review hint based on transparent heuristics, not a quality or security verdict."]
    return "\n".join(lines)


def render_markdown(report: Report) -> str:
    summary = f"{len(report.files)} files · +{report.added} / −{report.removed} lines · risk {report.score}/100"
    lines = ["# Diff Sheriff report", "", summary, ""]
    if not report.files:
        lines.append("No changes found.")
    else:
        lines += ["| Risk | File | + | − | Review notes |", "|---:|---|---:|---:|---|"]
        for item in sorted(report.files, key=lambda f: (-f.risk, f.path)):
            path = item.path.replace("|", "\\|")
            lines.append(f"| {item.risk} | `{path}` | {item.added} | {item.removed} | {_notes(item)} |")
    if report.warnings:
        lines += ["", "## Notes", ""] + [f"- {warning}" for warning in report.warnings]
    lines += ["", "Risk is a review hint based on transparent heuristics, not a quality or security verdict."]
    return "\n".join(lines)
