import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError
from shiftme.updates import API,RELEASES,Release,parse_release,check_latest,auto_enabled,set_auto,verify_installer,MAX_JSON

def stable(tag="v0.3.0",**extra):
    return {"tag_name":tag,"html_url":RELEASES+"/tag/"+tag,"draft":False,"prerelease":False,"assets":[],**extra}

def asset(raw=b"fixture"):
    return {"name":"ShiftMe-Setup.exe","state":"uploaded","size":len(raw),
            "digest":"sha256:"+hashlib.sha256(raw).hexdigest(),
            "browser_download_url":RELEASES+"/download/v0.3.0/ShiftMe-Setup.exe"}

class Updates(unittest.TestCase):
    def test_versions_numeric_and_stable_origin(self):
        self.assertEqual(parse_release(stable("v0.10.0"),"0.9.0").state,"available")
        self.assertEqual(parse_release(stable("v0.2.0"),"0.2.0").state,"current")
        self.assertEqual(parse_release(stable("v0.1.0"),"0.2.0").state,"current")
        for x in (stable("v0.3.0-beta"),stable(draft=True),stable(prerelease=True),stable(html_url="https://example.com")):
            with self.assertRaises(ValueError): parse_release(x,"0.2.0")

    def test_metadata_fail_closed_without_sha_or_exact_origin(self):
        good=asset()
        r=parse_release(stable(assets=[good]),"0.2.0")
        self.assertEqual(r.asset_sha256,good["digest"][7:])
        for bad in ([good,good],[{**good,"digest":None}],[{**good,"size":True}],[{**good,"browser_download_url":"https://example.com/ShiftMe-Setup.exe"}]):
            self.assertIsNone(parse_release(stable(assets=bad),"0.2.0").asset_sha256)

    def test_public_check_bounded_and_no_false_current(self):
        def opener(req,timeout):
            self.assertEqual(req.full_url,API)
            self.assertIsNone(req.get_header("Authorization"))
            self.assertLessEqual(timeout,10)
            return io.BytesIO(json.dumps(stable()).encode())
        self.assertEqual(check_latest("0.2.0",open_url=opener).latest,"0.3.0")
        def absent(req,timeout):
            raise HTTPError(req.full_url,404,"missing",{},None)
        self.assertEqual(check_latest(open_url=absent).state,"unavailable")
        self.assertEqual(check_latest(open_url=lambda *a,**k:io.BytesIO(b"x"*(MAX_JSON+1))).state,"error")
        self.assertEqual(check_latest(open_url=lambda *a,**k:io.BytesIO(b'{"draft":false,"draft":true}')).state,"error")

    def test_consent_opt_in_and_bad_data_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertFalse(auto_enabled(root))
            set_auto(root,True); self.assertTrue(auto_enabled(root))
            set_auto(root,False); self.assertFalse(auto_enabled(root))
            (root/"updates-consent.json").write_text('{"schema":1,"automatic_checks":1}')
            self.assertFalse(auto_enabled(root))
            with self.assertRaises(ValueError): set_auto(root,1)

    def test_installer_requires_digest_and_independent_pinned_signer(self):
        raw=b"fixture"
        r=parse_release(stable(assets=[asset(raw)]),"0.2.0")
        pin="a"*64
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"ShiftMe-Setup.exe"; p.write_bytes(raw)
            with self.assertRaises(ValueError): verify_installer(p,r,signature=lambda p:pin,identity=lambda p:("ShiftMe","0.3.0.0"))
            with self.assertRaises(ValueError): verify_installer(p,r,signer_pin=pin,signature=lambda p:"b"*64,identity=lambda p:("ShiftMe","0.3.0.0"))
            self.assertEqual(verify_installer(p,r,signer_pin=pin,signature=lambda p:pin,identity=lambda p:("ShiftMe","0.3.0.0")),r.asset_sha256)
            p.write_bytes(b"tamper!")
            with self.assertRaises(ValueError): verify_installer(p,r,signer_pin=pin,signature=lambda p:pin,identity=lambda p:("ShiftMe","0.3.0.0"))
            p.write_bytes(raw)
            def mutate(path):
                path.write_bytes(b"tamper!")
                return pin
            with self.assertRaises(ValueError): verify_installer(p,r,signer_pin=pin,signature=mutate,identity=lambda p:("ShiftMe","0.3.0.0"))

    def test_signed_wrong_product_or_version_fails(self):
        r=parse_release(stable(assets=[asset()]),"0.2.0")
        pin="a"*64
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"ShiftMe-Setup.exe"; p.write_bytes(b"fixture")
            for identity in (("Other","0.3.0.0"),("ShiftMe","0.2.0.0"),("ShiftMe","0.3.0.1")):
                with self.assertRaisesRegex(ValueError,"product/version"):
                    verify_installer(p,r,signer_pin=pin,signature=lambda _:pin,identity=lambda _:identity)

    def test_encoded_powershell_preserves_literal_script(self):
        import base64
        from shiftme.updates import encoded_powershell
        command="$s=Get-AuthenticodeSignature -LiteralPath $env:SHIFTME_VERIFY_PATH; 'á'"
        self.assertEqual(base64.b64decode(encoded_powershell(command)).decode("utf-16le"),command)

    def test_signature_status_must_be_valid_even_with_matching_pin(self):
        from unittest.mock import patch
        from shiftme.updates import authenticode
        pin="a"*64
        for response in ({"status":"NotTrusted","pin":pin},{"status":"HashMismatch","pin":pin},{"status":"Valid","pin":None}):
            with patch("shiftme.updates.powershell_read",return_value=response):
                with self.assertRaises(ValueError): authenticode("unused")
        with patch("shiftme.updates.powershell_read",return_value={"status":"Valid","pin":pin}):
            self.assertEqual(authenticode("unused"),pin)
