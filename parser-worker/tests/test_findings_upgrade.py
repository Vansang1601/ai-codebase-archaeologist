from types import SimpleNamespace
from worker.findings import build_findings


def test_complexity_and_duplicate_findings():
    # Generate a function with >= 15 branches
    branches = "\n".join(f"    if x == {i}:\n        return {i}" for i in range(16))
    complex_code = f"def many_branches(x):\n{branches}\n    return -1\n"

    dup_block = "\n".join("    val = compute_step_alpha(param, offset=1)" for _ in range(20))
    file_a = SimpleNamespace(path="a.py", language="python", line_count=80, content=complex_code + "\ndef f1():\n" + dup_block + "\n")
    file_b = SimpleNamespace(path="b.py", language="python", line_count=30, content="def f2():\n" + dup_block + "\n")

    findings = build_findings([file_a, file_b], [], [("a.py", "b.py"), ("b.py", "a.py")])
    kinds = {f.kind for f in findings}
    assert "high_complexity" in kinds
    assert "suspicious_duplicate" in kinds
    assert "dependency_cycle" in kinds
    for f in findings:
        assert "priority" in (f.meta or {})
        assert "recommended_tests" in (f.meta or {})
