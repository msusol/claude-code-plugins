"""Tests for ab-docker/fanout.py. Run from the repo root:  python3 -m unittest discover -s auto-mode/ab-docker/tests -p 'test_fanout.py' -v"""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fanout  # noqa: E402


def rec(minute, out, msg_id, model="claude-sonnet-4-9", tools=0, side=False):
    return {"type": "assistant", "isSidechain": side, "requestId": "r" + msg_id,
            "timestamp": "2026-12-06T10:%02d:00.000Z" % minute,
            "message": {"id": msg_id, "model": model, "usage": {"input_tokens": 10, "output_tokens": out},
                        "content": [{"type": "tool_use"} for _ in range(tools)]}}


def write(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n")


class Fanout(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(); self.addCleanup(self._t.cleanup)
        self.runs = Path(self._t.name)

    def test_counts_peak_and_tokens(self):
        s = self.runs / "arm-a.session" / "proj"
        write(s / "s1.jsonl", [rec(0, 100, "m1", tools=2), rec(1, 100, "m1", tools=2), rec(9, 50, "m2")])  # m1 repeated: counts once
        for i, (a, b) in enumerate([(1, 5), (2, 6), (7, 8)]):                      # two overlap, one is alone
            write(s / "s1" / "subagents" / f"agent-{i}.jsonl", [rec(a, 40, f"s{i}a", side=True, tools=1), rec(b, 60, f"s{i}b", side=True)])
            (s / "s1" / "subagents" / f"agent-{i}.meta.json").write_text(json.dumps({"agentType": "worker" if i < 2 else "reviewer"}))
        logs = self.runs / "arm-a.reviews"; logs.mkdir()
        (logs / "steps.csv").write_text("start,end,type,round,model,commit,detail\n2026-12-06T10:00:00Z,2026-12-06T10:10:00Z,arm,0,m,abc,x\n")
        r = fanout.summarize(self.runs, "arm-a")
        self.assertEqual(r["subagents"], 3)
        self.assertEqual(r["peak_concurrency"], 2)
        self.assertEqual(r["by_type"], {"worker": 2, "reviewer": 1})
        self.assertEqual(r["tokens_out_main"], 150)          # 100 + 50, the repeated message counted once
        self.assertEqual(r["tokens_out_subagents"], 300)
        self.assertEqual(r["wall_seconds"], 600.0)
        self.assertEqual(r["out_tokens_per_wall_sec"], 0.75)
        self.assertEqual(r["tool_calls"], 2 + 3)

    def test_arm_without_subagents(self):
        write(self.runs / "arm-b.session" / "proj" / "s1.jsonl", [rec(0, 10, "m1")])
        r = fanout.summarize(self.runs, "arm-b")
        self.assertEqual((r["subagents"], r["peak_concurrency"]), (0, 0))
        self.assertIsNone(r["wall_seconds"])

    def test_missing_arm_and_cli(self):
        self.assertFalse(fanout.summarize(self.runs, "nope")["found"])
        out = subprocess.run([sys.executable, "-I", str(Path(fanout.__file__)), "--runs-dir", str(self.runs), "nope"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0)
        self.assertIn("no session logs", out.stdout)

    def test_sessions_folder_with_since(self):
        d = self.runs / "proj"
        write(d / "old.jsonl", [rec(0, 500, "o1")])                     # 10:00, before --since
        write(d / "new.jsonl", [rec(30, 70, "n1", tools=1)])             # 10:30
        write(d / "new" / "subagents" / "agent-a.jsonl", [rec(31, 20, "a1", side=True), rec(33, 20, "a2", side=True)])
        (d / "new" / "subagents" / "agent-a.meta.json").write_text(json.dumps({"agentType": "worker"}))
        write(d / "old" / "subagents" / "agent-b.jsonl", [rec(1, 99, "b1", side=True)])
        everything = fanout.summarize_dir(d, "proj")
        self.assertEqual((everything["sessions"], everything["subagents"], everything["tokens_out_main"]), (2, 2, 570))
        r = fanout.summarize_dir(d, "proj", since=fanout.ts("2026-12-06T10:15:00+00:00"))
        self.assertEqual((r["sessions"], r["subagents"]), (1, 1))
        self.assertEqual((r["tokens_out_main"], r["tokens_out_subagents"]), (70, 40))
        self.assertEqual(r["by_type"], {"worker": 1})
        self.assertIsNone(r["wall_seconds"])
        self.assertIsNone(r["commits"])

    def test_sessions_cli_and_argument_errors(self):
        write(self.runs / "p" / "s.jsonl", [rec(0, 5, "m1")])
        cli = [sys.executable, "-I", str(Path(fanout.__file__))]
        ok = subprocess.run(cli + ["--sessions", str(self.runs / "p"), "--since", "2026-12-06T09:00", "--json"], capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0)
        self.assertEqual(json.loads(ok.stdout)[0]["tokens_out_main"], 5)
        both = subprocess.run(cli + ["--sessions", str(self.runs), "--runs-dir", str(self.runs), "x"], capture_output=True, text=True)
        self.assertNotEqual(both.returncode, 0)
        bad = subprocess.run(cli + ["--sessions", str(self.runs), "--since", "yesterday"], capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)


if __name__ == "__main__":
    unittest.main()
