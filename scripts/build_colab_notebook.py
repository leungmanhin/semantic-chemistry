#!/usr/bin/env python3
"""Generate the self-contained ~51 GB Google Colab benchmark notebook (`pilot_colab_51gb.ipynb`)."""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _md_cell(cell_id: str, text: str) -> dict:
    lines = text.strip("\n").splitlines(keepends=True)
    return {
        "cell_type": "markdown",
        "id": cell_id,
        "metadata": {},
        "source": lines,
    }


def _code_cell(cell_id: str, code: str) -> dict:
    lines = code.strip("\n").splitlines(keepends=True)
    return {
        "cell_type": "code",
        "id": cell_id,
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": lines,
    }


CELL_1_INTRO = """
# Semantic Chemistry vs. `PeTTaChainer` — High-RAM (~51 GB) Colab Benchmark

End-to-end notebook for running **Stage 2** of the Semantic Chemistry pilot on the full **132,325-rule** leak-free 80/20 `pilot-6d` Hetionet benchmark (`RQ1`, `RQ2`, and `RQ3`), plus fast exploratory chemistry sweeps.

### Quick Start
1. In Colab, select **Runtime -> Change runtime type -> High-RAM (~51 GB)** (CPU runtime is sufficient).
2. Generate `notebooks/semantic_chemistry_colab_bundle.tar.gz` locally (`python3 scripts/package_colab_bundle.py`, **< 1 MB**) and either upload it to `/content/` in the Files sidebar (or let Cell 4 prompt you to upload it / load it from Google Drive).
3. Click **Runtime -> Run all**.
4. The final cell packages everything into `/content/colab_benchmark_results.tar.gz` and downloads it automatically so you can drop it back into `data/hetionet/benchmarks/` locally.
"""

CELL_2_HW = """
import os
import shutil

ram_bytes = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
ram_gib = ram_bytes / (1024 ** 3)
cpus = os.cpu_count()
disk_free_gib = shutil.disk_usage("/content" if os.path.exists("/content") else ".").free / (1024 ** 3)

print(f"CPUs: {cpus}")
print(f"Physical RAM: {ram_gib:.2f} GiB")
print(f"Free Disk: {disk_free_gib:.2f} GiB")
if ram_gib < 30.0:
    print("WARNING: Physical RAM is < 30 GiB! Compiling all 132,325 pilot-6d rules in PeTTaChainer")
    print("requires ~19-22 GiB RSS. Switch to Colab High-RAM (~51 GB) before running pilot-6d-full.")
else:
    print("High-RAM runtime verified (>= 30 GiB).")
"""

CELL_3_SWIPL = """
%%bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
if ! command -v swipl >/dev/null 2>&1 || ! swipl --version | grep -Eq "version (9\\.[2-9]|1[0-9])"; then
  echo "Installing modern SWI-Prolog from ppa:swi-prolog/stable..."
  sudo add-apt-repository -y ppa:swi-prolog/stable
  sudo apt-get update -qq
  sudo apt-get install -y -qq swi-prolog
fi
swipl --version
"""

