"""Unit tests for the docs hub's counting and ordering.

Run from the plugin repo root:  python3 -m unittest discover -s docs-hub/tests -v

Covers the checklist counting rule (obsolete, dropped and deferred tasks are out of the count), plan order (inserted numbers sit between their
neighbours), the archived flag, the optional `plans:` and `tickets:` front matter of an investigation note, the hidden TODO and Tickets columns,
and the headline tile's math, which lives in the page template's JavaScript and is run under node.
"""
import datetime
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "docs-hub"
sys.path.insert(0, str(PLUGIN / "scripts"))
import build_hub as b  # noqa: E402


def write(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


TODO = """# TODO

## 0001 Alpha

Source plan: [0001-alpha.md](0001-alpha.md)

- [x] done task
- [ ] open task
- [x] ~~old idea~~ — obsolete: replaced by the new pipeline
- [ ] ~~moved task~~ — deferred to [plan 0003](0003-gamma.md)
- [x] ~~dropped task~~ — dropped for the client

## 00011 Beta

Source plan: [00011-beta.md](00011-beta.md)

- [x] one
- [ ] two

## 0003 Gamma

Source plan: [0003-gamma.md](0003-gamma.md)

- [ ] moved task, now here

## 0002 Delta archived but still has a section

Source plan: [archive/0002-delta.md](archive/0002-delta.md)

- [x] finished
- [x] finished too
"""


def make_docs(root):
    write(root, "plans/TODO.md", TODO)
    for name, title in (("0001-alpha", "Alpha"), ("00011-beta", "Beta"), ("0003-gamma", "Gamma")):
        write(root, "plans/%s.md" % name, "---\nstatus: active\ndate: 2026-11-07\n---\n\n# %s Implementation Plan\n\n- [ ] x\n" % title)
    write(root, "plans/archive/0002-delta.md", "---\nstatus: archived\ndate: 2026-11-07\n---\n\n# Delta Implementation Plan\n\n- [x] a\n- [x] b\n")
    # an archived plan with no TODO section: its own checklist is what counts (one done, one struck-through obsolete, one deferred, one open)
    write(root, "plans/archive/0004-epsilon.md",
          "---\nstatus: archived\ndate: 2026-11-07\n---\n\n# Epsilon Implementation Plan\n\n"
          "- [x] real\n- [x] ~~gone~~ — obsolete: nope\n- [ ] ~~later~~ — deferred to plan 0003\n- [ ] still open\n")
    for d in ("adr", "specs", "process", "investigate"):
        (Path(root) / d).mkdir(exist_ok=True)


class SkipKind(unittest.TestCase):
    def test_a_struck_task_with_a_keyword_after_it_is_skipped(self):
        self.assertEqual(b.skip_kind("~~Task~~ — obsolete: why"), "obsolete")
        self.assertEqual(b.skip_kind("~~Task~~ — deferred to [plan 0018](x.md)"), "deferred")
        self.assertEqual(b.skip_kind("~~Task~~ — dropped for the client"), "dropped")
        self.assertEqual(b.skip_kind("~~Task~~ - Obsolete"), "obsolete")                    # case and a plain hyphen

    def test_ordinary_tasks_are_not_skipped(self):
        self.assertEqual(b.skip_kind("plain task"), "")
        self.assertEqual(b.skip_kind("Done task _note: obsolete idea_"), "")                # the word without a strike-through
        self.assertEqual(b.skip_kind("~~struck only~~ no keyword"), "")                     # a strike-through without the keyword


class PlanOrder(unittest.TestCase):
    def test_inserted_numbers_sit_between_their_neighbours(self):
        ids = ["0002", "00012", "0001", "00011", "0010", "00013"]
        self.assertEqual(sorted(ids, key=b.plan_order), ["0001", "00011", "00012", "00013", "0002", "0010"])

    def test_unnumbered_plans_keep_their_order_after_the_numbered_ones(self):
        ids = ["zebra", "0002", "apple", "0001"]
        self.assertEqual(sorted(ids, key=b.plan_order), ["0001", "0002", "zebra", "apple"])


class Counting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        make_docs(cls.tmp)
        cls.data = b.collect(Path(cls.tmp))
        cls.rows = {p["id"]: p for p in cls.data["plans"]}
        cls.tasks = [w for w in cls.data["work"] if w["kind"] == "task"]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_plans_are_in_number_order(self):
        self.assertEqual([p["id"] for p in self.data["plans"]], ["0001", "00011", "0002", "0003", "0004"])

    def test_obsolete_dropped_and_deferred_tasks_are_left_out_of_a_plans_count(self):
        a = self.rows["0001"]                                    # 5 items: 1 done, 1 open, 3 struck (obsolete, deferred, dropped)
        self.assertEqual((a["done"], a["open"], a["total"]), (1, 1, 2))

    def test_a_deferred_task_is_counted_only_in_the_plan_it_moved_to(self):
        self.assertEqual(self.rows["0003"]["total"], 1)           # its own open task; the deferred copy in 0001 is not counted twice

    def test_struck_tasks_are_marked_skip_and_the_rest_are_not(self):
        marks = {t["text"][:12]: t.get("skip", "") for t in self.tasks if t["plan"] == "0001"}
        self.assertEqual(sorted(v for v in marks.values() if v), ["deferred", "dropped", "obsolete"])
        self.assertEqual(len([v for v in marks.values() if not v]), 2)

    def test_an_archived_plan_with_a_todo_section_has_its_tasks_flagged(self):
        flagged = [t for t in self.tasks if t["plan"] == "0002"]
        self.assertEqual(len(flagged), 2)
        self.assertTrue(all(t.get("archived") for t in flagged))
        self.assertFalse(any(t.get("archived") for t in self.tasks if t["plan"] != "0002"))

    def test_an_archived_plan_with_no_todo_section_counts_its_own_checklist_by_the_same_rule(self):
        e = self.rows["0004"]                                    # 4 items: 1 done, 1 open, 2 struck
        self.assertEqual((e["kind"], e["done"], e["open"], e["total"]), ("archived", 1, 1, 2))

    def test_every_plan_row_carries_its_file_path_so_an_archived_plan_can_be_linked(self):
        self.assertEqual(self.rows["0004"]["path"], "plans/archive/0004-epsilon.md")
        self.assertEqual(self.rows["0001"]["path"], "plans/0001-alpha.md")


SYNC_TODO = """# TODO

## 0001 Alpha

Source plan: [0001-alpha.md](0001-alpha.md)

- [x] one
- [x] two
- [ ] three

## 0002 Beta

Source plan: [0002-beta.md](0002-beta.md)

- [x] one
- [ ] ~~two~~ — deferred to [plan 0001](0001-alpha.md)

## Next steps

### 0001-alpha.md

1. Monday 2026-11-02: check the first run.
2. On or after 2026-11-09 raise the minimum to 1.
3. Decide the owner order (no date).
4. Ran 2026-11-02, check again 2026-11-12.
"""


def make_sync_docs(root, alpha_checks):
    write(root, "plans/TODO.md", SYNC_TODO)
    write(root, "plans/0001-alpha.md", "---\nstatus: active\ndate: 2026-11-08\n---\n\n# Alpha Implementation Plan\n\n" + alpha_checks)
    write(root, "plans/0002-beta.md", "---\nstatus: active\ndate: 2026-11-08\n---\n\n# Beta Implementation Plan\n\n- [x] one\n- [ ] ~~two~~ — deferred to plan 0001\n")
    for d in ("adr", "specs", "process", "investigate"):
        (Path(root) / d).mkdir(exist_ok=True)


class Sync(unittest.TestCase):
    """plans/TODO.md mirrors each plan file; the hub says where it does not."""

    def collect(self, alpha_checks, today=datetime.date(2026, 11, 8)):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        make_sync_docs(tmp, alpha_checks)
        data = b.collect(Path(tmp), today=today)
        return data, {p["id"]: p for p in data["plans"]}

    def test_a_section_that_matches_its_plan_file_has_no_drift(self):
        data, rows = self.collect("- [x] one\n- [x] two\n- [ ] three\n")
        self.assertEqual(rows["0001"]["drift"], "")
        self.assertEqual(rows["0002"]["drift"], "")             # obsolete, dropped and deferred tasks are left out of both counts
        self.assertEqual(data["sync"]["drift"], [])

    def test_a_section_that_lags_the_plan_file_is_flagged_with_both_counts(self):
        data, rows = self.collect("- [x] one\n- [x] two\n- [x] three\n")        # the plan file finished a task; TODO.md did not
        self.assertEqual(rows["0001"]["drift"], "plan file 3 of 3 done, TODO.md section 2 of 3")
        self.assertEqual(data["sync"]["drift"], ["0001"])

    def test_a_task_missing_from_the_section_is_flagged(self):
        _, rows = self.collect("- [x] one\n- [x] two\n- [ ] three\n- [ ] four\n")
        self.assertIn("2 of 4", rows["0001"]["drift"])

    def test_an_archived_plan_is_not_compared(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        write(tmp, "plans/TODO.md", "# TODO\n\n## 0002 Beta\n\n_Archived 2026-11-08_\n\n- [x] kept line\n")
        write(tmp, "plans/archive/0002-beta.md", "---\nstatus: archived\ndate: 2026-11-08\n---\n\n# Beta Implementation Plan\n\n- [x] a\n- [x] b\n- [x] c\n")
        for d in ("adr", "specs", "process", "investigate"):
            (Path(tmp) / d).mkdir(exist_ok=True)
        data = b.collect(Path(tmp), today=datetime.date(2026, 11, 8))
        self.assertEqual(data["sync"]["drift"], [])

    def test_a_next_step_whose_dates_have_all_passed_is_stale(self):
        data, _ = self.collect("- [x] one\n- [x] two\n- [ ] three\n")
        stale = data["sync"]["stale_steps"]
        self.assertEqual(len(stale), 1)
        self.assertTrue(stale[0].startswith("0001-alpha.md: Monday 2026-11-02"))

    def test_a_next_step_with_a_future_date_or_none_is_not_stale(self):
        data, _ = self.collect("- [x] one\n- [x] two\n- [ ] three\n")
        text = " ".join(data["sync"]["stale_steps"])
        self.assertNotIn("2026-11-09", text)                    # still ahead
        self.assertNotIn("owner order", text)                   # no date
        self.assertNotIn("check again 2026-11-12", text)        # the latest date it names is still ahead

    def test_the_same_steps_are_not_stale_before_their_date(self):
        data, _ = self.collect("- [x] one\n- [x] two\n- [ ] three\n", today=datetime.date(2026, 11, 1))
        self.assertEqual(data["sync"]["stale_steps"], [])


class InvestigationFrontMatter(unittest.TestCase):
    """A note names its plans and tickets in optional front matter; a plan that links the note counts too."""

    def collect(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        make_sync_docs(tmp, "- [x] one\n- [x] two\n- [ ] three\n\nSee [the linked note](../investigate/2026-11-01-linked.md).\n")
        write(tmp, "investigate/2026-11-01-linked.md", "# 2026-11-01 Linked note\n\n## 1. Something\n")
        write(tmp, "investigate/2026-11-02-fm.md", "---\nplans: [0002, 0099]\ntickets: [PROJ-12, PROJ-13]\n---\n\n# 2026-11-02 Front note\n\n## 1. Something\n")
        write(tmp, "investigate/2026-11-03-none.md", "# 2026-11-03 Bare note\n\n## 1. Something\n")
        data = b.collect(Path(tmp), today=datetime.date(2026, 11, 8))
        return data, {Path(i["path"]).stem: i for i in data["invs"]}

    def test_a_front_matter_list_is_read_with_or_without_brackets_and_quotes(self):
        self.assertEqual(b.fm_list("[0003, 0018]"), ["0003", "0018"])
        self.assertEqual(b.fm_list("0003"), ["0003"])
        self.assertEqual(b.fm_list("['0003', \"PROJ-1\"]"), ["0003", "PROJ-1"])
        self.assertEqual(b.fm_list(""), [])
        self.assertEqual(b.fm_list(None), [])

    def test_a_note_lists_the_plans_it_names_and_its_tickets(self):
        _, rows = self.collect()
        self.assertEqual(rows["2026-11-02-fm"]["plans"], "0002")
        self.assertEqual(rows["2026-11-02-fm"]["tickets"], "PROJ-12, PROJ-13")
        self.assertEqual(rows["2026-11-02-fm"]["title"], "Front note")               # the front matter is not the title

    def test_a_plan_that_links_a_note_still_counts_and_a_bare_note_has_no_plans(self):
        _, rows = self.collect()
        self.assertEqual(rows["2026-11-01-linked"]["plans"], "0001")
        self.assertEqual((rows["2026-11-03-none"]["plans"], rows["2026-11-03-none"]["tickets"]), ("", ""))

    def test_a_plan_id_that_matches_no_plan_is_left_out_and_reported(self):
        data, rows = self.collect()
        self.assertEqual(rows["2026-11-02-fm"]["bad_plans"], "0099")
        self.assertEqual(data["sync"]["unknown_note_plans"], ["2026-11-02-fm: 0099"])

    def test_a_note_named_by_a_plan_in_both_ways_lists_the_plan_once(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        make_sync_docs(tmp, "- [x] one\n- [x] two\n- [ ] three\n\n[n](../investigate/2026-11-01-both.md)\n")
        write(tmp, "investigate/2026-11-01-both.md", "---\nplans: [0001]\n---\n\n# 2026-11-01 Both\n")
        row = b.collect(Path(tmp), today=datetime.date(2026, 11, 8))["invs"][0]
        self.assertEqual(row["plans"], "0001")


@unittest.skipUnless(shutil.which("node"), "node is needed to run the page's column logic")
class InvestigationColumns(unittest.TestCase):
    """TODO item, Status and Tickets are drawn only when some note has a value for them."""

    @classmethod
    def setUpClass(cls):
        src = (PLUGIN / "assets" / "template.html").read_text(encoding="utf-8")
        m = re.search(r"(function invColumns\(\) \{.*?\n\})", src, re.S)
        assert m, "invColumns() not found in the template"
        cls.js = m.group(1)

    def columns(self, invs):
        prog = "const D = {invs: %s};\n%s\nconsole.log(JSON.stringify(invColumns()));" % (json.dumps(invs), self.js)
        return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True).stdout)

    def test_no_note_is_cited_and_none_has_a_ticket_so_both_columns_are_hidden(self):
        self.assertEqual(self.columns([{"todo_ref": "", "tickets": ""}, {"todo_ref": "", "tickets": ""}]), {"todo": False, "tickets": False})
        self.assertEqual(self.columns([]), {"todo": False, "tickets": False})

    def test_one_cited_note_shows_the_todo_columns_and_one_ticket_shows_the_tickets_column(self):
        self.assertEqual(self.columns([{"todo_ref": "0001-2", "tickets": ""}, {"todo_ref": "", "tickets": ""}]), {"todo": True, "tickets": False})
        self.assertEqual(self.columns([{"todo_ref": "", "tickets": "PROJ-1"}]), {"todo": False, "tickets": True})


@unittest.skipUnless(shutil.which("node"), "node is needed to run the page's tile math")
class TileMath(unittest.TestCase):
    """The headline tile is computed in the template's JavaScript; run that function on the real data."""

    @classmethod
    def setUpClass(cls):
        src = (PLUGIN / "assets" / "template.html").read_text(encoding="utf-8")
        m = re.search(r"(const live = .*?)\nfunction shortTitle", src, re.S)
        assert m, "totals() not found in the template"
        cls.js = m.group(1)

    def totals(self, work, plans, show_archived=False):
        prog = ("const st = {showArchived: %s}; const D = {work: %s, plans: %s, adrs: [], invs: []};\n%s\nconsole.log(JSON.stringify(totals()));"
                % ("true" if show_archived else "false", json.dumps(work), json.dumps(plans), self.js))
        out = subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    @staticmethod
    def task(plan, done, **kw):
        return dict({"kind": "task", "plan": plan, "done": done}, **kw)

    def test_the_headline_counts_active_tasks_only(self):
        work = [self.task("a", True), self.task("a", False), self.task("a", True, skip="obsolete"), self.task("a", False, skip="deferred"),
                self.task("z", True, archived=True)]
        t = self.totals(work, [])
        self.assertEqual((t["todo_done"], t["todo_total"]), (1, 2))
        self.assertAlmostEqual(t["pct_done"], 0.5)

    def test_the_second_line_adds_the_archived_plans_checklists(self):
        work = [self.task("a", True), self.task("a", False), self.task("a", False), self.task("a", False)]       # 1 of 4 active
        plans = [{"id": "z", "kind": "archived", "done": 3, "total": 4}]                                         # 3 of 4 archived
        t = self.totals(work, plans)
        self.assertAlmostEqual(t["pct_done"], 0.25)
        self.assertEqual(t["archived_n"], 1)
        self.assertAlmostEqual(t["pct_all"], 4 / 8)                                                              # (1 + 3) of (4 + 4)

    def test_the_second_line_equals_the_headline_when_nothing_is_archived(self):
        t = self.totals([self.task("a", True), self.task("a", False)], [])
        self.assertEqual(t["archived_n"], 0)
        self.assertAlmostEqual(t["pct_all"], t["pct_done"])

    def test_ticking_archived_does_not_change_the_totals(self):
        work = [self.task("a", True), self.task("a", False)]
        plans = [{"id": "z", "kind": "archived", "done": 3, "total": 4}]
        self.assertEqual(self.totals(work, plans, False)["pct_done"], self.totals(work, plans, True)["pct_done"])

    def test_no_division_by_zero_with_no_tasks(self):
        t = self.totals([], [])
        self.assertEqual((t["pct_done"], t["pct_all"]), (0, 0))


@unittest.skipUnless(shutil.which("node"), "node is needed to run the page's archived-plan message")
class ArchivedPlanMessage(unittest.TestCase):
    """Open work, one archived plan chosen: the plan's name links to the archived file, a plain click shows the plan rendered in place, and the path is not repeated."""

    @classmethod
    def setUpClass(cls):
        src = (PLUGIN / "assets" / "template.html").read_text(encoding="utf-8")
        m = re.search(r"(  tb\.replaceChildren\(\.\.\.rows\);\n  if \(!rows\.length\) \{.*?\n  \})\n\}\nfunction invColumns", src, re.S)
        assert m, "the empty state of Open work was not found in the template"
        cls.block = m.group(1)
        h = re.search(r"(// ---- archived plan: rendered in place ----.*?// ---- end archived plan ----)", src, re.S)
        assert h, "the archived-plan click handler was not found in the template"
        cls.handler = h.group(1)

    STUBS = """
function node(tag) {
  const n = {tag, children: [], className: '', title: '', textContent: '', attrs: {}, dataset: {}};
  Object.defineProperty(n, 'href', {get() { return n.attrs.href; }, set(v) { n.attrs.href = v; }});
  n.target = ''; n.rel = ''; n.colSpan = 0;
  n.append = (...xs) => xs.forEach((x) => n.children.push(x));
  n.appendChild = (x) => { n.children.push(x); return x; };
  n.replaceChildren = (...xs) => { n.children = xs; };
  return n;
}
"""

    def render(self, chosen, open_paths=()):
        """The rows the empty state puts in the table body, as plain data."""
        prog = self.STUBS + """
const document = {createElement: node};
const planLabel = (r) => r.id + ' ' + r.title, linkHref = (p) => '../' + p;
const noteRow = (path, cols) => ({note: path, cols});
const invOpen = new Set(%s), s = {plan: %s}, D = {plans: [%s]}, rows = [], tb = node('tbody');
function draw() {
%s
}
draw();
const view = (c) => typeof c === 'string' ? c : c.note ? {note: c.note, cols: c.cols} : c.tag === 'a' ? {link: c.textContent, href: c.href, plan: c.dataset.planNote, title: c.title} : {tag: c.tag, children: c.children.map(view)};
console.log(JSON.stringify(tb.children.map(view)));
""" % (json.dumps(list(open_paths)), json.dumps(chosen["id"]), json.dumps(chosen), self.block)
        return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True).stdout)

    def click(self, clicks):
        """Run the click handler on a sequence of clicks: [(modifier or '', protocol)]; returns the open set after each, and how often it redrew and prevented the default."""
        prog = self.STUBS + """
let handler; const document = {addEventListener: (t, f) => { if (t === 'click') handler = f; }};
const invOpen = new Set(); let draws = 0; const drawWorkRows = () => { draws++; };
const location = {protocol: 'http:'};
%s
const anchor = {dataset: {planNote: 'plans/archive/0022-x.md'}};
const out = [];
for (const [mod, protocol] of %s) {
  location.protocol = protocol; let prevented = false;
  handler({target: {closest: (sel) => sel === 'a[data-plan-note]' ? anchor : null}, metaKey: mod === 'meta', ctrlKey: mod === 'ctrl', shiftKey: false, preventDefault: () => { prevented = true; }});
  out.push({open: [...invOpen], prevented});
}
console.log(JSON.stringify({out, draws}));
""" % (self.handler, json.dumps(clicks))
        return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True).stdout)

    def test_the_plan_name_links_to_the_archived_file_and_the_path_is_not_repeated(self):
        out = self.render({"id": "0022", "title": "Tracing People by Name", "kind": "archived", "path": "plans/archive/0022-x.md"})
        (tr,) = out                                                         # closed: only the message row
        cell = tr["children"][0]["children"]
        self.assertEqual(cell[0], {"link": "0022 Tracing People by Name", "href": "../plans/archive/0022-x.md", "plan": "plans/archive/0022-x.md", "title": "Show the plan here"})
        self.assertEqual(cell[1:], [" is archived, so it has no open work."])      # no "Its checklist is in <path>"

    def test_once_clicked_the_plan_is_rendered_in_a_row_below_the_message(self):
        chosen = {"id": "0022", "title": "Tracing People by Name", "kind": "archived", "path": "plans/archive/0022-x.md"}
        out = self.render(chosen, open_paths=["plans/archive/0022-x.md"])
        self.assertEqual(len(out), 2)
        self.assertEqual(out[1], {"note": "plans/archive/0022-x.md", "cols": 3})

    def test_a_plan_with_no_path_is_plain_text_and_has_nothing_to_open(self):
        out = self.render({"id": "0022", "title": "Tracing People by Name", "kind": "archived"})
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["children"][0]["children"], ["0022 Tracing People by Name is archived, so it has no open work."])

    def test_a_plain_click_toggles_the_rendered_plan_and_a_modified_click_goes_to_the_raw_file(self):
        r = self.click([["", "http:"], ["", "http:"], ["ctrl", "http:"], ["meta", "http:"], ["", "file:"]])
        self.assertEqual([c["open"] for c in r["out"]], [["plans/archive/0022-x.md"], [], [], [], []])      # opened, closed, then untouched
        self.assertEqual([c["prevented"] for c in r["out"]], [True, True, False, False, False])
        self.assertEqual(r["draws"], 2)


