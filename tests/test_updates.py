import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError
from email.message import Message
from http.client import IncompleteRead
from shiftme.updates import API,RELEASES,Release,parse_release,check_latest,auto_enabled,set_auto,verify_installer,MAX_JSON,MAX_INSTALLER,official_setup_name,release_asset_url

def stable(tag="v0.3.0",**extra):
    return {"tag_name":tag,"html_url":RELEASES+"/tag/"+tag,"draft":False,"prerelease":False,"assets":[],**extra}

def asset(raw=b"fixture"):
    return {"name":"ShiftMe-Setup-v0.3.0.exe","state":"uploaded","size":len(raw),
            "digest":"sha256:"+hashlib.sha256(raw).hexdigest(),
            "browser_download_url":RELEASES+"/download/v0.3.0/ShiftMe-Setup-v0.3.0.exe"}

class Response(io.BytesIO):
    status=200
    def __init__(self,raw,url=API,headers=None):
        super().__init__(raw)
        self.url=url
        self.headers=headers if headers is not None else Message()
    def geturl(self):
        return self.url

class Updates(unittest.TestCase):
    def test_versions_numeric_and_stable_origin(self):
        self.assertEqual(parse_release(stable("v0.10.0"),"0.9.0").state,"available")
        self.assertEqual(parse_release(stable("v0.2.0"),"0.2.0").state,"current")
        self.assertEqual(parse_release(stable("v0.1.0"),"0.2.0").state,"ahead")
        for x in (stable("v0.3.0-beta"),stable(draft=True),stable(prerelease=True),stable(html_url="https://example.com")):
            with self.assertRaises(ValueError): parse_release(x,"0.2.0")

    def test_metadata_fail_closed_without_sha_or_exact_origin(self):
        good=asset()
        r=parse_release(stable(assets=[good]),"0.2.0")
        self.assertEqual(r.asset_sha256,good["digest"][7:])
        for bad in ([good,good],[{**good,"digest":None}],[{**good,"size":True}],[{**good,"browser_download_url":"https://example.com/ShiftMe-Setup-v0.3.0.exe"}]):
            self.assertIsNone(parse_release(stable(assets=bad),"0.2.0").asset_sha256)


    def test_full_bundled_installer_size_is_supported_but_bounded(self):
        for size in (350*1024*1024,MAX_INSTALLER):
            row={**asset(),"size":size}
            release=parse_release(stable(assets=[row]),"0.2.0")
            self.assertEqual(release.asset_size,size)
            self.assertEqual(release_asset_url(release),row["browser_download_url"])
        for size in (0,MAX_INSTALLER+1,True):
            release=parse_release(stable(assets=[{**asset(),"size":size}]),"0.2.0")
            self.assertIsNone(release.asset_name)
            with self.assertRaises(ValueError): release_asset_url(release)

    def test_versioned_official_name_is_single_contract(self):
        self.assertEqual(official_setup_name("v0.3.0"),"ShiftMe-Setup-v0.3.0.exe")
        self.assertEqual(official_setup_name("0.3.0"),"ShiftMe-Setup-v0.3.0.exe")
        for name in ("ShiftMe-Setup.exe","ShiftMe-Setup-0.3.0.exe","ShiftMe-Setup-v0.4.0.exe","ShiftMe-Portable-v0.3.0.exe"):
            with self.subTest(name=name):
                row={**asset(),"name":name,"browser_download_url":RELEASES+"/download/v0.3.0/"+name}
                self.assertIsNone(parse_release(stable(assets=[row]),"0.2.0").asset_name)
        row=asset()
        r=parse_release(stable(assets=[row]),"0.2.0")
        self.assertEqual(release_asset_url(r),row["browser_download_url"])
        for bad in ("0.03.0","0.3.0-beta","../0.3.0",None):
            with self.assertRaises(ValueError): official_setup_name(bad)

    def test_direct_verification_rejects_forged_metadata_before_signer(self):
        from dataclasses import replace
        r=parse_release(stable(assets=[asset()]),"0.2.0")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/r.asset_name
            p.write_bytes(b"fixture")
            def forbidden(_):
                self.fail("Invalid release contract reached signer")
            for forged in (replace(r,page="https://example.com/tag/v0.3.0"),
                           replace(r,page=RELEASES+"/tag/v0.4.0"),
                           replace(r,asset_name="ShiftMe-Setup.exe"),
                           replace(r,latest="v0.3.0"),
                           replace(r,asset_size=True)):
                with self.subTest(forged=forged),self.assertRaises(ValueError):
                    verify_installer(p,forged,signer_pin="a"*64,signature=forbidden)

    def test_public_check_bounded_and_no_false_current(self):
        def opener(req,timeout):
            self.assertEqual(req.full_url,API)
            self.assertIsNone(req.get_header("Authorization"))
            self.assertLessEqual(timeout,10)
            return Response(json.dumps(stable()).encode())
        self.assertEqual(check_latest("0.2.0",open_url=opener).latest,"0.3.0")
        def absent(req,timeout):
            raise HTTPError(req.full_url,404,"missing",{},None)
        self.assertEqual(check_latest(open_url=absent).state,"unavailable")
        self.assertEqual(check_latest(open_url=lambda *a,**k:Response(b"x"*(MAX_JSON+1))).state,"error")
        self.assertEqual(check_latest(open_url=lambda *a,**k:Response(b'{"draft":false,"draft":true}')).state,"error")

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
            p=Path(tmp)/"ShiftMe-Setup-v0.3.0.exe"; p.write_bytes(raw)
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
            p=Path(tmp)/"ShiftMe-Setup-v0.3.0.exe"; p.write_bytes(b"fixture")
            for identity in (("Other","0.3.0.0"),("ShiftMe","0.2.0.0"),("ShiftMe","0.3.0.1")):
                with self.assertRaisesRegex(ValueError,"product/version"):
                    verify_installer(p,r,signer_pin=pin,signature=lambda _:pin,identity=lambda _:identity)

    def test_native_signature_failure_never_launches_or_uses_identity(self):
        r=parse_release(stable(assets=[asset()]),"0.2.0")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"ShiftMe-Setup-v0.3.0.exe"; p.write_bytes(b"fixture")
            def rejected(_):
                raise ValueError("Windows Authenticode trust failed")
            def forbidden(_):
                self.fail("Untrusted PE identity was read")
            with self.assertRaisesRegex(ValueError,"trust failed"):
                verify_installer(p,r,signer_pin="a"*64,signature=rejected,identity=forbidden)

    def test_inno_fixed_width_product_padding_only(self):
        from shiftme.windows_signature import product_name
        self.assertEqual(product_name("ShiftMe"+" "*53+"\x00"),"ShiftMe")
        for value in (" ShiftMe","ShiftMe\t","ShiftMeX ","shiftme ","ShiftMe\u00a0"):
            self.assertNotEqual(product_name(value),"ShiftMe")
        with self.assertRaises(ValueError): product_name("ShiftMe\x00Other")

    def test_discovery_rejects_redirect_framing_and_truncation(self):
        raw=json.dumps(stable()).encode()
        for fields in ({"Content-Length":["2"]}, {"Content-Length":[str(len(raw)+1)]},
                       {"Content-Length":[str(len(raw)),str(len(raw))]},
                       {"Content-Encoding":["gzip"]}, {"Content-Length":[str(len(raw))],"Transfer-Encoding":["chunked"]}):
            h=Message()
            for key,values in fields.items():
                for value in values: h[key]=value
            with self.subTest(fields=fields):
                self.assertEqual(check_latest(open_url=lambda *a,**k:Response(raw,headers=h)).state,"error")
        self.assertEqual(check_latest(open_url=lambda *a,**k:Response(raw,url="https://example.com")).state,"error")
        broken=Response(raw); broken.status=206
        self.assertEqual(check_latest(open_url=lambda *a,**k:broken).state,"error")
        class Truncated(Response):
            def read1(self,n):
                raise IncompleteRead(b"abc",10)
        self.assertEqual(check_latest(open_url=lambda *a,**k:Truncated(raw)).state,"error")

    def test_discovery_absolute_deadline_and_rate_limit(self):
        from shiftme.updates import CHECK_SECONDS
        clock=[0.]
        class Slow(Response):
            def read1(self,n):
                clock[0]=CHECK_SECONDS+1
                return super().read1(n)
        self.assertEqual(check_latest(open_url=lambda *a,**k:Slow(json.dumps(stable()).encode()),clock=lambda:clock[0]).state,"timeout")
        def limited(req,timeout):
            raise HTTPError(req.full_url,429,"limited",{},None)
        self.assertEqual(check_latest(open_url=limited).state,"rate_limited")

    def test_numeric_pe_product_and_file_versions_must_match(self):
        from shiftme.windows_signature import FixedInfo,fixed_version_identity
        info=FixedInfo(); info.signature=0xfeef04bd
        info.fileMS=info.productMS=3; info.fileLS=info.productLS=0
        self.assertEqual(fixed_version_identity(info),"0.3.0.0")
        info.productLS=1
        with self.assertRaisesRegex(ValueError,"Conflicting"):
            fixed_version_identity(info)
        info.productLS=0; info.signature=0
        with self.assertRaisesRegex(ValueError,"Invalid"):
            fixed_version_identity(info)
