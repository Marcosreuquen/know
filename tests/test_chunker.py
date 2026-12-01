from know.ingestion.chunker import approx_token_count, cap_text


def test_cap_text_returns_whole_text_if_under_limit():
    text = "one two three"
    assert cap_text(text, max_tokens=10) == [text]


def test_cap_text_splits_on_paragraph_boundaries():
    p1 = " ".join(["w"] * 5)
    p2 = " ".join(["x"] * 5)
    p3 = " ".join(["y"] * 5)
    text = f"{p1}\n\n{p2}\n\n{p3}"

    parts = cap_text(text, max_tokens=7)

    assert len(parts) > 1
    for part in parts:
        assert approx_token_count(part) <= 10  # paragraphs stay intact, no mid-paragraph cut
    assert "".join(parts).count("w") == 5
    assert "".join(parts).count("y") == 5


def test_cap_text_hard_splits_a_single_oversized_paragraph():
    text = " ".join(f"word{i}" for i in range(50))
    parts = cap_text(text, max_tokens=10)
    assert len(parts) == 5
    for part in parts:
        assert approx_token_count(part) <= 10
    # nothing lost
    assert sum(approx_token_count(p) for p in parts) == 50
