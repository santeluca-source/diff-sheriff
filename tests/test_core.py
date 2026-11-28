import unittest

from diff_sheriff.core import parse_diff, render_text


class ParseDiffTests(unittest.TestCase):
    def test_counts_lines_and_flags_sensitive_path(self):
        diff = """diff --git a/.env b/.env
--- a/.env
+++ b/.env
@@ -0,0 +1,2 @@
+TOKEN=redacted
+MODE=dev
"""
        report = parse_diff(diff)
        self.assertEqual((report.added, report.removed), (2, 0))
        self.assertEqual(report.files[0].risk, 45)

    def test_example_env_file_is_not_flagged_as_secret(self):
        report = parse_diff("""diff --git a/.env.example b/.env.example
--- a/.env.example
+++ b/.env.example
@@ -0,0 +1 @@
+TOKEN=replace-me
""")
        self.assertEqual(report.files[0].risk, 0)

    def test_dependency_manifest_and_lockfile_have_distinct_scores(self):
        report = parse_diff("""diff --git a/pyproject.toml b/pyproject.toml
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -1 +1 @@
-old
+new
diff --git a/uv.lock b/uv.lock
--- a/uv.lock
+++ b/uv.lock
@@ -1 +1 @@
-old
+new
""")
        self.assertEqual([item.risk for item in report.files], [5, 20])

    def test_terraform_file_is_flagged(self):
        report = parse_diff("""diff --git a/main.tf b/main.tf
--- a/main.tf
+++ b/main.tf
@@ -0,0 +1 @@
+resource \"thing\" {}
""")
        self.assertEqual(report.files[0].risk, 25)

    def test_lines_that_look_like_headers_are_counted(self):
        report = parse_diff("""diff --git a/q.sql b/q.sql
--- a/q.sql
+++ b/q.sql
@@ -2,2 +1,0 @@
--- comment
-++x
@@ -5,0 +4 @@
+++y
""")
        self.assertEqual((report.files[0].added, report.files[0].removed), (1, 2))

    def test_quoted_non_ascii_path_is_decoded(self):
        report = parse_diff('''diff --git "a/citt\\303\\240/n.txt" "b/citt\\303\\240/n.txt"
--- "a/citt\\303\\240/n.txt"
+++ "b/citt\\303\\240/n.txt"
@@ -1 +1 @@
-hi
+bye
''')
        self.assertEqual(report.files[0].path, "città/n.txt")

    def test_folder_named_b_and_rename_without_content(self):
        report = parse_diff("""diff --git a/my b/f.txt b/my b/g.txt
similarity index 100%
rename from my b/f.txt
rename to my b/g.txt
diff --git a/my b/x.bin b/my b/x.bin
index 1..2 100644
Binary files a/my b/x.bin and b/my b/x.bin differ
""")
        self.assertEqual([item.path for item in report.files], ["my b/g.txt", "my b/x.bin"])
        self.assertTrue(report.files[1].binary)

    def test_deleted_file_keeps_its_path(self):
        report = parse_diff("""diff --git a/old.py b/old.py
deleted file mode 100644
--- a/old.py
+++ /dev/null
@@ -1 +0,0 @@
-print(1)
""")
        self.assertEqual((report.files[0].path, report.files[0].removed), ("old.py", 1))

    def test_text_format_is_not_markdown(self):
        report = parse_diff("""diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -0,0 +1 @@
+x
""")
        text = render_text(report)
        self.assertNotIn("|", text)
        self.assertIn("a.py", text)


if __name__ == "__main__":
    unittest.main()
