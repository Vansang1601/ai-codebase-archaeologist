import pytest

from app.llm.admission import Admission, InferenceBusy
from app.llm.openai_compatible import strip_thinking, visible_output
from app.intelligence import verify_claim_grounding


def test_rejected_waiter_releases_admission_capacity():
    admission = Admission(active=1, queued=1, timeout=0.001)
    with admission.slot():
        for _ in range(2):
            with pytest.raises(InferenceBusy, match="wait expired"), admission.slot():
                pytest.fail("Waiter entered an occupied inference slot")
    with admission.slot():
        pass


def test_no_queue_rejects_immediately():
    admission = Admission(active=1, queued=0, timeout=1)
    with admission.slot():
        with pytest.raises(InferenceBusy, match="queue is full"), admission.slot():
            pytest.fail("Slot was not bounded")


def test_stream_filters_reasoning_across_boundaries_and_closes():
    state = []

    def upstream():
        try:
            yield "visible<TH"
            yield "INK>private</thin"
            yield "k> answer"
        finally:
            state.append("closed")

    assert "".join(visible_output(upstream())) == "visible answer"
    stream = visible_output(upstream())
    assert next(stream) == "visible"
    stream.close()
    assert state == ["closed", "closed"]
    assert strip_thinking("<think>private</think>") == ""


def test_strict_chat_checks_numbers_and_uncited_claims():
    evidence = [{"path": "task.py", "content": "def timeout():\n    return 3"}]
    assert verify_claim_grounding("The function timeout returns 300 [E1].", evidence, strict=True)["score"] == 0
    result = verify_claim_grounding("The function timeout returns 3 [E1]. It also supports queued concurrent requests.",
                                    evidence, strict=True)
    assert result["score"] == 50


def test_strict_chat_accepts_verbatim_fenced_code_and_numbered_lists():
    evidence = [{"path": "backend/app.py", "content": "def list_classes():\n    sql = 'SELECT 1'\n    return render_template('classes.html', sql)"}]
    good = (
        "Hàm `list_classes` trong `backend/app.py` có nội dung sau [E1]:\n\n"
        "```python\ndef list_classes():\n    sql = 'SELECT 1'\n```\n\n"
        "Hàm này thực hiện các bước sau:\n"
        "1. Khai báo biến `sql` [E1].\n"
        "2. Gọi `render_template` [E1]."
    )
    assert verify_claim_grounding(good, evidence, strict=True)["score"] == 100

    bad_quote = (
        "Hàm `list_classes` [E1]:\n"
        "```python\ndef invented_fn():\n    return 999\n```"
    )
    assert verify_claim_grounding(bad_quote, evidence, strict=True)["score"] < 100
