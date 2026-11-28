import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def git(cwd, *args):
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout.strip()


class CliIntegrationTests(unittest.TestCase):
    def test_staged_changes_json_and_ci_threshold(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            git(repo, "init")
            git(repo, "config", "user.email", "test@example.invalid")
            git(repo, "config", "user.name", "Diff Sheriff test")
            (repo / "app.py").write_text("print('hello')\n", encoding="utf-8")
            git(repo, "add", "app.py")
            git(repo, "commit", "-m", "initial")

            (repo / ".env").write_text("TOKEN=example-value\n", encoding="utf-8")
            git(repo, "add", ".env")
            env = os.environ.copy()
            env["PYTHONPATH"] = str(ROOT / "src")
            command = [sys.executable, "-m", "diff_sheriff.cli", "--staged", "--format", "json"]
            result = subprocess.run(command, cwd=repo, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["summary"]["files"], 1)
            self.assertEqual(report["files"][0]["path"], ".env")
            self.assertEqual(report["summary"]["risk"], 45)

            gated = subprocess.run(command + ["--fail-on", "40"], cwd=repo, env=env, capture_output=True, text=True)
            self.assertEqual(gated.returncode, 1)

            default = subprocess.run(
                [sys.executable, "-m", "diff_sheriff.cli", "--format", "json"],
                cwd=repo, env=env, capture_output=True, text=True,
            )
            self.assertEqual(default.returncode, 0, default.stderr)
            self.assertEqual(json.loads(default.stdout)["summary"]["files"], 0)
            self.assertTrue(json.loads(default.stdout)["warnings"])

    def test_base_compares_committed_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            git(repo, "init")
            git(repo, "config", "user.email", "test@example.invalid")
            git(repo, "config", "user.name", "Diff Sheriff test")
            (repo / "app.py").write_text("print('hello')\n", encoding="utf-8")
            git(repo, "add", "app.py")
            git(repo, "commit", "-m", "initial")
            base = git(repo, "rev-parse", "HEAD")
            (repo / "app.py").write_text("print('updated')\n", encoding="utf-8")
            git(repo, "commit", "-am", "update")

            env = os.environ.copy()
            env["PYTHONPATH"] = str(ROOT / "src")
            result = subprocess.run(
                [sys.executable, "-m", "diff_sheriff.cli", "--base", base, "--format", "json"],
                cwd=repo, env=env, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["summary"]["files"], 1)
            self.assertEqual(report["files"][0]["path"], "app.py")

    def test_outside_git_repository_gives_short_error(self):
        with tempfile.TemporaryDirectory() as directory:
            env = os.environ.copy()
            env["PYTHONPATH"] = str(ROOT / "src")
            env["GIT_CEILING_DIRECTORIES"] = str(Path(directory).parent)
            result = subprocess.run(
                [sys.executable, "-m", "diff_sheriff.cli"],
                cwd=directory, env=env, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("not a Git repository", result.stderr)
            self.assertLess(len(result.stderr.splitlines()), 3)


if __name__ == "__main__":
    unittest.main()
