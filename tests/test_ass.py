"""Subtitle adapter and command line tests. Tests that render use a trusted local FFmpeg."""
from __future__ import annotations
from hashlib import sha256
import json
from pathlib import Path
import os
import shutil
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

base = Path(__file__).resolve().parent
sys.path.insert(0, str(base))
import cuelane as core
import cuelane_ass as adapter

FF = shutil.which("ffmpeg")
P = Path(FF) if FF else base / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
TWO = b"1\r\n00:00:00,000 --> 00:00:01,000\r\nAn open\r\nwindow\r\n\r\n2\r\n00:00:01,000 --> 00:00:02,500\r\nWater.\r\n"


def cfg(**update):
    result = dict(viewport=[640,360], tick_rate=600, fps=[24,1], font="Arial", font_size=32,
                  gap=8, switch_cost=6, insets=[8,8,8,8], tracks=[],
                  slots=[dict(id="bottom",at=[320,270],cost=0),dict(id="top",at=[320,75],cost=2)])
    return {**result,**update}


class Input(unittest.TestCase):
    def test_multiple_obstructions_one_track_once_ordered(self):
        job=dict(viewport=[100,100],tracks=[
            dict(id="second",keys=[[30,10,10,20,20],[40,10,10,20,20]]),
            dict(id="first",keys=[[0,10,10,20,20],[20,10,10,20,20],[40,10,10,20,20]])],
            cues=[dict(id="a",span=[0,40],options=[dict(id="left",rect=[12,12,12,12])])])
        report=core.plan(job,explain=True)
        self.assertEqual(report["code"],"NO_SPACE")
        self.assertEqual(report["rejected"][0]["tracks"],["first","second"])
        self.assertEqual(report["rejected"][0]["track_count"],2)
        self.assertEqual(report["rejected"][0]["track"],"first")

    def test_bom_crlf_two_lines_exact(self):
        rows=adapter.captions(b"\xef\xbb\xbf"+TWO)
        self.assertEqual(rows,[(0,100,r"An open\Nwindow"),(100,250,"Water.")])
        self.assertEqual(adapter.frame_spans([24000,1001], rows), [[0,24],[24,60]])
        self.assertEqual(adapter.stamp(3599999),"9:59:59.99")

    def test_reject_precision_index_markup_overlap(self):
        for bad in [TWO.replace(b",000",b",001",1),TWO.replace(b"01,000",b"01,010",1),
                    TWO.replace(b"Water.",br"{\pos(1,1)}word"), TWO.replace(b"Water.",br"\N"),
                    TWO.replace(b"Water.",b"<i>x</i>"), TWO.replace(b"Water.", b" "),
                    TWO.replace(b"Water.",b"word\0"), TWO.replace(b"2\r",b"3\r"),
                    TWO.replace(b"00:00:02,500",b"10:00:00,000")]:
            with self.subTest(data=bad):
                with self.assertRaises(core.Invalid): adapter.captions(bad)

    def test_frame_order_and_tick_grid(self):
        with self.assertRaisesRegex(core.Invalid,"NO_FRAME"):
            adapter.frame_spans([24,1],[(1,2,"Sample")])
        self.assertEqual(adapter.frame_spans([100,1],[(1,2,"Sample")]), [[1,2]])
        self.assertEqual(adapter.frame_spans([24,1],[(0,1,"Sample")]), [[0,1]])
        with self.assertRaisesRegex(core.Invalid,"TICK_PRECISION"):
            adapter.build(cfg(tick_rate=24),[(1,100,"a")],P)
        for grid in [[0,1],[1,0],[1,-1],[1001,1],[True,1]]:
            with self.assertRaises(core.Invalid): adapter.frame_spans(grid,[(0,100,"x")])

    def test_json_and_invalid_fields(self):
        for raw in [b'{"a":1,"a":2}',b'{"a":1.0}',b'NaN',b'Infinity',b"0"*(core.MAX_INPUT+1)]:
            with self.assertRaises(core.Invalid): core.parse(raw)
        for job in [cfg(font="foo,\nStyle: X"),cfg(slide=None),cfg(approved_fonts=[]),
                    cfg(approved_fonts="Arial"),cfg(slots=[]),cfg(cuts=[True]),cfg(typo=1),
                    cfg(slide={"from":"bottom","id":"top","limit":40,"cost":1}),
                    cfg(viewport=[8192,8192]), cfg(font_size=True)]:
            with self.assertRaises(core.Invalid):
                adapter.build(job,[(0,100,"a")],P)
        with self.assertRaisesRegex(core.Invalid,"DECODER_PATH"):
            adapter.build(cfg(),[(0,100,"a")],Path("ffmpeg"))

    def test_reject_font_change_and_drift(self):
        first=([[230,140,52,28]],["One"])
        for second,err in [(([[300,250,52,28]],["Two"]),"FONT_CHANGED"),
                           (([[425,250,52,28]],["One"]),"GLYPH_DRIFT")]:
            with patch.object(adapter,"measure",side_effect=[first,second]),patch.object(Path,"is_file",return_value=True):
                with self.assertRaisesRegex(core.Invalid,err):
                    adapter.build(cfg(),[(0,100,"a")],P)

    def test_core_io_and_bounds(self):
        job=dict(viewport=[600,320],tracks=[],cues=[dict(id="word",span=[0,10],
                 options=[dict(id="opt",rect=[10,10,190,20])])])
        self.assertTrue(core.plan(job)["ok"])
        for extra in [dict(cues=[]),dict(gap=True),dict(tracks=[dict(id="t",keys=[[0,0,0,1,1],[0,1,0,1,1]])]),
                      dict(cues=job["cues"]*2),dict(insets=[0,0,700,0])]:
            self.assertFalse(core.plan({**job,**extra})["ok"])
        self.assertEqual(core.slide(job,"none",10)["code"],"SLIDE_SLOT")
        self.assertEqual(core.slide(job,"opt",-1)["code"],"SLIDE_LIMIT")
        for request,args,ok in [(json.dumps(job).encode(),[],True),
                                (json.dumps(job).encode(),["--slide","opt","--limit","10"],True),
                                (json.dumps(job).encode(),["--slide","opt"],False),
                                (b'{"a":1,"a":2}',[],False),(b'{',[],False)]:
            proc=sp.run([sys.executable,"-I","-B",base/"cuelane.py","-",*args],
                        input=request,capture_output=True,timeout=20)
            self.assertEqual(proc.returncode,0 if ok else 2)
            self.assertEqual(json.loads(proc.stdout)["ok"],ok)


