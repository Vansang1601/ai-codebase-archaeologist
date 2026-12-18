"""Package explicit training inputs with no local snapshots or environment files."""
from argparse import ArgumentParser
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent.parent
COMMON = [
    "backend/app/intelligence.py",
    "research/TRAINING_GUIDE_VI.md",
    "research/DATASET_COVERAGE.md",
    "research/DATASET_QUALITY_REPORT.md",
    "research/Modelfile.example",
    "research/evaluate_training.py",
    "research/merge_adapter.py",
    "research/prepare_dataset.py",
    "research/requirements-qlora.txt",
    "research/train_lora.py",
    *[f"research/dataset_v1/{name}" for name in
      ("train.jsonl", "validation.jsonl", "test.jsonl", "dataset_stats.json")],
    *[f"research/dataset_v1/licenses/{name}.txt" for name in ("2048", "Click", "Flask", "RealWorld")],
]


def main():
    parser = ArgumentParser()
    parser.add_argument("platform", choices=["kaggle", "colab", "kaggle-v2", "kaggle-v3", "kaggle-final"], default="kaggle", nargs="?")
    parser.add_argument("--balanced", action="store_true", help="Package the reviewed-by-quota Final candidate split")
    args = parser.parse_args()
    platform = args.platform
    if args.balanced and platform != "kaggle-final":
        parser.error("--balanced requires kaggle-final")
    name = "Colab" if platform == "colab" else "Kaggle"
    files = [f"research/Archaeologist_Training_{name}.ipynb", *COMMON]
    target = ROOT / "research" / f"{platform}_training_bundle.zip"
    if platform in {"kaggle-v2", "kaggle-v3", "kaggle-final"}:
        version = platform.rsplit("-", 1)[1]
        files = [
            *[path for path in COMMON if not path.startswith("research/dataset_v1/")
              and path not in {"research/requirements-qlora.txt", "research/DATASET_COVERAGE.md",
                               "research/DATASET_QUALITY_REPORT.md"}],
            "research/Archaeologist_Full_Training_Kaggle.ipynb",
            "research/kaggle_preflight.py",
            "research/DATASET_COVERAGE_V2.md",
            "research/DATASET_QUALITY_REPORT_V2.md",
            "research/AI_COMPLETION_STATUS.md",
            *[f"research/dataset_{version}/{name}" for name in ("train.jsonl", "validation.jsonl", "test.jsonl", "dataset_stats.json")],
            *[path.relative_to(ROOT).as_posix()
              for path in sorted((ROOT / "research" / f"dataset_{version}" /
                                  ("LICENSES" if version == "final" else "licenses")).glob("*.txt"))],
        ]
        target = ROOT / "research" / f"kaggle_training_bundle_{version}.zip"
        if version == "v3":
            files.remove("research/Archaeologist_Full_Training_Kaggle.ipynb")
            files.append("research/Archaeologist_Training_Kaggle_V3.ipynb")
        if version == "final":
            files.remove("research/Archaeologist_Full_Training_Kaggle.ipynb")
            files.extend(["research/Archaeologist_Final_Training_Kaggle.ipynb",
                          "research/DATASET_FINAL_RUN_VI.md",
                          *[f"research/dataset_final/{name}" for name in
                            ("SOURCE_MANIFEST.json", "DATASET_COVERAGE.md", "DATASET_QUALITY_REPORT.md")]])
    if args.balanced:
        target = target.with_name("kaggle_training_bundle_final_balanced.zip")
    temporary = target.with_suffix(".zip.tmp")
    try:
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED) as bundle:
            for name in files:
                source = name
                if args.balanced and name.startswith("research/dataset_final/"):
                    source = name.replace("research/dataset_final/", "research/dataset_final_balanced/", 1)
                bundle.write(ROOT / source, name)
        with ZipFile(temporary) as bundle:
            if bundle.testzip() is not None or bundle.namelist() != files:
                raise ValueError("Bundle integrity check failed")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    print(target)


if __name__ == "__main__":
    main()
