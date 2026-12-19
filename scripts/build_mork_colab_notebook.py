#!/usr/bin/env python3
"""Generate a self-contained Google Colab setup & full-Hetionet benchmark notebook for MORK + PathMap."""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _md(cid: str, text: str) -> dict:
    return {"cell_type": "markdown", "id": cid, "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)}


def _code(cid: str, code: str) -> dict:
    return {
        "cell_type": "code",
        "id": cid,
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": code.strip("\n").splitlines(keepends=True),
    }


C1_HW = '''
import os
import shutil
from pathlib import Path

ram_gib = (os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")) / (1024 ** 3)
disk_gib = shutil.disk_usage("/content" if Path("/content").exists() else ".").free / (1024 ** 3)
cpuinfo = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace")
model = next((ln.split(":", 1)[1].strip() for ln in cpuinfo.splitlines() if ln.startswith("model name")), "unknown")
flags_line = next((ln.split(":", 1)[1] for ln in cpuinfo.splitlines() if ln.startswith("flags")), "")
flags = set(flags_line.split())

print(f"CPU Model : {model} ({os.cpu_count()} vCPUs)")
print(f"RAM       : {ram_gib:.2f} GiB")
print(f"Free Disk : {disk_gib:.2f} GiB")
for req in ("aes", "sse2", "avx2", "bmi2", "popcnt"):
    print(f"SIMD flag {req:6s}: {'YES' if req in flags else 'MISSING'}")
assert "aes" in flags and "sse2" in flags, "PathMap gxhash requires x86_64 AES-NI (+aes,+sse2)!"
'''

C2_RUST = '''
%%bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

for pkg_bin in cmake gcc make pkg-config curl git; do
  if ! command -v "$pkg_bin" >/dev/null 2>&1; then
    apt-get update -qq
    apt-get install -y -qq build-essential cmake pkg-config curl git
    break
  fi
done

if [ ! -x "$HOME/.cargo/bin/cargo" ]; then
  echo "Installing Rust nightly via rustup (minimal profile)..."
  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain nightly --profile minimal
else
  "$HOME/.cargo/bin/rustup" toolchain install nightly --profile minimal
  "$HOME/.cargo/bin/rustup" default nightly
fi

"$HOME/.cargo/bin/rustc" --version
"$HOME/.cargo/bin/cargo" --version
cmake --version | head -n 1
'''

C3_BUILD_MORK = '''
import os
import subprocess
import time
from pathlib import Path

WORK = Path("/content") if Path("/content").exists() else Path.cwd()
PATHMAP_DIR = WORK / "PathMap"
MORK_DIR = WORK / "MORK"

env = dict(os.environ)
cargo_bin = str(Path.home() / ".cargo" / "bin")
env["PATH"] = f"{cargo_bin}:{env.get('PATH', '')}"

# MORK/Cargo.toml expects PathMap as a sibling directory (`../PathMap/`)
if not PATHMAP_DIR.exists():
    subprocess.run(
        ["git", "clone", "--depth", "1", "https://github.com/Adam-Vandervorst/PathMap.git", str(PATHMAP_DIR)],
        check=True,
    )
if not MORK_DIR.exists():
    subprocess.run(
        ["git", "clone", "--depth", "1", "https://github.com/trueagi-io/MORK.git", str(MORK_DIR)],
        check=True,
    )

pm_sha = subprocess.check_output(["git", "-C", str(PATHMAP_DIR), "rev-parse", "--short", "HEAD"], text=True).strip()
mk_sha = subprocess.check_output(["git", "-C", str(MORK_DIR), "rev-parse", "--short", "HEAD"], text=True).strip()
print(f"Checked out PathMap@{pm_sha} and MORK@{mk_sha}")

t0 = time.time()
print("Building MORK release CLI (`cargo build --release -p mork`)...")
subprocess.run(["cargo", "build", "--release", "-p", "mork"], cwd=str(MORK_DIR), env=env, check=True)
print(f"Built MORK release binary in {time.time() - t0:.1f}s!")

mork_bin = MORK_DIR / "target" / "release" / "mork"
print(subprocess.check_output([str(mork_bin), "convert", "--help"], text=True))
'''

C4_EXPORT_FULL_HETIONET = '''
import bz2
import gc
import json
import re
import time
import urllib.request
from collections import Counter
from pathlib import Path

WORK = Path("/content") if Path("/content").exists() else Path.cwd()
DATA_DIR = WORK / "hetionet_mork"
DATA_DIR.mkdir(parents=True, exist_ok=True)
BZ2_PATH = DATA_DIR / "hetionet-v1.0.json.bz2"
HETIONET_URL = "https://github.com/hetio/hetionet/raw/main/hetnet/json/hetionet-v1.0.json.bz2"

if not BZ2_PATH.exists():
    print("Downloading official Hetionet v1.0 (13.8 MiB)...")
    urllib.request.urlretrieve(HETIONET_URL, BZ2_PATH)

KIND_PREFIX = {
    "Anatomy": "Anatomy", "Biological Process": "BioProcess", "Cellular Component": "CellComp",
    "Compound": "Compound", "Disease": "Disease", "Gene": "Gene", "Molecular Function": "MolFunc",
    "Pathway": "Pathway", "Pharmacologic Class": "PharmClass", "Side Effect": "SideEffect", "Symptom": "Symptom",
}
METAEDGE_MAP = {
    ("Compound", "Disease", "treats", "both"): ("Treats", False),
    ("Compound", "Disease", "palliates", "both"): ("Palliates", False),
    ("Disease", "Symptom", "presents", "both"): ("PresentsSymptom", False),
    ("Disease", "Anatomy", "localizes", "both"): ("LocalizesIn", False),
    ("Pharmacologic Class", "Compound", "includes", "both"): ("ClassIncludes", False),
    ("Compound", "Compound", "resembles", "both"): ("CompoundResembles", True),
    ("Disease", "Disease", "resembles", "both"): ("DiseaseResembles", True),
    ("Compound", "Side Effect", "causes", "both"): ("CausesSideEffect", False),
    ("Compound", "Gene", "binds", "both"): ("CompoundBindsGene", False),
    ("Compound", "Gene", "upregulates", "both"): ("CompoundUpregulatesGene", False),
    ("Compound", "Gene", "downregulates", "both"): ("CompoundDownregulatesGene", False),
    ("Disease", "Gene", "associates", "both"): ("DiseaseAssociatesGene", False),
    ("Disease", "Gene", "upregulates", "both"): ("DiseaseUpregulatesGene", False),
    ("Disease", "Gene", "downregulates", "both"): ("DiseaseDownregulatesGene", False),
    ("Gene", "Pathway", "participates", "both"): ("GeneInPathway", False),
    ("Gene", "Gene", "regulates", "forward"): ("GeneRegulatesGene", False),
    ("Gene", "Gene", "interacts", "both"): ("GeneInteractsGene", True),
    ("Gene", "Gene", "covaries", "both"): ("GeneCovariesGene", True),
    ("Gene", "Biological Process", "participates", "both"): ("GeneInBioProcess", False),
    ("Gene", "Molecular Function", "participates", "both"): ("GeneInMolFunc", False),
    ("Gene", "Cellular Component", "participates", "both"): ("GeneInCellComp", False),
    ("Anatomy", "Gene", "expresses", "both"): ("AnatomyExpressesGene", False),
    ("Anatomy", "Gene", "upregulates", "both"): ("AnatomyUpregulatesGene", False),
    ("Anatomy", "Gene", "downregulates", "both"): ("AnatomyDownregulatesGene", False),
}

def sym(kind: str, ident) -> str:
    clean = re.sub(r"[^A-Za-z0-9_]", "_", str(ident))
    return f"N_{KIND_PREFIX[kind]}_{clean}"

t0 = time.time()
with bz2.open(BZ2_PATH, "rt", encoding="utf-8") as f:
    raw = json.load(f)

metta_path = DATA_DIR / "hetionet_full_indexed.metta"
labels_path = DATA_DIR / "hetionet_full_labels.json"
labels = {}
max_sym_len = 0
atom_count = 0
rel_counts = Counter()

with metta_path.open("w", encoding="utf-8") as out:
    for n in raw["nodes"]:
        ns = sym(n["kind"], n["identifier"])
        kp = KIND_PREFIX[n["kind"]]
        labels[ns] = {"kind": kp, "name": n["name"]}
        max_sym_len = max(max_sym_len, len(ns), len(kp))
        out.write(f"(node-kind {kp} {ns})\\n")
        atom_count += 1

    for e in raw["edges"]:
        sk, sid = e["source_id"]
        tk, tid = e["target_id"]
        rel, is_sym = METAEDGE_MAP[(sk, tk, e["kind"], e["direction"])]
        u, v = sym(sk, sid), sym(tk, tid)
        max_sym_len = max(max_sym_len, len(rel), len(u), len(v))
        pairs = [(u, v), (v, u)] if is_sym and u != v else [(u, v)]
        for a, b in pairs:
            out.write(f"(edge-fwd {rel} {a} {b})\\n(edge-rev {rel} {b} {a})\\n")
            atom_count += 2
            rel_counts[rel] += 1

labels_path.write_text(json.dumps(labels) + "\\n", encoding="utf-8")
sz_mib = metta_path.stat().st_size / (1024 ** 2)
print(f"Exported FULL Hetionet v1.0 in {time.time() - t0:.1f}s:")
print(f"  Nodes          : {len(raw['nodes']):,} (side labels -> {labels_path.name})")
print(f"  Raw edges      : {len(raw['edges']):,} across {len(rel_counts)} relation types")
print(f"  Directed edges : {sum(rel_counts.values()):,}")
print(f"  Total atoms    : {atom_count:,} ({sz_mib:.2f} MiB in {metta_path.name})")
print(f"  Max symbol len : {max_sym_len} bytes (<= 63-byte inline MORK limit: {max_sym_len <= 63})")
assert max_sym_len <= 63, f"Symbol exceeded MORK 63-byte inline limit: {max_sym_len}"
del raw
gc.collect()
'''

C5_BENCH_FULL_HETIONET = '''
import json
import os
import resource
import subprocess
import time
from pathlib import Path

WORK = Path("/content") if Path("/content").exists() else Path.cwd()
MORK_BIN = WORK / "MORK" / "target" / "release" / "mork"
DATA_DIR = WORK / "hetionet_mork"
ACT_DIR = WORK / "mork_act"
ACT_DIR.mkdir(parents=True, exist_ok=True)

METTA_PATH = DATA_DIR / "hetionet_full_indexed.metta"
ACT_PATH = ACT_DIR / "hetionet_full.act"
LABELS = json.loads((DATA_DIR / "hetionet_full_labels.json").read_text(encoding="utf-8"))

def run_measured(cmd: list[str], env: dict[str, str]) -> tuple[float, float, str, str]:
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    _, status, rusage = os.wait4(proc.pid, 0)
    rc = os.waitstatus_to_exitcode(status)
    proc.returncode = rc
    out = proc.stdout.read() if proc.stdout else ""
    err = proc.stderr.read() if proc.stderr else ""
    if rc != 0:
        raise RuntimeError(f"Command failed (rc={rc}): {cmd}\\nSTDERR:\\n{err}\\nSTDOUT:\\n{out}")
    return time.time() - t0, rusage.ru_maxrss / 1024.0, out, err

env = dict(os.environ, MORK_ACT_PATH=str(ACT_DIR))

# 1. Streaming bounded-memory conversion of ALL 5.2M+ full-Hetionet atoms -> mmap'able .act
wt_conv, rss_conv, out_conv, _ = run_measured(
    [str(MORK_BIN), "convert", "--xmx", "2", "metta", "act", "$", "_1", str(METTA_PATH), str(ACT_PATH)],
    env=env,
)
metta_mib = METTA_PATH.stat().st_size / (1024 ** 2)
act_mib = ACT_PATH.stat().st_size / (1024 ** 2)
print(f"[1] Built full-Hetionet ACT ({ACT_PATH.name}):")
print(f"    Raw .metta : {metta_mib:.2f} MiB -> .act : {act_mib:.2f} MiB ({metta_mib / act_mib:.2f}x compression)")
print(f"    Build wall : {wt_conv:.2f}s | Peak RSS : {rss_conv:.1f} MiB")

# 2. In-RAM cold load of entire 2.25M-edge Hetionet into mutable PathMap + 2-hop migraine query
q_ram = DATA_DIR / "query_inram_migraine.mm2"
out_ram = DATA_DIR / "out_inram_migraine.metta"
q_ram.write_text(
    "(exec 0 (, (edge-fwd DiseaseAssociatesGene N_Disease_DOID_6364 $g) "
    "(edge-rev CompoundBindsGene $g $c)) (O (+ (migraine-cand $c $g))))\\n",
    encoding="utf-8",
)
wt_ram, rss_ram, stdout_ram, _ = run_measured(
    [str(MORK_BIN), "run", "--timing", "--aux-path", str(METTA_PATH), str(q_ram), str(out_ram)],
    env=env,
)
with out_ram.open("r", encoding="utf-8") as fh:
    ram_hits = [ln.strip() for ln in fh if ln.startswith("(migraine-cand ")]
print(f"\\n[2] Full-Hetionet In-RAM PathMap Cold Load + 2-Hop Migraine Join:")
print(f"    Total wall (load + query + dump) : {wt_ram * 1000:.1f} ms | Peak RSS : {rss_ram:.1f} MiB | Hits : {len(ram_hits)} (compound, gene) pairs")
for ln in stdout_ram.strip().splitlines():
    print(f"    {ln}")

# 3. Zero-copy mmap ACT query: BOTH Migraine 2-hop AND Global All-137-Diseases x All-1552-Compounds 2-hop deduplicated join!
q_act = DATA_DIR / "query_mmap_global.mm2"
out_act = DATA_DIR / "out_mmap_global.metta"
q_act.write_text(
    "(exec 0 (I (ACT hetionet_full (edge-fwd DiseaseAssociatesGene N_Disease_DOID_6364 $g)) "
    "(ACT hetionet_full (edge-rev CompoundBindsGene $g $c))) (O (+ (migraine-cand $c $g))))\\n"
    "(exec 1 (I (ACT hetionet_full (edge-fwd DiseaseAssociatesGene $d $g)) "
    "(ACT hetionet_full (edge-rev CompoundBindsGene $g $c))) (O (+ (global-bridge-pair $c $d))))\\n",
    encoding="utf-8",
)
wt_act, rss_act, stdout_act, _ = run_measured(
    [str(MORK_BIN), "run", "--timing", str(q_act), str(out_act)],
    env=env,
)
act_mig: list[str] = []
act_glob_cnt = 0
with out_act.open("r", encoding="utf-8") as fh:
    for ln in fh:
        if ln.startswith("(migraine-cand "):
            act_mig.append(ln.strip())
        elif ln.startswith("(global-bridge-pair "):
            act_glob_cnt += 1
assert len(act_mig) == len(ram_hits), f"ACT vs RAM mismatch: {len(act_mig)} != {len(ram_hits)}"
print(f"\\n[3] Zero-Copy mmap ACT Query over Full 2.25M-Edge Hetionet (NO RAM preload):")
print(f"    Total wall : {wt_act * 1000:.1f} ms | Peak RSS : {rss_act:.1f} MiB")
print(f"    Migraine (c, g) hits             : {len(act_mig):,} (exact match with in-RAM!)")
print(f"    Global deduplicated (c, d) pairs : {act_glob_cnt:,} across all Hetionet diseases & compounds")
for ln in stdout_act.strip().splitlines():
    print(f"    {ln}")

print("\\nSample Migraine 2-hop candidates resolved via side label table:")
for ln in act_mig[:5]:
    _, c_sym, g_sym = ln.strip("()").split()
    print(f"  - {LABELS[c_sym]['name']} ({c_sym}) --binds--> {LABELS[g_sym]['name']} ({g_sym}) <--associates-- migraine")
'''


def main() -> None:
    cells = [
        _md(
            "intro",
            "# MORK + PathMap Setup & Full 2.25M-Edge Hetionet Benchmark on Google Colab\n\n"
            "Self-contained notebook verifying:\n"
            "1. Colab CPU `AES-NI` / SIMD prerequisites & Rust `nightly` installation,\n"
            "2. Compiling `PathMap` + `MORK` (`cargo build --release -p mork`) at HEAD (with `--xmx` streaming ACT & `MORK_ACT_PATH`),\n"
            "3. Exporting **100% of Hetionet v1.0** (`47,031` nodes, `2,250,197` edges $\\to$ `5.2M+` prefix-indexed atoms) without hitting MORK's 63-byte inline symbol truncation trap,\n"
            "4. Loading & querying the **entire full Hetionet graph** both **in-RAM (`PathMap`)** and via **zero-copy `mmap` (`.act`)**.",
        ),
        _md("c1-md", "## 1. Verify Colab CPU (`AES-NI` / `AVX2`), RAM, and Disk"),
        _code("c1-hw", C1_HW),
        _md("c2-md", "## 2. Install Rust `nightly` Toolchain & CMake/GCC Prerequisites"),
        _code("c2-rust", C2_RUST),
        _md("c3-md", "## 3. Clone Sibling `PathMap` + `MORK` & Build `mork` Release Binary"),
        _code("c3-build", C3_BUILD_MORK),
        _md("c4-md", "## 4. Download Full Hetionet v1.0 (`2.25M` Edges) & Export MORK-Safe Prefix-Indexed Atoms"),
        _code("c4-hetionet", C4_EXPORT_FULL_HETIONET),
        _md("c5-md", "## 5. Benchmark Full Hetionet in MORK: Streaming `.act` Build, In-RAM Load & Zero-Copy `mmap` Joins"),
        _code("c5-bench", C5_BENCH_FULL_HETIONET),
    ]
    nb = {
        "cells": cells,
        "metadata": {
            "colab": {"name": "mork_colab_setup.ipynb", "provenance": []},
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    out_p = REPO_ROOT / "notebooks" / "mork_colab_setup.ipynb"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(nb, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_p} ({len(cells)} cells)")


if __name__ == "__main__":
    main()
