"""Audit generated examples and optionally materialize explicitly reviewed training items."""
from pathlib import Path
import argparse
import json
import gzip
import hashlib
from collections import Counter

def read(path):
    with path.open(encoding="utf-8-sig") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--queue", type=Path, default=Path(__file__).with_name("qwen_candidates.jsonl.gz"))
    parser.add_argument("--baseline", type=Path, default=Path(__file__).parent / "dataset_final_balanced")
    parser.add_argument("--reviews", type=Path, help="JSONL, with id, reviewer, approved=true, answer per approved example")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    from prepare_dataset import validate_partition
    held = {k:read(args.baseline / (k+".jsonl")) for k in ("validation","test")}
    def key(text):
        return " ".join(text.casefold().split())
    held_snippets = {key(e["content"]) for split in held.values() for item in split for e in item["evidence"]}
    ids, snippets, tasks, dup, accepted = set(), set(), Counter(), 0, []
    reviews = {}
    for review in read(args.reviews) if args.reviews else []:
        if review.get("approved") is True and review.get("reviewer","").strip() and review.get("answer","").strip():
            if review["id"] in reviews:
                raise ValueError("Duplicate review")
            reviews[review["id"]] = review
    with gzip.open(args.queue, "rt",encoding="utf8") as stream:
        for line in stream:
            row = json.loads(line)
            evidence, = row["evidence"]
            text = evidence["content"]
            if row["reviewed"] is not False or len(text.splitlines()) != evidence["line_end"]-evidence["line_start"]+1:
                raise ValueError(row["id"])
            hash_id = hashlib.sha256((row["task_type"]+hashlib.sha256(" ".join(text.split()).encode()).hexdigest()).encode()).hexdigest()[:24]
            if row["id"] in ids or row["id"] != hash_id or "[E1]" not in row["answer"]:
                raise ValueError(row["id"])
            ids.add(row["id"])
            snippets.add(text)
            tasks[row["task_type"]] += 1
            if key(text) in held_snippets:
                dup += 1
                continue
            if row["id"] in reviews:
                review = reviews.pop(row["id"])
                accepted.append(dict(row, reviewed=True, answer=review["answer"], reviewer=review["reviewer"]))
    print(json.dumps(dict(candidates=len(ids),unique_blocks=len(snippets),task_counts=tasks,
                          overlaps_with_held_out=dup,approved=len(accepted)),indent=2))
    if args.reviews:
        if reviews or not args.out or not accepted:
            raise ValueError("Unknown, overlapping or empty reviews, or missing output path.")
        partitions = dict(train=accepted, **held)
        validate_partition(partitions,strict=True)
        args.out.mkdir(parents=True,exist_ok=False)
        for k,items in partitions.items():
            with (args.out/(k+".jsonl")).open("w",encoding="utf8") as file:
                for row in items:
                    file.write(json.dumps(row,ensure_ascii=False)+"\n")

if __name__ == "__main__":
    main()

