from app.intelligence import Candidate, rank_candidates, verify_claim_grounding, citation_ids_valid
from app.website_agent import route_question


def test_exact_path_wins_symbol_tie():
    matches = rank_candidates("src/orders.py", [
        Candidate("a", "tests/orders.py", "orders", "src"),
        Candidate("b", "src/orders.py", "orders", "tests"),
    ])
    assert matches[0].id == "b"


def test_inline_path_must_match_cited_range():
    blocks = [{"path":"src/orders.py","line_start":5,"line_end":7,"content":"count = 42"}]
    def verify(ref):
        return verify_claim_grounding(f"Xem {ref} [E1].",blocks,strict=True)["score"]
    assert verify("src/orders.py:5-7") == 100
    assert verify("src/orders.py:42") == 0
    assert verify("src/orders.py#L5-L8") == 0
    assert verify("other.py:6") == 0
    assert not citation_ids_valid("[E"+"1"*5000+"]",1)


def test_navigation_requires_direct_command_and_project():
    for label, target in (("lộ trình đọc mã","reading"),("kiến trúc hệ thống","architecture"),
                          ("ghi chú","handoff"),("sơ đồ phụ thuộc","dependencies")):
        command = "Mở "+label
        assert route_question(command,"auto",True,True)["action"] == target
        assert route_question(command,"auto",True,True)["auto_navigate"]
        assert not route_question(command,"auto",False,True)["auto_navigate"]
        assert not route_question("đừng mở "+label,"auto",True,True)


def test_transport_rejects_truncated_sse_and_closes_connection(monkeypatch):
    import httpx
    import pytest
    from app.llm.openai_compatible import OpenAICompatibleClient

    frames = [b'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n']
    responses = []
    def respond(request):
        response = httpx.Response(200, content=b"".join(frames))
        responses.append(response)
        return response

    real_client = httpx.Client
    monkeypatch.setattr(httpx,"Client",lambda **opts: real_client(transport=httpx.MockTransport(respond),**opts))
    client = OpenAICompatibleClient("http://127.0.0.1:11438/v1","","archaeologist:upgrade")
    with pytest.raises(RuntimeError,match="Incomplete"):
        list(client.chat([],stream=True))
    assert responses[-1].is_closed
    frames.append(b"data: [DONE]\n\n")
    assert "".join(client.chat([],stream=True))=="partial"
