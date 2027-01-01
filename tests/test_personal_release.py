"""Release negatives use synthetic receipts and never publish or access GitHub."""
import copy
import io
from urllib.error import HTTPError
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools.personal_release import (validate_receipts,intent,publish,sha,public_release_metadata,
    REQUIRED_LIFECYCLE,REQUIRED_UPGRADE)
from shiftme import __version__
from shiftme.updates import official_setup_name

class PersonalReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.setup=self.root/"ShiftMe-Setup.exe";self.setup.write_bytes(b"synthetic")
        self.source="a"*40;digest=sha(self.setup)
        dist={"status":"VERIFIED_EVIDENCE_ONLY_NOT_REDISTRIBUTION_CLEARANCE","notice_count":5,
              "native_summary":{"unresolved_imports":0,"ambiguous_imports":0}}
        self.build={"schema":"shiftme-setup-build-v1","source_commit":self.source,"version":__version__,
                    "official_asset_name":official_setup_name(__version__),"setup_sha256":digest,"distribution_integrity":dist}
        self.installed={"source_commit":self.source,"setup_sha256":digest,"checks":list(REQUIRED_LIFECYCLE),
                        "distribution_integrity":{"INSTALL":dist,"REINSTALL":dist},
                        "included_worlds":{"INSTALL":19,"REINSTALL":19},
                        "included_world_selection":{"included_collections":19,"originals_verified":6,
                            "settings_preserved":True,"browser_read_only":True,"browser_screenshot":{"candidate_artifact_sha256":digest},"screenshot":{"candidate_artifact_sha256":digest}}}
        self.wizard={"setup_sha256":digest,"results":[]}
        for language in ("english","spanish"):
            self.wizard["results"].extend([{"language":language,**dict.fromkeys(("full_text_match","decline_blocked","accept_enables_next","cancel_no_copy"),True)},
                                          {"language":language,**dict.fromkeys(("interactive_install","installed_launch","desktop_shortcut_verified","start_menu_shortcut_verified","taskbar_help_absent","taskbar_guide_absent","taskbar_instructions_did_not_open","uninstall"),True)}])
        self.upgrade={"candidate":self.source,"new_setup_sha256":digest,"new_version":__version__,"checks":list(REQUIRED_UPGRADE)}
        self.visual={"source_commit":self.source,"artifact_sha256":{"desktop":digest},
                     "splash_capture":"missed-fast-startup",
                     "screenshots":[{"surface":s,"viewport":v,"candidate_artifact_sha256":digest,
                                     "path":s+"-"+v+".png","sha256":"b"*64} for s in ("home","about","schedule","library") for v in ("compact","wide")]}
    def verify(self):
        return validate_receipts(self.source,self.setup,self.build,self.installed,self.wizard,self.upgrade,self.visual)
    def test_unsigned_personal_channel_preserves_all_runtime_and_notice_gates(self):
        self.assertEqual(self.verify(),sha(self.setup))
        self.assertFalse(intent()["automatic_unsigned_install"])
        self.assertTrue(intent()["retain_third_party_notices"])
    def test_real_startup_capture_extends_but_never_replaces_required_matrix(self):
        splash={"surface":"splash","viewport":"installed","candidate_artifact_sha256":sha(self.setup),
                "path":"splash-installed.png","sha256":"c"*64}
        self.visual["splash_capture"]="captured"
        self.visual["screenshots"].append(splash)
        self.assertEqual(self.verify(),sha(self.setup))
        valid=copy.deepcopy(self.visual)
        for label,change in (
            ("missing required",lambda v:v["screenshots"].pop(0)),
            ("missing observed splash",lambda v:v["screenshots"].pop()),
            ("duplicate splash",lambda v:v["screenshots"].append(copy.deepcopy(splash))),
            ("contradictory state",lambda v:v.update(splash_capture="missed-fast-startup")),
            ("missing observation",lambda v:v.pop("splash_capture")),
            ("wrong viewport",lambda v:v["screenshots"][-1].update(viewport="portable")),
            ("wrong digest",lambda v:v["screenshots"][-1].update(candidate_artifact_sha256="0"*64)),
            ("wrong filename",lambda v:v["screenshots"][-1].update(path="home-wide.png")),
            ("unexpected surface",lambda v:v["screenshots"].append({**splash,"surface":"other"})),
        ):
            self.visual=copy.deepcopy(valid);change(self.visual)
            with self.subTest(label=label),self.assertRaises(ValueError):self.verify()
        self.visual=copy.deepcopy(valid)

    def test_tampered_artifact_or_other_artifact_receipts_cannot_publish(self):
        for record,key in ((self.build,"setup_sha256"),(self.installed,"setup_sha256"),(self.wizard,"setup_sha256"),(self.upgrade,"new_setup_sha256")):
            old=record[key];record[key]="0"*64
            with self.subTest(record=key),self.assertRaises(ValueError):self.verify()
            record[key]=old
        self.setup.write_bytes(b"changed")
        with self.assertRaises(ValueError):self.verify()
    def test_missing_notice_or_runtime_gate_blocked(self):
        for record,key,value in ((self.build["distribution_integrity"],"notice_count",0),
                                  (self.installed,"checks",[]),(self.upgrade,"checks",[]),
                                  (self.visual,"screenshots",self.visual["screenshots"][:-1])):
            old=record[key];record[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.verify()
            record[key]=old
    def test_missing_or_incomplete_bundled_worlds_block_publication(self):
        for row,key,value in ((self.installed["included_worlds"],"INSTALL",0),
                              (self.installed["included_worlds"],"REINSTALL",18),
                              (self.installed["included_world_selection"],"originals_verified",5),
                              (self.installed["included_world_selection"],"settings_preserved",False),
                              (self.installed["included_world_selection"],"browser_read_only",False),
                              (self.installed["included_world_selection"]["screenshot"],"candidate_artifact_sha256","x"*64)):
            old=row[key]; row[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): self.verify()
            row[key]=old
    def test_pr_or_local_invocation_cannot_publish(self):
        with patch.dict("os.environ",{"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"pull_request","GITHUB_REF":"refs/pull/1/merge",
                                    "GITHUB_REPOSITORY":"michels-lab/ShiftMe","GITHUB_SHA":self.source},clear=True), \
             patch("tools.personal_release.api",side_effect=AssertionError("network")):
            with self.assertRaisesRegex(ValueError,"Main push only"):
                publish(self.source,"b"*40,self.root)
    def test_intent_must_preserve_notice_and_unsigned_automation_safety(self):
        original=intent();path=self.root/"intent.json"
        for key,value in (("retain_third_party_notices",False),("automatic_unsigned_install",True),
                          ("version","0.0.0"),("unsigned_personal_use",1)):
            path.write_text(json.dumps({**original,key:value}),encoding="utf-8")
            with self.subTest(key=key),self.assertRaises(ValueError):intent(path)

    def test_public_metadata_rate_limit_uses_authenticated_metadata_only(self):
        for status,headers in ((403,{"X-RateLimit-Remaining":"0"}),(429,{})):
            error=HTTPError("https://api.github.com",status,"rate limit",headers,None)
            with self.subTest(status=status),patch("tools.personal_release.urlopen",side_effect=error), \
                 patch("tools.personal_release.api",return_value={"draft":False}) as authenticated:
                self.assertEqual(public_release_metadata("v1.2.3"),{"draft":False})
                authenticated.assert_called_once_with("repos/michels-lab/ShiftMe/releases/tags/v1.2.3")

    def test_public_metadata_other_forbidden_response_fails_closed(self):
        error=HTTPError("https://api.github.com",403,"forbidden",{},None)
        with patch("tools.personal_release.urlopen",side_effect=error), \
             patch("tools.personal_release.api") as authenticated:
            with self.assertRaises(HTTPError):
                public_release_metadata("v1.2.3")
            authenticated.assert_not_called()

    def test_public_metadata_eventual_visibility(self):
        error=HTTPError("https://api.github.com",404,"not found",{},None)
        with patch("tools.personal_release.urlopen",side_effect=[error,io.BytesIO(b'{"draft":false}')]), \
             patch("tools.personal_release.time.sleep"),patch("tools.personal_release.api") as authenticated:
            self.assertEqual(public_release_metadata("v1.2.3"),{"draft":False})
            authenticated.assert_not_called()
