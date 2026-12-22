"""Candidate packaging is consistent across all real Windows build routes."""
import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock

from tools.windows_candidate_bundle import ROOT,run

class WindowsCandidateBundle(unittest.TestCase):
    def test_stage_order_and_fail_closed(self):
        runner=Mock()
        run(ROOT,runner=runner)
        commands=[call.args[0] for call in runner.call_args_list]
        self.assertEqual([c[2] for c in commands],["tools.build_product_icon","tools.personal_worlds_bundle","PyInstaller","tools.personal_worlds_bundle"])
        self.assertIn("build/personal-worlds;personal-worlds",commands[2])
        self.assertEqual(commands[-1][-2:],["--verify-bundle","dist/ShiftMe"])
        self.assertTrue(all(c.kwargs["check"] and c.kwargs["cwd"]==ROOT for c in runner.call_args_list))
        runner=Mock(side_effect=[None,subprocess.CalledProcessError(1,"bundle")])
        with self.assertRaises(subprocess.CalledProcessError): run(ROOT,runner=runner)
        self.assertEqual(runner.call_count,2)

    def test_current_builds_use_one_route_historical_build_does_not(self):
        for filename in ("windows-approved-setup.yml","windows-package-smoke.yml","windows-cross-version-upgrade.yml"):
            content=(ROOT/".github"/"workflows"/filename).read_text()
            self.assertEqual(content.count("python -m tools.windows_candidate_bundle"),1,filename)
            if filename=="windows-approved-setup.yml":
                before,after=content.split("Build exact historical baseline for this Setup upgrade")
                self.assertIn("python -m tools.windows_candidate_bundle",before)
                self.assertNotIn("tools.personal_worlds_bundle",after)

    def test_receipt_files_require_lf_even_on_windows(self):
        result=subprocess.check_output(["git","check-attr","eol","--",
             "artwork-source/personal-preview-selection.json",
             "artwork-source/test-world/revision/manifest.json"],cwd=ROOT,text=True)
        self.assertEqual([line.rsplit(": ",1)[-1] for line in result.splitlines()],["lf","lf"])

if __name__=="__main__": unittest.main()
