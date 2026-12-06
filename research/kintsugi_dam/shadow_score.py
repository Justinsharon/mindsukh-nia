"""Shadow evaluation of Kintsugi DAM on a consented, de-identified research set. Research team only; never user-facing.
usage: python shadow_score.py clips.csv   (columns: clip_path, language, phq9, gad7)  → writes shadow_report.csv
Load the model per the instructions on https://huggingface.co/KintsugiHealth/dam (clone the repo, then use its pipeline)."""
import csv, sys, pathlib

def load_dam(repo_dir: str):
    sys.path.insert(0, repo_dir)
    from pipeline import Pipeline  # provided by the KintsugiHealth/dam repo
    return Pipeline()

def main(csv_path: str, repo_dir: str = "dam"):
    pipe = load_dam(repo_dir)
    rows = list(csv.DictReader(open(csv_path)))
    out = []
    for r in rows:
        try:
            pred = pipe.run_on_file(r["clip_path"], quantize=True)  # {"depression": level, "anxiety": level}
        except Exception as e:  # noqa: BLE001 (too short, multi-speaker, etc.)
            pred = {"error": str(e)[:80]}
        out.append({"clip": pathlib.Path(r["clip_path"]).name, "language": r.get("language"),
                    "phq9": r.get("phq9"), "gad7": r.get("gad7"), **{f"dam_{k}": v for k, v in pred.items()}})
    with open("shadow_report.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=sorted({k for o in out for k in o})); w.writeheader(); w.writerows(out)
    print(f"{len(out)} clips scored → shadow_report.csv (research only; break results down by language before any conclusion)")

if __name__ == "__main__":
    main(*sys.argv[1:])
