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
        out = subprocess.run([sys.executable, "-I", str(Path(fanout.__file__)), str(self.runs), "nope"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0)
        self.assertIn("no session logs", out.stdout)


if __name__ == "__main__":
    unittest.main()
