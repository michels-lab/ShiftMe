"""Anonymous bounded release download; no real network or executable launch."""
from email.message import Message
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError
from shiftme.update_download import download_candidate,allowed_redirect,release_url
from shiftme.updates import Release,RELEASES

RAW=b"fixture installer"
CDN="https://release-assets.githubusercontent.com/assets/fixture?signature=private"
RELEASE=Release("available","0.3.0",RELEASES+"/tag/v0.3.0","ShiftMe-Setup-v0.3.0.exe",hashlib.sha256(RAW).hexdigest(),len(RAW))


def headers(**values):
    h=Message()
    for key,value in values.items():
        h[key.replace("_","-")]=value
    return h


class Response(io.BytesIO):
    status=200
    def __init__(self,raw=RAW,url=CDN,meta=None):
        super().__init__(raw)
        self.url=url
        self.headers=meta if meta is not None else headers(Content_Length=str(len(raw)))
    def geturl(self):
        return self.url


class DownloadTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest=Path(tmp.name)/RELEASE.asset_name

    def test_invalid_official_metadata_never_opens_network_or_creates_file(self):
        from dataclasses import replace
        def forbidden(*args,**kwargs):
            self.fail("Unverified release reached network")
        for forged in (replace(RELEASE,page="https://evil.invalid/tag/v0.3.0"),
                       replace(RELEASE,asset_name="ShiftMe-Setup.exe"),
                       replace(RELEASE,asset_sha256="x"*64),
                       replace(RELEASE,latest="0.4.0")):
            with self.subTest(forged=forged),self.assertRaises(ValueError):
                download_candidate(self.dest,forged,open_url=forbidden)
            self.assertFalse(self.dest.exists())

    def test_exact_redirect_and_anonymous_stream(self):
        urls=[]; updates=[]
        def open_url(req,timeout):
            urls.append(req.full_url)
            self.assertEqual(req.get_method(),"GET")
            self.assertIsNone(req.get_header("Authorization"))
            self.assertIsNone(req.get_header("Cookie"))
            self.assertLessEqual(timeout,8)
            if len(urls)==1:
                raise HTTPError(req.full_url,302,"redirect",headers(Location=CDN),io.BytesIO())
            return Response()
        download_candidate(self.dest,RELEASE,lambda *args:updates.append(args),open_url=open_url)
        self.assertEqual(urls,[release_url(RELEASE),CDN])
        self.assertEqual(self.dest.read_bytes(),RAW)
        self.assertEqual(updates[-1][1:],(len(RAW),len(RAW)))

    def test_foreign_scheme_host_port_and_userinfo_are_refused(self):
        for url in ("http://release-assets.githubusercontent.com/a",
                    "https://release-assets.githubusercontent.com.evil.invalid/a",
                    "https://release-assets.githubusercontent.com:443/a",
                    "https://release-assets.githubusercontent.com@evil.invalid/a",
                    "https://evil.invalid/a","https://objects.githubusercontent.com/a#fragment",
                    "//objects.githubusercontent.com/a","https://objects.githubusercontent.com/a\n"):
            with self.subTest(url=url),self.assertRaises(ValueError):
                allowed_redirect(url)
        self.assertEqual(allowed_redirect("https://objects.githubusercontent.com/a?x=1"),
                         "https://objects.githubusercontent.com/a?x=1")

    def test_bad_redirect_not_followed_and_signed_url_not_disclosed(self):
        calls=[]
        def open_url(req,timeout):
            calls.append(req.full_url)
            raise HTTPError(req.full_url,302,"redirect",headers(Location="https://evil.invalid/?secret=123"),io.BytesIO())
        with self.assertRaises(ValueError) as error:
            download_candidate(self.dest,RELEASE,open_url=open_url)
        self.assertNotIn("secret",str(error.exception))
        self.assertEqual(calls,[release_url(RELEASE)])
        self.assertFalse(self.dest.exists())

    def test_redirect_loop_bounded(self):
        calls=[]
        def open_url(req,timeout):
            calls.append(req.full_url)
            raise HTTPError(req.full_url,302,"redirect",headers(Location=CDN),io.BytesIO())
        with self.assertRaises(ValueError):
            download_candidate(self.dest,RELEASE,open_url=open_url)
        self.assertEqual(len(calls),4)

    def test_truncated_oversized_corrupt_and_encoded_data_fail(self):
        for raw,meta in ((RAW[:-1],headers()),(RAW+b"x",headers()),
                         (b"x"*len(RAW),headers()),(RAW,headers(Content_Length="1")),
                         (RAW,headers(Content_Encoding="gzip"))):
            self.dest.unlink(missing_ok=True)
            with self.subTest(raw=raw,meta=meta),self.assertRaises(ValueError):
                download_candidate(self.dest,RELEASE,open_url=lambda req,timeout:Response(raw,req.full_url,meta))

    def test_cancellation_and_deadline(self):
        def cancel(*args):
            if args[1]:
                raise RuntimeError("cancel")
        with self.assertRaisesRegex(RuntimeError,"cancel"):
            download_candidate(self.dest,RELEASE,cancel,open_url=lambda req,timeout:Response(url=req.full_url))
        self.assertFalse(self.dest.exists())
        times=iter((0,0,0,301))
        with self.assertRaisesRegex(ValueError,"tiempo"):
            download_candidate(self.dest,RELEASE,open_url=lambda req,timeout:Response(url=req.full_url),clock=lambda:next(times))

    def test_response_cannot_silently_redirect(self):
        with self.assertRaises(ValueError):
            download_candidate(self.dest,RELEASE,open_url=lambda req,timeout:Response())
        self.assertFalse(self.dest.exists())


    def test_transport_read_error_does_not_disclose_cdn_credentials(self):
        from http.client import IncompleteRead
        class Broken(Response):
            def read1(self,n):
                raise IncompleteRead(b"fixture",10)
        with self.assertRaisesRegex(ValueError,"interrumpió"):
            download_candidate(self.dest,RELEASE,open_url=lambda req,timeout:Broken(url=req.full_url))

    def test_download_failure_removes_owned_partial_but_preserves_collision(self):
        for raw in (RAW[:-1],b"x"*len(RAW),RAW+b"x"):
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                download_candidate(self.dest,RELEASE,open_url=lambda req,timeout:Response(raw,req.full_url,headers()))
            self.assertFalse(self.dest.exists())
        self.dest.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            download_candidate(self.dest,RELEASE,open_url=lambda req,timeout:Response(url=req.full_url))
        self.assertEqual(self.dest.read_bytes(),b"existing")

    def test_download_rejects_ambiguous_http_framing(self):
        h=headers(Content_Length=str(len(RAW)),Transfer_Encoding="chunked")
        with self.assertRaises(ValueError):
            download_candidate(self.dest,RELEASE,open_url=lambda req,timeout:Response(url=req.full_url,meta=h))
        self.assertFalse(self.dest.exists())

    def test_late_eof_does_not_publish_candidate(self):
        from shiftme.update_download import MAX_SECONDS
        now=[0.]
        class SlowEOF(Response):
            def read1(self,n):
                data=super().read1(n)
                if not data: now[0]=MAX_SECONDS+1
                return data
        with self.assertRaisesRegex(ValueError,"tiempo"):
            download_candidate(self.dest,RELEASE,open_url=lambda req,timeout:SlowEOF(url=req.full_url),clock=lambda:now[0])
        self.assertFalse(self.dest.exists())