class BoardLaneTests(unittest.TestCase):
    def test_lane_of(self):
        cases = [("parked", "plan", "parked"), ("Blocked", "plan", "blocked"), ("active", "plan", "progress"), ("", "plan", "progress"),
                 ("done", "plan", "done"), ("superseded", "plan", "done"), ("active", "archived", "done"), ("weird", "plan", "progress")]
        for status, kind, want in cases:
            self.assertEqual(b.lane_of(status, kind), want, (status, kind))

    def test_not_started(self):
        self.assertEqual(b.lane_of("active", "plan", 0, 5), "todo")
        self.assertEqual(b.lane_of("", "plan", 0, 5), "todo")
        self.assertEqual(b.lane_of("active", "plan", 1, 5), "progress")
        self.assertEqual(b.lane_of("active", "plan", 0, 0), "progress")      # no checklist: nothing to say it has not started
        self.assertEqual(b.lane_of("blocked", "plan", 0, 5), "blocked")
        self.assertEqual(b.lane_of("parked", "plan", 0, 5), "parked")
        self.assertEqual(b.lane_of("done", "plan", 0, 5), "done")

    def test_plan_rows_carry_lane(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "docs"
            write(root, "plans/0001-a.md", "---\nstatus: parked\ndate: 2026-01-01\n---\n# A\n\n- [ ] one\n")
            write(root, "plans/0002-b.md", "---\nstatus: blocked\ndate: 2026-01-01\n---\n# B\n\n- [x] one\n- [ ] two\n")
            write(root, "plans/0003-c.md", "# C\n\n- [x] one\n")
            write(root, "plans/archive/0004-d.md", "---\nstatus: archived\ndate: 2026-01-01\n---\n# D\n\n- [x] one\n")
            write(root, "plans/0005-e.md", "# E\n\n- [ ] one\n")
            write(root, "plans/0006-f.md", "# F\n\n- [x] one\n- [ ] two\n")
            lanes = {r["id"]: r["lane"] for r in b.collect(root)["plans"]}
            self.assertEqual(lanes, {"0001": "parked", "0002": "blocked", "0003": "done", "0004": "done", "0005": "todo", "0006": "progress"})



if __name__ == "__main__":
    unittest.main()
