"""build/preflight.py against throwaway git repos: python3 tests/preflight/test_preflight.py"""
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../build/preflight.py")
FB, PERM = "frameworks/base", "packages/modules/Permission"
INSTALLER = "packages/PackageInstaller/src/A.java"


class Preflight(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = tmp.name
        self.env = dict(os.environ, SRC=self.src, PROJECTS=f"{self.src}/projects", STATE=f"{self.src}/heads.json",
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
        with open(f"{self.src}/projects", "w") as f:
            f.write(f"declare -A PATHS=(\n    [frameworks_base]={FB}\n    # note\n    [p]={PERM}\n)\n")
        for p in (FB, PERM):
            os.makedirs(f"{self.src}/{p}")
            self.git(p, "init", "-q", "-b", "lineage")
            self.commit(p, "README", "x")
        self.assertEqual(self.run_it("record").returncode, 0)

    def git(self, project, *args):
        subprocess.run(["git", "-C", f"{self.src}/{project}", *args], check=True, env=self.env, capture_output=True)

    def commit(self, project, path, text):
        full = f"{self.src}/{project}/{path}"
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)
        self.git(project, "add", "-A")
        self.git(project, "commit", "-q", "-m", "c")

    def run_it(self, *args):
        return subprocess.run([sys.executable, "-I", SCRIPT, *args], env=self.env, capture_output=True, text=True)

    def plan(self):
        r = self.run_it("plan")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def test_nothing_changed(self):
        self.assertEqual(self.plan().stdout.strip(), "")

    def test_only_the_changed_module(self):
        self.commit(FB, INSTALLER, "class A {}")
        self.assertEqual([os.path.basename(t) for t in self.plan().stdout.split()], ["PackageInstaller.jar"])

    def test_two_projects(self):
        self.commit(FB, INSTALLER, "class A {}")
        self.commit(PERM, "PermissionController/src/B.kt", "class B")
        out = self.plan().stdout
        self.assertIn("PackageInstaller.jar", out)
        self.assertIn("kotlin/PermissionController-lib.jar", out)

    def test_api_check_only_for_an_api_change(self):
        self.commit(FB, "core/java/android/os/A.java", "class A {\n    private int a;\n}\n")
        out = self.plan().stdout
        self.assertIn("test-api-stubs-docs-non-updatable-stubs.srcjar", out)
        self.assertNotIn("check_current_api", out)
        # core/api/*.txt was forgotten: exactly what the check is for
        self.commit(FB, "core/java/android/os/A.java", "class A {\n    private int a;\n    /** @hide */\n    int b;\n}\n")
        self.assertEqual(self.plan().stdout.count("check_current_api"), 4)

    def test_uncovered_file_is_named(self):
        self.commit(FB, "cmds/am/Am.java", "class Am {}")
        r = self.plan()
        self.assertIn("no preflight target for frameworks/base/cmds/am/Am.java", r.stderr)
        self.assertEqual(r.stdout.strip(), "")

    def test_no_record_is_an_error(self):
        os.remove(self.env["STATE"])
        r = self.run_it("plan")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--since", r.stderr)


if __name__ == "__main__":
    unittest.main()
