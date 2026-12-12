#!/usr/bin/env python3
"""Validate .claude-plugin/marketplace.json against schemas/marketplace.schema.json, plus repo checks.

Usage:
    python3 scripts/validate-marketplace.py [MARKETPLACE_JSON]     # default .claude-plugin/marketplace.json

Checks:
  1. the file matches the schema (needs the `jsonschema` package: pip install jsonschema);
  2. plugin names are unique;
  3. every entry whose git-subdir `url` is this repo has <path>/.claude-plugin/plugin.json, and that
     file's `name` equals the entry's `name`;
  4. every plugin folder in the repo (a folder holding plugins/<name>/.claude-plugin/plugin.json) has an entry.

Reads local files only. Exit 0 = valid, 1 = problems found, 2 = cannot run.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "schemas" / "marketplace.schema.json"
THIS_REPO = "msusol/claude-code-plugins"


def main(argv):
    path = Path(argv[1]) if len(argv) > 1 else ROOT / ".claude-plugin" / "marketplace.json"
    try:
        import jsonschema
    except ImportError:
        print("validate-marketplace: the jsonschema package is missing (pip install jsonschema)", file=sys.stderr)
        return 2
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("validate-marketplace: cannot read input: %s" % e, file=sys.stderr)
        return 2

    problems = []
    validator = jsonschema.Draft7Validator(schema)
    for err in sorted(validator.iter_errors(data), key=lambda e: list(map(str, e.absolute_path))):
        where = "/".join(str(p) for p in err.absolute_path) or "(top level)"
        problems.append("schema: %s: %s" % (where, err.message[:200]))

    plugins = data.get("plugins", []) if isinstance(data, dict) else []
    seen = set()
    listed_paths = set()
    for i, p in enumerate(plugins):
        if not isinstance(p, dict):
            continue
        name = p.get("name")
        if name in seen:
            problems.append("plugins[%d]: duplicate plugin name %r" % (i, name))
        seen.add(name)
        src = p.get("source")
        if isinstance(src, dict) and src.get("source") == "git-subdir" and src.get("url") == THIS_REPO:
            sub = src.get("path", "")
            listed_paths.add(sub)
            manifest = ROOT / sub / ".claude-plugin" / "plugin.json"
            if not manifest.is_file():
                problems.append("plugins[%d] %r: %s/.claude-plugin/plugin.json does not exist" % (i, name, sub))
                continue
            try:
                mname = json.loads(manifest.read_text(encoding="utf-8")).get("name")
            except ValueError as e:
                problems.append("plugins[%d] %r: plugin.json is not valid JSON: %s" % (i, name, e))
                continue
            if mname != name:
                problems.append("plugins[%d]: entry name %r differs from %s name %r" % (i, name, manifest.relative_to(ROOT), mname))

    for manifest in sorted(ROOT.glob("*/plugins/*/.claude-plugin/plugin.json")):
        sub = str(manifest.parent.parent.relative_to(ROOT))
        if sub not in listed_paths:
            problems.append("%s has no marketplace entry" % sub)

    if problems:
        print("%s: %d problem(s)" % (path, len(problems)))
        for line in problems:
            print("  - " + line)
        return 1
    print("%s: valid (%d plugins)" % (path, len(plugins)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
