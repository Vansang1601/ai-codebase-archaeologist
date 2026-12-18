"""Verify the full dataset with local tokenizer assets and no model weights."""
import argparse
import json
from pathlib import Path

from prepare_dataset import read_rows
from train_lora import encode_example


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tokenizer", type=Path)
    parser.add_argument("data", type=Path)
    args = parser.parse_args()
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(args.tokenizer, local_files_only=True, trust_remote_code=False)
    result = {}
    for split in ("train", "validation", "test"):
        rows = read_rows(args.data / f"{split}.jsonl")
        lengths = []
        for row in rows:
            encoded = encode_example(row, tokenizer)
            labels = encoded["labels"]
            start = next((i for i, label in enumerate(labels) if label != -100), 0)
            if not start or labels[start:] != encoded["input_ids"][start:]:
                raise ValueError(f"Invalid assistant-only loss mask for {row['id']}")
            lengths.append(len(labels))
        result[split] = {"count": len(lengths), "max": max(lengths),
                         "over_1024": sum(n > 1024 for n in lengths),
                         "over_2048": sum(n > 2048 for n in lengths)}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