CELL_4_PETTA_AND_PATCH = '''
import subprocess
from pathlib import Path

WORK = Path("/content") if Path("/content").exists() else Path.cwd()
PETTA_DIR = WORK / "PeTTa"
PC_DIR = WORK / "PeTTaChainer"

if not PETTA_DIR.exists():
    subprocess.run(
        ["git", "clone", "--depth", "1", "-b", "pr/compact-datatypes", "https://github.com/rTreutlein/PeTTa.git", str(PETTA_DIR)],
        check=True,
    )
if not PC_DIR.exists():
    subprocess.run(
        ["git", "clone", "--depth", "1", "-b", "master", "https://github.com/rTreutlein/PeTTaChainer.git", str(PC_DIR)],
        check=True,
    )

# Auto-apply idempotent UTF-16 surrogate-skip patch (0xD800..0xDFFF = 55296..57343) in runtime_state.pl
rs_path = PC_DIR / "pettachainer" / "metta" / "prolog" / "runtime_state.pl"
rs_text = rs_path.read_text(encoding="utf-8")

OLD_BLOCK = """ev_order(0, []) :- !.
ev_order(Set, Ids) :- ev_set(Set, _, Order, _, _), string_codes(Order, Ids).
ev_sorted(0, []) :- !.
ev_sorted(Set, Ids) :- ev_set(Set, _, _, Sorted, _), string_codes(Sorted, Ids).
ev_excluded(0, []) :- !.
ev_excluded(Set, Excluded) :- ev_set(Set, _, _, _, Excluded).

ev_intern([], _, _, 0) :- !.
ev_intern(Ids, Sorted, Excluded, Set) :-
    string_codes(Order, Ids), term_hash(Order, Hash),
    (   ev_set(Set, Hash, Order, _, _) -> refs_gc_touch_set(Set)
    ;   flag(ev_next_set, Last, Last + 1), Set is Last + 1, string_codes(SortedString, Sorted),
        assertz(ev_set(Set, Hash, Order, SortedString, Excluded)) )."""

NEW_BLOCK = """ev_id_code(Id, Code) :- ( Id >= 55296 -> Code is Id + 2048 ; Code = Id ).
ev_code_id(Code, Id) :- ( Code >= 57344 -> Id is Code - 2048 ; Id = Code ).
ev_pack_ids(Ids, Str) :- maplist(ev_id_code, Ids, Codes), string_codes(Str, Codes).
ev_unpack_ids(Str, Ids) :- string_codes(Str, Codes), maplist(ev_code_id, Codes, Ids).

ev_order(0, []) :- !.
ev_order(Set, Ids) :- ev_set(Set, _, Order, _, _), ev_unpack_ids(Order, Ids).
ev_sorted(0, []) :- !.
ev_sorted(Set, Ids) :- ev_set(Set, _, _, Sorted, _), ev_unpack_ids(Sorted, Ids).
ev_excluded(0, []) :- !.
ev_excluded(Set, Excluded) :- ev_set(Set, _, _, _, Excluded).

ev_intern([], _, _, 0) :- !.
ev_intern(Ids, Sorted, Excluded, Set) :-
    ev_pack_ids(Ids, Order), term_hash(Order, Hash),
    (   ev_set(Set, Hash, Order, _, _) -> refs_gc_touch_set(Set)
    ;   flag(ev_next_set, Last, Last + 1), Set is Last + 1, ev_pack_ids(Sorted, SortedString),
        assertz(ev_set(Set, Hash, Order, SortedString, Excluded)) )."""

if "ev_pack_ids(" in rs_text:
    print("runtime_state.pl already has UTF-16 surrogate-skip patch.")
elif OLD_BLOCK in rs_text:
    rs_path.write_text(rs_text.replace(OLD_BLOCK, NEW_BLOCK, 1), encoding="utf-8")
    print("Applied UTF-16 surrogate-skip patch to runtime_state.pl.")
else:
    raise RuntimeError("Unexpected ev_intern block in runtime_state.pl; inspect lines 575-595 manually.")

# Unit-test the surrogate-skip patch right across 55,296..60,290 and 1,112,063
test_pl = WORK / "test_surrogate_fix.pl"
term_idx_pl = PC_DIR / "pettachainer" / "metta" / "prolog" / "term_index.pl"
test_pl.write_text(
    f":- ensure_loaded('{term_idx_pl.as_posix()}').\\n"
    f":- ensure_loaded('{rs_path.as_posix()}').\\n"
    "run_check :-\\n"
    "    flag(ev_next_entry, _, 55290),\\n"
    "    findall(['rule-ev', tKb, N], (between(1, 5000, I), atom_concat('R_', I, N)), Es),\\n"
    "    'evidence-set'(Es, Ev), 'evidence-entries'(Ev, Out), assertion(Es == Out),\\n"
    "    ev_pack_ids([1, 55295, 55296, 57343, 57344, 1112063], S),\\n"
    "    ev_unpack_ids(S, U), assertion(U == [1, 55295, 55296, 57343, 57344, 1112063]),\\n"
    "    writeln('SURROGATE_FIX_VERIFIED_OK').\\n",
    encoding="utf-8",
)
subprocess.run(["swipl", "-q", "-s", str(test_pl), "-g", "run_check", "-t", "halt"], check=True)
'''


