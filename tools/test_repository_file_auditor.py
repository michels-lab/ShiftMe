"""Synthetic tracked-tree regressions for the ShiftMe domain."""
import datetime as dt
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
import repository_file_auditor as audit

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.git("init","-q")
        self.git("config","user.name","Fixture")
        self.git("config","user.email","qa@example.invalid")
        (self.root/"docs").mkdir()
        (self.root/"README.md").write_text("[ok](docs/a.md) [bad](missing.md)")
        (self.root/"docs/a.md").write_text("Last reviewed: 2026-01-01")
        (self.root/"docs/duplicate.md").write_text("Last reviewed: 2026-01-01")
        (self.root/"shiftme").mkdir()
        (self.root/"shiftme/core.py").write_text("x=1")
        (self.root/"unknown.extless").write_text("x")
        self.git("add","-A")
        self.git("commit","-qm","fixture")
        self.policy={**audit.DEFAULT,"canonical_logs":["PROJECT_LOG.md"]}
    def git(self,*args):
        subprocess.run(["git","-C",str(self.root),*args],check=True)
    def scan(self):
        return audit.scan(self.root,self.policy,dt.date(2026,12,9))
    def test_scope_and_findings(self):
        r=self.scan()
        self.assertEqual(r["tracked_files_total"],5)
        codes={f["code"] for f in r["findings"]}
        self.assertTrue({"BROKEN_RELATIVE_LINK","DUPLICATE_DOC_CONTENT","MISSING_LOG","OLD_REVIEW_DATE","UNKNOWN_PURPOSE"}<=codes)
        self.assertFalse(r["deletion_approved"])
        self.assertFalse(r["untracked_audited"])
        self.assertEqual(audit.identify("shiftme/windows.py",{})[0],"source")
        self.assertEqual(audit.identify("tests/test_library_recovery.py",{})[0],"test")
        self.assertEqual(audit.identify("branding/horizon.bmp",{})[0],"asset")
        self.assertEqual(audit.identify("external/unknown",{})[0],"unknown")
    def test_no_untracked_or_private_paths_in_summary(self):
        a=self.scan()
        (self.root/"private_wallpaper.png").write_bytes(b"private")
        b=self.scan()
        self.assertEqual(a["inventory_fingerprint"],b["inventory_fingerprint"])
        audit.write_reports(self.root,b,self.policy)
        summary=(self.root/"reports/file-governance/SUMMARY.json").read_text()
        self.assertNotIn("private_wallpaper",summary)
        self.assertNotIn("README.md",summary)
        self.assertNotIn("findings",json.loads(summary))
    def test_log_idempotent(self):
        r=self.scan()
        audit.write_reports(self.root,r,self.policy)
        p=self.root/"docs/audits/FILE_GOVERNANCE_LOG.md"
        first=p.read_bytes()
        audit.write_reports(self.root,r,self.policy)
        self.assertEqual(p.read_bytes(),first)
    def test_relative_link_scope(self):
        self.assertFalse(audit.link_result("docs/a.md","../../outside",set())[0])
        self.assertIsNone(audit.link_result("README.md","https://example.org",set()))
    def test_publisher_bound_to_owner(self):
        repo=Path(__file__).resolve().parents[1]
        flow=(repo/".github/workflows/file-governance-audit.yml").read_text()
        self.assertIn("--expected-repository michels-lab/ShiftMe",flow)
        self.assertIn('test "$(git rev-parse HEAD)" = "$GITHUB_SHA"',flow)
        self.assertIn("file_steward_publish.py",flow)
        self.assertIn("reports/file-governance/**",flow)
if __name__=="__main__":
    unittest.main()
