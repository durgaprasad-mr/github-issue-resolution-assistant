from engine import Index, load, normalize_text, search_text


def test_normalize_strips_stack_trace_noise():
    text = normalize_text(
        "Traceback File /home/user/app/main.py line 42 at 0x7f2a "
        "flask.exceptions.HTTPException 413"
    )
    assert "/home/user" not in text
    assert "0x7f2a" not in text
    assert "HTTPException" in text
    assert "413" in text


def test_concept_expansion():
    assert "rate limit" in search_text("got 429 too many requests")
    assert "permission" in search_text("403 Forbidden")


def test_search_finds_upload_issue_with_evidence():
    out = Index(load()).search(
        "My file is refused because it is too big. "
        "Where can I raise the maximum allowed upload?",
        "Reranked hybrid",
    )
    assert out["matches"][0]["id"].endswith("#6165")
    assert out["supported"] is True
    assert 0 < out["confidence"] <= 1


def test_unrelated_query_abstains():
    out = Index(load()).search(
        "quantum chromodynamics lattice gauge simulation", "Reranked hybrid"
    )
    assert out["supported"] is False