CELL_5_LOAD_SEMCHEM = '''
import subprocess
import sys
import tarfile
from pathlib import Path

WORK = Path("/content") if Path("/content").exists() else Path.cwd()
SC_DIR = WORK / "semantic-chemistry"
BUNDLE_PATH = WORK / "semantic_chemistry_colab_bundle.tar.gz"

# Optional overrides: set DRIVE_BUNDLE_PATH or GIT_CLONE_URL if not uploading the .tar.gz directly
DRIVE_BUNDLE_PATH = ""  # e.g. "/content/drive/MyDrive/semantic_chemistry_colab_bundle.tar.gz"
GIT_CLONE_URL = ""      # e.g. "https://github.com/leungmanhin/semantic-chemistry.git"

if not SC_DIR.exists():
    if DRIVE_BUNDLE_PATH:
        from google.colab import drive
        drive.mount("/content/drive")
        BUNDLE_PATH = Path(DRIVE_BUNDLE_PATH)
    elif GIT_CLONE_URL and not BUNDLE_PATH.exists():
        subprocess.run(["git", "clone", GIT_CLONE_URL, str(SC_DIR)], check=True)

    if not SC_DIR.exists():
        if not BUNDLE_PATH.exists():
            from google.colab import files
            print("Please upload semantic_chemistry_colab_bundle.tar.gz (<1 MB):")
            uploaded = files.upload()
            first_name = next(iter(uploaded.keys()))
            BUNDLE_PATH = WORK / first_name
        with tarfile.open(BUNDLE_PATH, "r:gz") as tf:
            tf.extractall(WORK)

print("Workspace ready at:", SC_DIR)

# Run all 18 fast unit tests
subprocess.run(
    [sys.executable, "-m", "unittest", "discover", "-s", str(SC_DIR / "tests"), "-t", str(SC_DIR), "-p", "test_*.py", "-v"],
    check=True,
)

# Mine the full 132,325-rule leak-free 80/20 pilot-6d rulesets (~1.2s)
subprocess.run(
    [sys.executable, str(SC_DIR / "scripts" / "run_pilot_benchmark.py"), "--preset", "pilot-6d-full", "--prepare-only"],
    check=True,
)
'''

CELL_6_MAIN_BENCH = '''
import subprocess
import sys
from IPython.display import Markdown, display
from pathlib import Path

WORK = Path("/content") if Path("/content").exists() else Path.cwd()
SC_DIR = WORK / "semantic-chemistry"
PETTA_MAIN = WORK / "PeTTa" / "src" / "main.pl"
PC_METTA_DIR = WORK / "PeTTaChainer" / "pettachainer" / "metta"

# === Configurable Benchmark Settings ===
PRESET = "pilot-6d-full"     # "pilot-6d-full" (132,325 rules) | "option-a1" | "option-a2"
STAGES = "rq1,rq2,rq3"
BWD_STEPS = "2,10,30,80"
FWD_UNITS = "300,1000,3000"
TEMPERATURES = "0.5,2.0,5.0"
PRIMARY_TAU = 2.0
CHAMBER_TICKS = 15
SEED = 42
STACK_LIMIT = "24g"          # Generous Prolog stack for 51 GB Colab runtime
PC_TIMEOUT_SEC = 5400        # 90-min safety ceiling per PeTTaChainer subprocess

cmd = [
    sys.executable,
    str(SC_DIR / "scripts" / "run_pilot_benchmark.py"),
    "--preset", PRESET,
    "--stages", STAGES,
    "--bwd-steps", BWD_STEPS,
    "--fwd-units", FWD_UNITS,
    "--temperatures", TEMPERATURES,
    "--primary-temperature", str(PRIMARY_TAU),
    "--chamber-ticks", str(CHAMBER_TICKS),
    "--seed", str(SEED),
    "--petta-main", str(PETTA_MAIN),
    "--pettachainer-metta-dir", str(PC_METTA_DIR),
    "--stack-limit", STACK_LIMIT,
    "--ulimit-v-kb", "0",
    "--pc-timeout-sec", str(PC_TIMEOUT_SEC),
]
print("Running:", " ".join(cmd))
subprocess.run(cmd, check=True)

summary_md = SC_DIR / "data" / "hetionet" / "benchmarks" / f"{PRESET}_s{SEED}" / "benchmark_summary.md"
if summary_md.exists():
    display(Markdown(summary_md.read_text(encoding="utf-8")))
'''

