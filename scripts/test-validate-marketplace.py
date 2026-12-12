#!/usr/bin/env python3
"""Tests for scripts/validate-marketplace.py. Usage: python3 -I scripts/test-validate-marketplace.py"""
import copy
import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("vm", HERE / "validate-marketplace.py")
vm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm)
REAL = json.loads((HERE.parent / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))


def run(data):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "marketplace.json"
        p.write_text(json.dumps(data), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = vm.main(["x", str(p)])
        return rc, out.getvalue() + err.getvalue()


def entry(**kw):
    e = {"name": "demo", "source": "./demo", "description": "d", "category": "development"}
    e.update(kw)
    return e


def market(*plugins):
    m = copy.deepcopy(REAL)
    m["plugins"] = list(plugins)
    return m


class SchemaTests(unittest.TestCase):
    def ok(self, data):
        rc, out = run(data)
        self.assertEqual(rc, 1 if "has no marketplace entry" in out else rc, out)  # repo plugins missing is fine here
        self.assertNotIn("schema:", out)

    def bad(self, data, text):
        rc, out = run(data)
        self.assertEqual(rc, 1, out)
        self.assertIn(text, out)

    def test_real_marketplace_is_valid(self):
        rc, out = run(REAL)
        self.assertEqual(rc, 0, out)

    def test_relative_path_source(self):
        self.ok(market(entry()))

    def test_relative_path_must_start_with_dot_slash(self):
        self.bad(market(entry(source="demo")), "schema:")

    def test_relative_path_refuses_parent_segments(self):
        self.bad(market(entry(source="./../x")), "schema:")

    def test_name_with_space_is_refused(self):
        self.bad(market(entry(name="my plugin")), "schema:")

    def test_missing_description_is_refused(self):
        e = entry(); del e["description"]
        self.bad(market(e), "description")

    def test_unknown_top_level_field_is_refused(self):
        m = market(entry()); m["colour"] = "red"
        self.bad(m, "colour")

    def test_missing_owner_name(self):
        m = market(entry()); m["owner"] = {}
        self.bad(m, "owner")

    def test_git_subdir_needs_path(self):
        self.bad(market(entry(source={"source": "git-subdir", "url": "a/b"})), "schema:")

    def test_git_subdir_path_refuses_parent_segments(self):
        self.bad(market(entry(source={"source": "git-subdir", "url": "a/b", "path": "../x"})), "schema:")

    def test_sha_must_be_40_hex(self):
        self.bad(market(entry(source={"source": "github", "repo": "a/b", "sha": "abc"})), "schema:")

    def test_github_source(self):
        self.ok(market(entry(source={"source": "github", "repo": "a/b", "ref": "main"})))

    def test_unknown_source_kind(self):
        self.bad(market(entry(source={"source": "ftp", "url": "x"})), "schema:")

    def test_headers_helper_needs_strict_false(self):
        self.bad(market(entry(headersHelper="x")), "schema:")

    def test_unknown_plugin_field_is_allowed(self):
        self.ok(market(entry(author={"name": "x"}, homepage="https://example.com")))


class RepoTests(unittest.TestCase):
    def test_duplicate_names(self):
        rc, out = run(market(entry(), entry()))
        self.assertEqual(rc, 1)
        self.assertIn("duplicate plugin name", out)

    def test_entry_without_manifest(self):
        src = {"source": "git-subdir", "url": vm.THIS_REPO, "path": "nope/plugins/nope", "ref": "main"}
        rc, out = run(market(entry(source=src)))
        self.assertEqual(rc, 1)
        self.assertIn("does not exist", out)

    def test_plugin_folder_without_entry(self):
        m = copy.deepcopy(REAL)
        m["plugins"] = m["plugins"][1:]
        rc, out = run(m)
        self.assertEqual(rc, 1)
        self.assertIn("has no marketplace entry", out)

    def test_entry_name_must_match_plugin_json(self):
        m = copy.deepcopy(REAL)
        m["plugins"][0]["name"] = "renamed"
        rc, out = run(m)
        self.assertEqual(rc, 1)
        self.assertIn("differs from", out)


if __name__ == "__main__":
    unittest.main()
