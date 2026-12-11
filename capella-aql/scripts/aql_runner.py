#!/usr/bin/env python3
"""Run and validate AQL queries on a Capella model, outside Capella.

Uses the real AQL engine Capella 7.0 / 7.1 ships (AQL 7.0.0, compiled from its
source) and Capella's own model code and Java helpers (compiled from the Capella
7.1.1 sources), so derived features are computed as in Capella. Every query is
first *validated* by AQL against the metamodel (unknown types and features are
reported even when evaluation silently returns an empty result), then
*evaluated* on the model.

Requirements: Java 11+ (javac), git, network access to github.com and
repo1.maven.org for the one-time setup.

Commands:
  setup                       fetch sources and jars, compile (once; cached)
  run --model FILE.capella [--self-id ID] [--pretty] EXPR... | -f FILE
                              evaluate expressions ('aql:' prefix optional);
                              self defaults to the model's root element
  info --model FILE.capella   loading statistics

Differences from Capella (see tools/aql-runner/README.md):
  - the 2 REC/RPL derived features of re::CatalogElement are not computed (reported);
  - Capella / Sirius Java services (diagram services) are not available;
  - allInstances() returns empty, as in the Capella Interpreter;
  - eInverse() sees the .capella file only (no diagram elements).

Cache: $CAPELLA_AQL_CACHE or ~/.cache/capella-aql
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
RUNNER_SRC = SKILL / "tools" / "aql-runner"
CACHE = Path(os.environ.get("CAPELLA_AQL_CACHE", Path.home() / ".cache" / "capella-aql"))

CAPELLA_REPO = "https://github.com/eclipse-capella/capella"
CAPELLA_TAG = "v7.1.1"  # metamodel identical to 7.0.x
# Capella's generated model code and Java helpers: derived features are computed by the same code
# as in Capella (capella-src-<tag>/<dir>/<subdir>)
CAPELLA_CODE = {  # plugin dir -> source folders compiled whole
    "core/plugins/org.polarsys.capella.core.data.gen": ["generated"],
    "common/plugins/org.polarsys.capella.common.data.core.gen": ["generated", "src"],
    "common/plugins/org.polarsys.capella.common.data.activity.gen": ["generated"],
    "common/plugins/org.polarsys.capella.common.data.behavior.gen": ["generated"],
    "common/plugins/org.polarsys.capella.common.re.gen": ["generated", "src"],
    "common/plugins/org.polarsys.capella.common.libraries.gen": ["generated", "src"],
    "core/plugins/org.polarsys.capella.core.data.helpers": ["src"],
    "common/plugins/org.polarsys.capella.common.data.helpers": ["src"],
    "common/plugins/org.polarsys.capella.common.model.helpers": ["src"],
}
CAPELLA_FILES = [  # single files or packages taken from other plugins
    "common/plugins/org.polarsys.capella.common.helpers/src/org/polarsys/capella/common/helpers/cache",
    "common/plugins/org.polarsys.capella.common.model/src/org/polarsys/capella/common/model/label",
    "common/plugins/org.polarsys.capella.common.model/src/org/polarsys/capella/common/bundle/FeatureHelper.java",
    "common/plugins/org.polarsys.capella.common.model/src/org/polarsys/capella/common/lib/IdGenerator.java",
    "legacy/plugins/org.polarsys.capella.common.mdsofa.common/src/org/polarsys/capella/common/mdsofa/common/constant/ICommonConstants.java",
    "legacy/plugins/org.polarsys.capella.common.mdsofa.common/src/org/polarsys/capella/common/mdsofa/common/helper/EcoreHelper.java",
]
CAPELLA_EXCLUDE = [  # Eclipse-platform glue, replaced by tools/aql-runner/capella-stubs or unused
    "org/polarsys/capella/common/model/helpers/internal/CapellaHelperAdapterFactory.java",
    "org/polarsys/capella/common/re/ReIdHandler.java",
    "org/polarsys/capella/common/libraries/LibraryIdHandler.java",
    "org/polarsys/kitalpha/emde/model/ExtensionValidationHelper.java",
    "org/polarsys/kitalpha/emde/xmi/Activator.java",
]
KITALPHA_REPO = "https://github.com/eclipse-kitalpha/kitalpha"
KITALPHA_TAG = "v7.0.1"  # the Kitalpha release in Capella 7.0 / 7.1's target platform
KITALPHA_CODE = {
    "emde/plugins/org.polarsys.kitalpha.emde.model": ["generated", "src"],
    "emde/plugins/org.polarsys.kitalpha.emde.xmi": ["src"],
}
ACCELEO_REPO = "https://github.com/eclipse-acceleo/acceleo"
ACCELEO_TAG = "3.7.15"  # AQL 7.0.0, the version in Capella's target platform
ACCELEO_DIRS = [
    "query/plugins/org.eclipse.acceleo.query",
    "query/plugins/org.eclipse.acceleo.annotations",
]
MAVEN = "https://repo1.maven.org/maven2"
JARS = [  # (group path, artifact, version)
    ("org/eclipse/emf", "org.eclipse.emf.common", "2.47.0"),
    ("org/eclipse/emf", "org.eclipse.emf.ecore", "2.44.0"),
    ("org/eclipse/emf", "org.eclipse.emf.ecore.xmi", "2.41.0"),
    ("org/antlr", "antlr4-runtime", "4.7.2"),  # must match the generated AQL parser
]


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, **kw)


def sparse_clone(repo: str, tag: str, dirs: list[str], dest: Path) -> None:
    if dest.exists():
        return
    log(f"cloning {repo} {tag} (sparse)…")
    tmp = dest.with_suffix(".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    run(["git", "-c", "advice.detachedHead=false", "clone", "-q", "--depth", "1", "--branch", tag, "--filter=blob:none", "--sparse", repo, str(tmp)],
        env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"})
    run(["git", "-C", str(tmp), "sparse-checkout", "set", *dirs])
    tmp.rename(dest)


def setup(force: bool = False) -> None:
    for tool in ("java", "javac", "git"):
        if shutil.which(tool) is None:
            sys.exit(f"{tool} not found: the AQL runner needs Java 11+ (JDK) and git")
    if force:
        shutil.rmtree(CACHE, ignore_errors=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    capella = CACHE / f"capella-src-{CAPELLA_TAG}"
    kitalpha = CACHE / f"kitalpha-{KITALPHA_TAG}"
    acceleo = CACHE / f"acceleo-{ACCELEO_TAG}"
    capella_dirs = sorted(set(CAPELLA_CODE) | {"/".join(f.split("/")[:3]) for f in CAPELLA_FILES})
    sparse_clone(CAPELLA_REPO, CAPELLA_TAG, capella_dirs, capella)
    sparse_clone(KITALPHA_REPO, KITALPHA_TAG, list(KITALPHA_CODE), kitalpha)
    sparse_clone(ACCELEO_REPO, ACCELEO_TAG, ACCELEO_DIRS, acceleo)

    lib = CACHE / "lib"
    lib.mkdir(exist_ok=True)
    for group, artifact, version in JARS:
        jar = lib / f"{artifact}-{version}.jar"
        if not jar.exists():
            log(f"downloading {jar.name}…")
            urllib.request.urlretrieve(f"{MAVEN}/{group}/{artifact}/{version}/{jar.name}", jar)

    capella_classes = CACHE / "capella-classes"
    if not (capella_classes / "org").exists():
        log("compiling the Capella model code and helpers…")
        sources = []
        for root, code in ((capella, CAPELLA_CODE), (kitalpha, KITALPHA_CODE)):
            for plugin, folders in code.items():
                for folder in folders:
                    sources += (root / plugin / folder).rglob("*.java")
        for f in CAPELLA_FILES:
            p = capella / f
            sources += p.rglob("*.java") if p.is_dir() else [p]
        sources += (RUNNER_SRC / "capella-stubs").rglob("*.java")
        sources = [str(p) for p in sources if not any(p.as_posix().endswith(x) for x in CAPELLA_EXCLUDE)]
        javac(sources, capella_classes, [lib / "*"])

    aql_classes = CACHE / "aql-classes"
    if not (aql_classes / "org").exists():
        log("compiling AQL 7.0.0…")
        sources = [str(p) for d in ("org.eclipse.acceleo.query/src", "org.eclipse.acceleo.query/src-gen",
                                    "org.eclipse.acceleo.annotations/src/main/java")
                   for p in (acceleo / "query" / "plugins" / d).rglob("*.java")]
        javac(sources, aql_classes, [lib / "*"])
    compile_runner()
    log(f"AQL runner ready in {CACHE}")


def javac(sources: list[str], out: Path, classpath: list[Path]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    argfile = out.parent / f"{out.name}-sources.txt"
    # forward slashes: javac reads backslashes inside quoted argfile entries as escapes (Windows)
    argfile.write_text("\n".join(f'"{Path(s).as_posix()}"' for s in sources), encoding="utf-8")
    proc = subprocess.run(["javac", "-nowarn", "-encoding", "UTF-8", "-d", str(out),
                           "-cp", os.pathsep.join(str(c) for c in classpath), f"@{argfile}"],
                          stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        sys.exit(f"javac failed:\n{proc.stderr}")


def compile_runner() -> None:
    """(Re)compile the runner when its sources are newer than the build."""
    out = CACHE / "runner-classes"
    sources = list((RUNNER_SRC / "src").rglob("*.java"))
    stamp = out / ".built"
    newest = max(p.stat().st_mtime for p in sources)
    if stamp.exists() and stamp.stat().st_mtime >= newest:
        return
    shutil.rmtree(out, ignore_errors=True)
    javac([str(p) for p in sources], out, [CACHE / "aql-classes", CACHE / "capella-classes", CACHE / "lib" / "*"])
    stamp.touch()


def ensure_ready() -> None:
    if not (CACHE / "aql-classes" / "org").exists() or not (CACHE / "capella-classes" / "org").exists():
        setup()
    else:
        compile_runner()


def java(args: list[str]) -> list[dict]:
    cp = os.pathsep.join(str(p) for p in (CACHE / "runner-classes", CACHE / "aql-classes", CACHE / "capella-classes",
                                          CACHE / "lib" / "*"))
    proc = subprocess.run(["java", "-cp", cp, "capella.aql.AqlRunner", "--capella-classes", str(CACHE / "capella-classes"),
                           *args],
                          capture_output=True, text=True, encoding="utf-8")
    if proc.returncode != 0:
        sys.exit(proc.stderr.strip() or f"runner failed ({proc.returncode})")
    return [json.loads(line) for line in proc.stdout.splitlines() if line.startswith("{")]


def check_model(model: str) -> None:
    p = Path(model)
    if not p.is_file():
        sys.exit(f"model file not found: {model}")
    if p.suffix != ".capella":
        sys.exit(f"expected a .capella file (the semantic model), got: {model}")


def run_expressions(model: str, args: list) -> list:
    """Run the runner on a model (setting it up first if needed); args as for the Java runner."""
    check_model(model)
    ensure_ready()
    return java(["--model", model, *args])


def pretty(r: dict) -> str:
    lines = [f"> {r['expression']}"]
    for k in ("syntaxErrors", "validation", "evaluationDiagnostics"):
        for m in r.get(k, []):
            lines.append(f"  [{k}] {m}")
    if "error" in r:
        lines.append(f"  [error] {r['error']}")
    res = r.get("result")
    if isinstance(res, list):
        lines.append(f"  = {r.get('type')} of {r.get('size')}:")
        lines += [f"    - {v}" for v in res[:50]]
        if len(res) > 50:
            lines.append(f"    … {len(res) - 50} more")
    else:
        lines.append(f"  = {json.dumps(res, ensure_ascii=False)}  ({r.get('type')})")
    if r.get("unsupportedDerivedFeatures"):
        lines.append(f"  ! not computable offline (result may be incomplete): {', '.join(r['unsupportedDerivedFeatures'])}")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("setup")
    p.add_argument("--force", action="store_true", help="delete the cache and start again")
    p = sp.add_parser("run")
    p.add_argument("--model", required=True)
    p.add_argument("--self-id", help="id of the element to use as self (default: model root)")
    p.add_argument("--pretty", action="store_true", help="human-readable output instead of JSON lines")
    p.add_argument("-f", "--file", help="file with one expression per line (# comments)")
    p.add_argument("expressions", nargs="*")
    p = sp.add_parser("info")
    p.add_argument("--model", required=True)
    a = ap.parse_args()

    if a.cmd == "setup":
        setup(a.force)
        return
    check_model(a.model)
    ensure_ready()
    if a.cmd == "info":
        print(json.dumps(java(["--model", a.model, "--stats"])[0], indent=1, ensure_ascii=False))
        return
    args = ["--model", a.model]
    if a.self_id:
        args += ["--self-id", a.self_id]
    if a.file:
        args += ["-f", a.file]
    args += a.expressions
    if not a.file and not a.expressions:
        sys.exit("give expressions or -f FILE")
    for r in java(args):
        print(pretty(r) if a.pretty else json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