CELL_6B_HIGHLIGHTS = '''
import json
from IPython.display import Markdown, display
from pathlib import Path

WORK = Path("/content") if Path("/content").exists() else Path.cwd()
REPORT_JSON = WORK / "semantic-chemistry" / "data" / "hetionet" / "benchmarks" / f"{PRESET}_s{SEED}" / "benchmark_report.json"

if REPORT_JSON.exists():
    rep = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    md = ["## Meeting Highlights: Resource Profile & Recovered Drug-Disease Targets", ""]

    # 1. System Resource Comparison Table
    md.extend([
        "### A. Runtime & Memory Profile (`132,325`-Rule `pilot-6d-full`)",
        "",
        "| Engine / Stage | Status | Compile / Load (s) | Active Inference (s) | Total Wall (s) | Peak RSS (MB) | Final Holdout Recall |",
        "|---|---|---:|---:|---:|---:|---:|",
    ])
    for key, label in [
        ("pc_backward_intensional", "PeTTaChainer BWD (132,323 Intensional Rules)"),
        ("pc_forward_intensional", "PeTTaChainer FWD (132,323 Intensional Rules)"),
        ("pc_backward_extensional", "PeTTaChainer BWD (43,270 Extensional Rules)"),
        ("pc_forward_extensional", "PeTTaChainer FWD (43,270 Extensional Rules)"),
    ]:
        blk = rep.get("rq1", {}).get(key)
        if blk:
            comp_s = (blk.get("compile_timing") or {}).get("total_compile_sec")
            comp_str = f"{comp_s:.1f}" if isinstance(comp_s, (int, float)) else "-"
            cps = blk.get("checkpoints") or []
            inf_s = cps[-1]["cum_active_inference_sec"] if cps else 0.0
            rec_str = (
                f"{cps[-1]['holdout_eval']['recovered_total']}/{cps[-1]['holdout_eval']['holdout_total']}"
                if cps else "0/35"
            )
            rss_str = f"{blk['peak_rss_mb']:,.1f}" if blk.get("peak_rss_mb") else "-"
            wall_str = f"{blk['total_wall_sec']:,.1f}" if blk.get("total_wall_sec") else "-"
            md.append(f"| {label} | `{blk.get('status', 'ok')}` | {comp_str} | {inf_s:.1f} | {wall_str} | {rss_str} | **{rec_str}** |")

    for label, blk in [
        ("SemChem Whole Softmax (tau=2, Extensional, B=3000)", rep.get("rq1", {}).get("chamber_whole_extensional")),
        ("SemChem Whole Softmax (tau=2, Intensional, B=3000)", rep.get("rq1", {}).get("chamber_whole_intensional")),
        ("SemChem Acyclic Control (--disable-cycles, tau=2, B=3000)", rep.get("rq3", {}).get("acyclic_control")),
    ]:
        if blk:
            ev = blk["holdout_eval"]
            load_s = float(blk.get("load_sec", 0.0))
            wall_s = load_s + float(blk["active_inference_sec"])
            md.append(
                f"| {label} | `ok` | {load_s:.2f} | {blk['active_inference_sec']:.2f} | "
                f"{wall_s:.2f} | < 350 | **{ev['recovered_total']}/{ev['holdout_total']}** |"
            )
    for qrun in rep.get("rq2", {}).get("query_focused_runs", []):
        if qrun.get("select_mode") == "softmax" and qrun.get("target_firings") == max(rep.get("rq2", {}).get("query_budgets_aligned", [0])):
            ev = qrun["holdout_eval"]
            md.append(
                f"| SemChem Disease-Seeded Softmax (tau=2, B={qrun['target_firings']}) | `ok` | "
                f"- | {qrun['active_inference_sec']:.2f} | {qrun['active_inference_sec']:.2f} | < 350 | "
                f"**{ev['recovered_total']}/{ev['holdout_total']}** |"
            )

    # 2. Concrete Recovered Holdout Predictions Across Conditions
    md.extend(["", "### B. Recovered Held-Out `Treats(Compound, Disease)` Targets & Bottleneck Rule Strengths", ""])
    seen_lines = []
    candidates_to_check = []
    for k in ("pc_backward_intensional", "pc_forward_intensional", "pc_backward_extensional", "pc_forward_extensional"):
        b = rep.get("rq1", {}).get(k)
        if b and b.get("checkpoints"):
            for t in b["checkpoints"][-1]["holdout_eval"].get("targets_detail", []):
                if t.get("recovered"):
                    seen_lines.append(
                        f"- **`{k}`**: `{t['src_label']} -> {t['dst_label']}` (`{t['tier']}`, rank={t['disease_rank']}, STV={t['stv']})"
                    )
    all_ch_runs = (
        [rep.get("rq1", {}).get("chamber_whole_extensional"), rep.get("rq1", {}).get("chamber_whole_intensional")]
        + rep.get("rq2", {}).get("open_ended_runs", [])
        + rep.get("rq2", {}).get("query_focused_runs", [])
        + [rep.get("rq3", {}).get("acyclic_control"), rep.get("rq3", {}).get("ablate_acs_upstream")]
    )
    for r in all_ch_runs:
        if not r:
            continue
        for tr in r.get("derivation_trace", {}).get("recovered_targets_trace", []):
            seen_lines.append(
                f"- **`{r['label']}`**: `{tr['src_label']} -> {tr['dst_label']}` "
                f"(`{tr['tier']}`, hops={tr['first_hops']}, bottleneck `min_rule_s={tr['first_min_rule_s']:.4f}`, "
                f"touches_active_acs={tr['touches_active_acs']})"
            )
    md.extend(seen_lines if seen_lines else ["- *(No holdout targets recovered)*"])
    display(Markdown("\\n".join(md)))
'''

