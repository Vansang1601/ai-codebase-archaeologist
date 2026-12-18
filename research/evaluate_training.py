"""A–D prediction runner for the pilot. Gold evidence is scored by source range."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import posixpath
import re
import statistics
import sys
import textwrap
import time
import tempfile
from pathlib import Path

from train_lora import SYSTEM_PROMPT

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.intelligence import Candidate, rank_candidates, terms, verify_claim_grounding


def source_key(evidence):
    return evidence["path"], evidence["line_start"], evidence["line_end"]


def source_index(corpus):
    return {source_key(evidence): evidence for row in corpus for evidence in row["evidence"]}


def symbols(evidence):
    source = evidence["content"]
    if evidence["path"].endswith(".py"):
        try:
            tree = ast.parse(textwrap.dedent(source))
            return " ".join(node.name for node in ast.walk(tree)
                            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)))
        except SyntaxError:
            pass
    return " ".join(re.findall(r"\b(?:class|function|def|CREATE TABLE)\s+([A-Za-z_]\w*)", source))


def graph_edges(index):
    paths = {value["path"] for value in index.values()}
    for evidence in index.values():
        for relative in re.findall(r"\bfrom\s+['\"](\.\.?/[^'\"]+)['\"]", evidence["content"]):
            base = posixpath.normpath(posixpath.join(posixpath.dirname(evidence["path"]), relative))
            for target in (base, base + ".ts", base + ".js", base + ".tsx"):
                if target in paths:
                    yield evidence["path"], target


def retrieve(question, index, hybrid, k):
    by_id = {str(i): value for i, value in enumerate(index.values())}
    query_terms = set(terms(question))
    candidates = []
    for key, value in by_id.items():
        available = set(terms(value["content"] + " " + value["path"]))
        overlap = len(available & query_terms) / max(1, len(available | query_terms))
        candidates.append(Candidate(key, value["path"], symbols(value) if hybrid else "",
                                    value["content"], overlap if hybrid else 0))
    ranks = rank_candidates(question, candidates, graph_edges(index) if hybrid else (),
                            top_k=k, graph=hybrid, mode="hybrid" if hybrid else "lexical")
    return [by_id[item.id] for item in ranks]


def citation_result(answer, retrieved, expected):
    ids = {int(value) for value in re.findall(r"\[E(\d+)\]", answer)}
    supported = sum(1 for i in ids if 1 <= i <= len(retrieved) and source_key(retrieved[i - 1]) in expected)
    return supported / len(ids) if ids else None


def erd_relation_accuracy(answer, gold):
    if gold is None:
        return None
    try:
        parsed = json.loads(answer)
        predicted = parsed["relations"]
        if not isinstance(predicted, list) or any(not isinstance(item, list) or len(item) != 4
                                                 or not all(isinstance(x, str) for x in item) for item in predicted):
            return 0
        normalize = lambda rows: {tuple(value.strip().casefold() for value in item) for item in rows}
        return int(normalize(predicted) == normalize(gold))
    except (TypeError, ValueError, KeyError):
        return 0


def structured_labels(answer, field, expected):
    """Return set F1 and an exact-match result for an explicitly labeled field."""
    if expected is None:
        return None, None
    try:
        payload = json.loads(answer)
        values = payload.get(field) if isinstance(payload, dict) else None
        predicted = {value.casefold() for value in values if isinstance(value, str)} if isinstance(values, list) else set()
    except ValueError:
        predicted = set()
    target = {value.casefold() for value in expected}
    return 2 * len(predicted & target) / max(1, len(predicted) + len(target)), int(predicted == target)


def report_metrics(predictions):
    fields = ("recall_at_k", "citation_gold_range_precision", "identifier_support_proxy",
              "erd_relation_exact", "intent_set_f1", "feature_set_f1", "tool_selection_exact",
              "gold_marker_exact", "ttft_seconds", "seconds", "peak_gpu_mib")
    result = {}
    for name in fields:
        values = [row[name] for row in predictions if row[name] is not None]
        result[name] = {"mean": statistics.mean(values) if values else None, "count": len(values)}
    result["pending_ground_truth"] = [
        "citation_entailment", "erd_column_accuracy", "patch_test_pass_rate",
        "unsupported_claim_rate", "multiturn_behavior_review",
    ]
    return result


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def evaluation_state(path, identity, expected_ids, resume):
    if not resume or not path.is_file():
        return {}
    saved = json.loads(path.read_text(encoding="utf-8"))
    if saved.get("identity") != identity:
        raise ValueError("Existing evaluation belongs to a different dataset, adapter or run configuration")
    results = saved["results"]
    for mode, result in results.items():
        ids = [row["id"] for row in result["predictions"]]
        if mode not in identity["modes"] or ids != expected_ids[:len(ids)]:
            raise ValueError("Evaluation sample order or IDs are inconsistent")
    return results


def save_evaluation(path, identity, results):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump({"identity": identity, "split": identity["split"], "retrieval_scope": "curated excerpt index",
                       "results": results}, stream, ensure_ascii=False, indent=2)
            stream.flush()
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--split", choices=["validation", "test"], required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--adapter", type=Path)
    parser.add_argument("--modes", nargs="+", choices=["A", "B", "C", "D"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--k", type=int, default=4)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--resume", action="store_true", help="Resume the same evaluation from completed IDs.")
    args = parser.parse_args()
    if any(mode in {"C", "D"} for mode in args.modes) and not args.adapter:
        parser.error("C and D require a real adapter")
    if len(set(args.modes)) != len(args.modes) or (args.limit is not None and args.limit < 1) or args.k < 1:
        parser.error("Use unique modes and positive limit/k")
    if args.adapter and set(args.modes) & {"A", "B"}:
        parser.error("Run base and adapter modes in separate processes")
    path = args.data / f"{args.split}.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    selected_ids = [row["id"] for row in rows[:args.limit]]
    identity = {"format": 1, "evaluator_sha256": file_digest(Path(__file__)), "split": args.split,
                "dataset_sha256": file_digest(path), "model": args.model, "revision": args.revision,
                "adapter_sha256": ({name: file_digest(args.adapter / name) for name in
                                   ("adapter_config.json", "adapter_model.safetensors")} if args.adapter else None),
                "modes": args.modes, "k": args.k, "limit": args.limit}
    if not selected_ids or len(set(selected_ids)) != len(selected_ids):
        parser.error("Expected a non-empty split with unique sample IDs")
    results = evaluation_state(args.out, identity, selected_ids, args.resume)
    total = len(selected_ids) * len(args.modes)
    completed = sum(len(result["predictions"]) for result in results.values())
    print(f"Evaluation progress: {completed}/{total}", flush=True)
    if completed == total:
        return

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, StoppingCriteria
    from peft import PeftModel

    if not torch.cuda.is_available():
        raise SystemExit("CUDA GPU required")
    torch.manual_seed(42)

    class FirstToken(StoppingCriteria):
        seconds = None

        def __init__(self, started):
            self.started = started

        def __call__(self, input_ids, scores, **kwargs):
            if self.seconds is None:
                torch.cuda.synchronize()
                self.seconds = time.perf_counter() - self.started
            return torch.zeros(input_ids.shape[0], dtype=torch.bool, device=input_ids.device)

    tokenizer = AutoTokenizer.from_pretrained(args.model, revision=args.revision)
    base = AutoModelForCausalLM.from_pretrained(
        args.model, revision=args.revision, device_map={"": 0},
        quantization_config=BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.float16,
        ),
    )
    models = {"A": base, "B": base}
    if args.adapter:
        adapter = PeftModel.from_pretrained(base, str(args.adapter))
        models.update({"C": adapter, "D": adapter})
    indexes = {repo: source_index(row for row in rows if row["repository"] == repo)
               for repo in {row["repository"] for row in rows}}
    initial = completed
    progress_start = time.monotonic()
    for mode in args.modes:
        model = models[mode]
        model.eval()
        predictions = results.get(mode, {}).get("predictions", [])
        for row in rows[len(predictions):len(selected_ids)]:
            start = time.perf_counter()
            torch.cuda.reset_peak_memory_stats()
            expected = {source_key(e) for e in row["evidence"]}
            found = [] if mode == "A" else retrieve(row["instruction"], indexes[row["repository"]], mode == "D", args.k)
            blocks = "\n\n".join(f"[E{i}] {e['path']}:{e['line_start']}-{e['line_end']}\n{e['content']}"
                                   for i, e in enumerate(found, 1))
            question = row["instruction"]
            if row.get("gold_relations") is not None:
                question += ("\nReturn only a JSON object with relations as "
                             "[from_table, from_column, to_table, to_column] arrays and citations as [E#] strings.")
            elif row.get("gold_intents") is not None:
                question += "\nReturn one JSON object with a tasks array and a reason with citations."
            elif row.get("gold_features") is not None:
                question += "\nReturn one JSON object with a features array and citations."
            prompt = [{"role": "system", "content": SYSTEM_PROMPT if mode != "A" else
                       "Answer the software question. Say when the available information is insufficient."},
                      *row.get("history", []),
                      {"role": "user", "content": question + ("\n\n" + blocks if blocks else "")}]
            inputs = tokenizer.apply_chat_template(prompt, tokenize=True, add_generation_prompt=True,
                                                  return_tensors="pt", return_dict=True).to("cuda")
            first_token = FirstToken(start)
            with torch.inference_mode():
                tokens = model.generate(**inputs, do_sample=False, max_new_tokens=256,
                                        stopping_criteria=[first_token],
                                        pad_token_id=tokenizer.eos_token_id)
            torch.cuda.synchronize()
            answer = tokenizer.decode(tokens[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()
            verification = verify_claim_grounding(answer, found) if mode == "D" else None
            intent_f1, _ = structured_labels(answer, "tasks", row.get("gold_intents"))
            feature_f1, _ = structured_labels(answer, "features", row.get("gold_features"))
            _, exact_tool = structured_labels(answer, "tasks", row.get("gold_tools"))
            markers = row.get("gold_markers")
            predictions.append({
                "id": row["id"], "task": row["task_type"], "answer": answer, "reference": row["answer"],
                "retrieved": [source_key(e) for e in found],
                "recall_at_k": len(expected & {source_key(e) for e in found}) / len(expected) if mode != "A" else None,
                "citation_gold_range_precision": citation_result(answer, found, expected) if mode != "A" else None,
                "identifier_support_proxy": verification["score"] if verification else None,
                "erd_relation_exact": erd_relation_accuracy(answer, row.get("gold_relations")),
                "intent_set_f1": intent_f1,
                "feature_set_f1": feature_f1,
                "tool_selection_exact": exact_tool,
                "gold_marker_exact": int(all(value.casefold() in answer.casefold() for value in markers)) if markers else None,
                "ttft_seconds": first_token.seconds,
                "seconds": time.perf_counter() - start,
                "peak_gpu_mib": torch.cuda.max_memory_allocated() / (1024 ** 2),
            })
            completed += 1
            results[mode] = {
                "metrics": report_metrics(predictions),
                "per_task": {task: report_metrics([row for row in predictions if row["task"] == task])
                             for task in sorted({row["task"] for row in predictions})},
                "predictions": predictions,
            }
            save_evaluation(args.out, identity, results)
            done_marks = completed * 24 // total
            eta = int((time.monotonic() - progress_start) / (completed - initial) * (total - completed))
            print(f"[{'=' * done_marks}{'.' * (24 - done_marks)}] {completed}/{total} "
                  f"mode={mode} id={row['id']} ETA={eta}s", flush=True)


if __name__ == "__main__":
    main()
