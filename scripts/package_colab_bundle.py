#!/usr/bin/env python3
"""Package a compact `.tar.gz` bundle of `semantic-chemistry` for Google Colab upload.

By default, packs code (`semchem/`, `scripts/`, `tests/`, `docs/`) plus the pre-built
leak-free 80/20 KBs & holdout sets (`pilot_6d_train80_s42_*`, `option_a1_*`, `option_a2_*`)
into a <1 MB archive (`semantic_chemistry_colab_bundle.tar.gz`)—on Colab, all 132,325
unfiltered `pilot-6d` rules are mined from that KB in ~1 second without needing to upload
hundreds of MB of `.metta` rule dumps.

Pass `--include-raw-hetionet` to also bundle `data/hetionet/hetionet-v1.0.json.bz2` so you
can build brand-new Hetionet slices directly on Colab.
"""

from __future__ import annotations

import argparse
import json
import tarfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def collect_bundle_files(include_raw_hetionet: bool) -> list[Path]:
    files: list[Path] = []
    for sub in ("semchem", "scripts", "tests"):
        sub_dir = REPO_ROOT / sub
        if sub_dir.exists():
            files.extend(sorted(sub_dir.glob("*.py")))

    for doc_name in ("pilot_design_notes.md", "mork_research_report.md"):
        dp = REPO_ROOT / "docs" / doc_name
        if dp.exists():
            files.append(dp)

    for top_name in ("README.md", "pyproject.toml", "requirements.txt", "GEMINI.md"):
        tp = REPO_ROOT / top_name
        if tp.exists():
            files.append(tp)

    proc_dir = REPO_ROOT / "data" / "hetionet" / "processed"
    if proc_dir.exists():
        for prefix in (
            "pilot_6d_manifest.json",
            "pilot_6d_semchem.metta",
            "pilot_6d_pettachainer.metta",
            "pilot_6d_train80_s42_",
            "option_a1_6d_pw20_train80_s42_",
            "option_a2_3d_pw15_train80_s21_",
        ):
            for fp in sorted(proc_dir.iterdir()):
                if fp.is_file() and (fp.name == prefix or fp.name.startswith(prefix)):
                    if fp not in files:
                        files.append(fp)

    if include_raw_hetionet:
        raw_bz2 = REPO_ROOT / "data" / "hetionet" / "hetionet-v1.0.json.bz2"
        if raw_bz2.exists():
            files.append(raw_bz2)

    return files


def main() -> None:
    ap = argparse.ArgumentParser(description="Create a compact semantic-chemistry bundle for Google Colab.")
    ap.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "notebooks" / "semantic_chemistry_colab_bundle.tar.gz",
        help="Output .tar.gz path (default: notebooks/semantic_chemistry_colab_bundle.tar.gz).",
    )
    ap.add_argument(
        "--include-raw-hetionet",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Include data/hetionet/hetionet-v1.0.json.bz2 for building new slices on Colab.",
    )
    args = ap.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.touch()

    files = collect_bundle_files(args.include_raw_hetionet)
    with tarfile.open(args.output, "w:gz") as tf:
        for fp in files:
            rel = fp.relative_to(REPO_ROOT)
            tf.add(fp, arcname=f"semantic-chemistry/{rel.as_posix()}")

    size_mb = round(args.output.stat().st_size / (1024.0 * 1024.0), 3)
    print(
        json.dumps(
            {
                "bundle_path": str(args.output),
                "size_mb": size_mb,
                "files_included": len(files),
                "include_raw_hetionet": args.include_raw_hetionet,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