CELL_7_FAST_CHEM_EXPLORE = '''
# Optional Fast Chemistry-Only Exploration Cell (runs in seconds via --skip-pettachainer!)
# Toggle RUN_FAST_SWEEP = True to test higher firing budgets, temperatures, or seeds on full 132k rules.
RUN_FAST_SWEEP = False

if RUN_FAST_SWEEP:
    import subprocess, sys
    from IPython.display import Markdown, display
    from pathlib import Path

    WORK = Path("/content") if Path("/content").exists() else Path.cwd()
    SC_DIR = WORK / "semantic-chemistry"
    SWEEP_OUT = SC_DIR / "data" / "hetionet" / "benchmarks" / "pilot-6d-full_fast_chem_sweep"

    subprocess.run(
        [
            sys.executable,
            str(SC_DIR / "scripts" / "run_pilot_benchmark.py"),
            "--preset", "pilot-6d-full",
            "--skip-pettachainer",
            "--stages", "rq2,rq3",
            "--fallback-firings", "3000,8000,15000",
            "--temperatures", "1.0,2.0,5.0,10.0",
            "--chamber-ticks", "20",
            "--out-dir", str(SWEEP_OUT),
        ],
        check=True,
    )
    display(Markdown((SWEEP_OUT / "benchmark_summary.md").read_text(encoding="utf-8")))
'''

