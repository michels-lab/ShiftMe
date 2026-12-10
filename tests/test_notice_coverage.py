"""Actual distribution records drive included third-party notice bytes."""
import hashlib
import tempfile
import unittest
from pathlib import Path,PurePosixPath
from tools.notice_coverage import NoticeCollector,collect_candidates,component_name
from shiftme.legal import catalog,document_text
import json

class Dist:
    def __init__(self,root,name,version,records):
        self.root=root
        self.metadata={"Name":name}
        self.version=version
        self.files=[PurePosixPath(r) for r in records]
    def locate_file(self,rel):
        return self.root/Path(*rel.parts)

class NoticeCoverage(unittest.TestCase):
    def evidence(self):
        return ({"distribution_candidates":[{"name":"Pillow","version":"1"},{"name":"PyInstaller","version":"2"},
                {"name":"Example","version":"3"},{"name":"Missing","version":"4"}]},
                {"binaries":[{"exact_sources":[{"component":"Pillow 1"},{"component":"Native-extra 5"},
                    {"component":"CPython 3.12"}]}]})

    def test_coverage_union_exact_bytes_and_explicit_gaps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); bundle=root/"bundle"; bundle.mkdir()
            dest=bundle/"third-party-notices"; dest.mkdir()
            embedded,native=self.evidence()
            dists={}
            for name,version in (("Pillow","1"),("PyInstaller","2"),("Example","3"),("Missing","4"),("Native-extra","5")):
                directory=root/name
                record=f"{name}.dist-info/licenses/LICENSE.txt"
                dists[name]=Dist(directory,name,version,[record] if name!="Missing" else [])
                if name!="Missing":
                    file=directory/record; file.parent.mkdir(parents=True)
                    file.write_bytes((name+" original license").encode())
            collector=NoticeCollector(dest)
            coverage=collector.distributions(embedded,native,distribution=dists.__getitem__)
            by={r["name"]:r for r in coverage}
            self.assertEqual(set(by),{component_name(name) for name in dists})
            self.assertEqual(by["missing"]["status"],"missing")
            self.assertEqual(by["native-extra"]["evidence"],["exact-native-source-match"])
            self.assertEqual(len(by["Pillow"]["evidence"]),2)
            self.assertEqual(len(collector.notices),4)
            for row in collector.notices:
                raw=(dest/row["file"]).read_bytes()
                self.assertEqual(row["sha256"],hashlib.sha256(raw).hexdigest())
                self.assertEqual(raw,(by[row["component"]]["distribution_name"]+" original license").encode())
            (dest/"inventory.json").write_text(json.dumps({"notices":collector.notices,"distribution_notice_coverage":coverage}),encoding="utf-8")
            docs,status=catalog(bundle)
            self.assertEqual(len(docs),6)
            self.assertIn("1 componente",status)
            self.assertTrue(all(document_text(d).endswith("original license") for d in docs[2:]))
            by["example"]["notice_files"]=["missing/fake.txt"]
            (dest/"inventory.json").write_text(json.dumps({"notices":collector.notices,"distribution_notice_coverage":coverage}),encoding="utf-8")
            self.assertEqual(len(catalog(bundle)[0]),2)

    def test_install_paths_are_stable_across_metadata_casing(self):
        self.assertEqual(component_name("Pillow"),"Pillow")
        self.assertEqual(component_name("pillow"),"Pillow")
        self.assertEqual(component_name("PyInstaller"),"pyinstaller")
        self.assertEqual(component_name("PYINSTALLER"),"pyinstaller")
        self.assertEqual(component_name("Native_Extra"),component_name("native-extra"))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            names=("pillow","pyinstaller")
            dists={}
            for name in names:
                directory=root/name
                rel=f"{name}.dist-info/licenses/LICENSE.txt"
                dists[name]=Dist(directory,name,"1",[rel])
                p=directory/rel; p.parent.mkdir(parents=True); p.write_bytes(b"exact upstream")
            dest=root/"bundle"; dest.mkdir()
            collector=NoticeCollector(dest)
            coverage=collector.distributions(
                {"distribution_candidates":[{"name":name,"version":"1"} for name in names]},
                {"binaries":[]},distribution=dists.__getitem__)
            self.assertEqual({x["file"] for x in collector.notices},
                             {"Pillow/001-LICENSE.txt","pyinstaller/001-LICENSE.txt"})
            self.assertEqual({x["name"] for x in coverage},{"Pillow","pyinstaller"})

    def test_conflicting_version_and_required_absent_fail_closed(self):
        embedded,native=self.evidence()
        native["binaries"][0]["exact_sources"].append({"component":"Pillow 99"})
        with self.assertRaisesRegex(ValueError,"Conflicting"):
            collect_candidates(embedded,native)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            collector=NoticeCollector(root)
            embedded={"distribution_candidates":[{"name":"Pillow","version":"1"},{"name":"PyInstaller","version":"2"}]}
            with self.assertRaisesRegex(ValueError,"Required upstream"):
                collector.distributions(embedded,{"binaries":[]},
                    distribution=lambda n:Dist(root,n,"1" if n=="Pillow" else "2",[]))

    def test_duplicate_output_and_unsafe_name_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/"LICENSE.txt"; source.write_bytes(b"exact")
            collector=NoticeCollector(root)
            collector.save("Example",source,"LICENSE.txt")
            with self.assertRaises(ValueError): collector.save("Example",source,"license.TXT")
            with self.assertRaises(ValueError): collector.save("../bad",source,"LICENSE.txt")