@unittest.skipUnless(FF,"Requires local FFmpeg with libass")
class Live(unittest.TestCase):
    def test_hidden_outer_letters_rejected(self):
        narrow=cfg(viewport=[320,180],tick_rate=100,font_size=36,slots=[dict(id="only",at=[160,90],cost=0)])
        text="W"+" "*38+"A"+" "*38+"Z"
        result,data=adapter.build(narrow,[(0,100,text)],P)
        self.assertEqual(result["code"],"NO_SPACE")
        self.assertIsNone(data)

    def test_font_fallback_pin_and_no_frames(self):
        value=cfg(font="GhostFontXYZUnknown",approved_fonts=["GhostFontXYZUnknown"])
        with self.assertRaisesRegex(core.Invalid,"FONT_MISMATCH"):
            adapter.build(value,[(0,100,"A")],P)
        other=cfg()
        del other["fps"]
        report,_=adapter.build(other,[(0,100,"A")],P)
        self.assertEqual(set(report["warnings"]),{"FRAME_GRID_UNCHECKED","FONT_NOT_PINNED"})

    def test_fallback_if_no_common_shift(self):
        c=cfg(slide={"from":"bottom","id":"fitted","limit":20,"cost":1},
              tracks=[dict(id="subject",keys=[[0,0,210,640,150],[1500,0,210,640,150]])])
        info,data=adapter.build(c,adapter.captions(TWO),P)
        self.assertTrue(info["ok"])
        self.assertTrue(data)
        self.assertEqual(info["slide"]["code"],"NO_COMMON_SHIFT")
        self.assertEqual([p["slot"] for p in info["placements"]],["top","top"])

    def test_roundtrip_unmodified_sources_identical_hash(self):
        with TemporaryDirectory() as d:
            srt,settings=Path(d,"台词.srt"),Path(d,"settings.json")
            srt.write_bytes(TWO)
            settings.write_text(json.dumps(cfg()),"utf8")
            def call(*args):
                cmd=[sys.executable,"-I","-B",base/"cuelane_ass.py",settings,srt,"--ffmpeg",P,*args]
                env=dict(os.environ,FFREPORT="file=not-expected.log:level=32")
                q=sp.run(cmd,cwd=d,env=env,capture_output=True,timeout=60)
                meta=json.loads(q.stdout)
                self.assertEqual(q.returncode,0 if meta["ok"] else 2)
                self.assertFalse(Path(d,"not-expected.log").exists())
                return meta
            dry=call("--explain")
            self.assertFalse(dry["saved"])
            self.assertIn("layout",dry)
            self.assertEqual(len(list(Path(d).iterdir())),2)
            out=Path(d,"带位置.ass")
            actual=call("--out",out)
            self.assertTrue(actual["saved"])
            self.assertEqual(dry["sha256"],actual["sha256"])
            self.assertEqual(call("--out",out)["code"],"OUTPUT_EXISTS")
            self.assertEqual(call("--out",srt)["code"],"OUTPUT_PATH")
            self.assertEqual(sha256(out.read_bytes()).hexdigest(),dry["sha256"])
            self.assertEqual(srt.read_bytes(),TWO)
            self.assertEqual(json.loads(settings.read_text("utf8")),cfg())
            self.assertIn(br"An open\Nwindow",out.read_bytes())
            self.assertEqual([r["frames"] for r in actual["placements"]],[[0,24],[24,60]])

    def test_failure_no_file_at_all(self):
        with TemporaryDirectory() as d:
            a,b,out=Path(d,"cfg"),Path(d,"words"),Path(d,"unsafe.ass")
            value=cfg(tracks=[dict(id="whole",keys=[[0,0,0,640,360],[1500,0,0,640,360]])])
            a.write_text(json.dumps(value),encoding="utf8")
            b.write_bytes(TWO)
            q=sp.run([sys.executable,"-I","-B",base/"cuelane_ass.py",a,b,"--ffmpeg",P,"--out",out],
                     cwd=d,capture_output=True,timeout=45)
            self.assertEqual(json.loads(q.stdout)["code"],"NO_SPACE")
            self.assertFalse(out.exists())


if __name__=="__main__":
    unittest.main()