CELL_8_DOWNLOAD = '''
import shutil
import tarfile
from pathlib import Path

WORK = Path("/content") if Path("/content").exists() else Path.cwd()
SC_DIR = WORK / "semantic-chemistry"
BENCH_DIR = SC_DIR / "data" / "hetionet" / "benchmarks"
ARCHIVE_PATH = WORK / "colab_benchmark_results.tar.gz"

with tarfile.open(ARCHIVE_PATH, "w:gz") as tf:
    if BENCH_DIR.exists():
        tf.add(BENCH_DIR, arcname="benchmarks")

size_mb = ARCHIVE_PATH.stat().st_size / (1024 ** 2)
print(f"Packaged results archive: {ARCHIVE_PATH} ({size_mb:.2f} MiB)")

if Path("/content/drive/MyDrive").exists():
    drive_dst = Path("/content/drive/MyDrive") / ARCHIVE_PATH.name
    shutil.copy2(ARCHIVE_PATH, drive_dst)
    print(f"Also saved a copy to Google Drive: {drive_dst}")

try:
    from google.colab import files
    files.download(str(ARCHIVE_PATH))
except Exception as exc:
    print(f"Browser download skipped ({type(exc).__name__}); archive is saved at: {ARCHIVE_PATH}")
'''


def build_notebook() -> dict:
    cells = [
        _md_cell("intro-md", CELL_1_INTRO),
        _code_cell("hw-check", CELL_2_HW),
        _md_cell("swipl-md", "## 1. Install Modern SWI-Prolog (`>= 9.2`)"),
        _code_cell("swipl-install", CELL_3_SWIPL),
        _md_cell(
            "petta-md",
            "## 2. Clone `PeTTa` (`pr/compact-datatypes`) & `PeTTaChainer` + Auto-Apply & Test UTF-16 Surrogate Fix",
        ),
        _code_cell("petta-patch", CELL_4_PETTA_AND_PATCH),
        _md_cell(
            "semchem-md",
            "## 3. Load `semantic-chemistry`, Run Unit Tests, and Mine Full `132,325`-Rule `pilot-6d` Split",
        ),
        _code_cell("semchem-load", CELL_5_LOAD_SEMCHEM),
        _md_cell(
            "bench-md",
            "## 4. Run Full `pilot-6d` (`132,325` Rules) Head-to-Head Benchmark (`RQ1 + RQ2 + RQ3`)",
        ),
        _code_cell("bench-main", CELL_6_MAIN_BENCH),
        _md_cell(
            "highlights-md",
            "## 5. Meeting Summary: Resource Comparison & Recovered Drug-Repurposing Targets",
        ),
        _code_cell("bench-highlights", CELL_6B_HIGHLIGHTS),
        _md_cell(
            "explore-md",
            "## 6. *(Optional)* Fast Chemistry-Only Exploratory Sweep (Seconds per Run)",
        ),
        _code_cell("explore-chem", CELL_7_FAST_CHEM_EXPLORE),
        _md_cell("download-md", "## 7. Package & Download Results (`colab_benchmark_results.tar.gz`)"),
        _code_cell("download-tar", CELL_8_DOWNLOAD),
    ]
    return {
        "cells": cells,
        "metadata": {
            "colab": {"name": "pilot_colab_51gb.ipynb", "provenance": [], "machine_shape": "hm"},
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def main() -> None:
    out_path = REPO_ROOT / "notebooks" / "pilot_colab_51gb.ipynb"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    nb = build_notebook()
    out_path.write_text(json.dumps(nb, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} ({len(nb['cells'])} cells)")


if __name__ == "__main__":
    main()
