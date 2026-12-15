#!/usr/bin/env python3
"""Build dist/capella-aql.skill (a zip of the skill folder) and check its SKILL.md.

Usage: python3 tools/package_skill.py [output-dir]    (default: dist)
Needs PyYAML for the frontmatter check (pip install pyyaml).
Leaves out evals/ and Python caches, like skill-creator's packager.
"""
import sys, zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "capella-aql"


def check_frontmatter():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    if not text.startswith("---"):
        sys.exit("SKILL.md: no frontmatter")
    meta = yaml.safe_load(text.split("---", 2)[1])
    if meta.get("name") != SKILL.name:
        sys.exit(f"SKILL.md: name {meta.get('name')!r} must be {SKILL.name!r}")
    desc = meta.get("description")
    if not isinstance(desc, str) or not desc.strip() or len(desc) > 1024:
        sys.exit("SKILL.md: description missing or longer than 1024 characters")


def included(path: Path) -> bool:
    rel = path.relative_to(SKILL)
    if rel.parts[0] == "evals" or "__pycache__" in rel.parts:
        return False
    return path.is_file() and path.suffix != ".pyc" and path.name != ".DS_Store"


def main():
    check_frontmatter()
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "dist")
    out.mkdir(parents=True, exist_ok=True)
    target = out / "capella-aql.skill"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(SKILL.rglob("*")):
            if included(p):
                z.write(p, Path(SKILL.name) / p.relative_to(SKILL))
    print(f"wrote {target} ({target.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
