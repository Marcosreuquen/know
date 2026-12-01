from know.retrieval.query_analysis import analyze_query, tokenize


def test_tokenize_keeps_hyphenated_identifiers_intact():
    assert tokenize("evento widget-created ahora") == ["evento", "widget-created", "ahora"]


def _df_from(counts: dict[str, int]):
    return lambda term: counts.get(term, 0)


def test_stopwords_are_dropped_regardless_of_corpus_frequency():
    # Regression: "quién" is rare in a docs corpus (nobody writes it), so by
    # frequency alone it looks maximally specific — exactly backwards. Must be
    # filtered as a stopword before frequency ever gets a vote.
    df = _df_from({"quién": 1, "consume": 500, "widget-created": 10})
    result = analyze_query(
        "quién consume widget-created",
        document_frequency=df,
        corpus_size=1000,
        specific_max_df_ratio=0.02,
    )
    assert "quién" not in result.content_terms
    assert "consume" in result.content_terms
    assert "widget-created" in result.content_terms


def test_all_stopword_query_falls_back_to_raw_tokens():
    df = _df_from({})
    result = analyze_query(
        "el la de", document_frequency=df, corpus_size=100, specific_max_df_ratio=0.02
    )
    assert result.content_terms == ["el", "la", "de"]


def test_specific_terms_are_the_low_document_frequency_content_terms():
    df = _df_from({"consume": 500, "evento": 200, "widget-created": 10, "microservicio": 900})
    result = analyze_query(
        "consume el evento widget-created de un microservicio",
        document_frequency=df,
        corpus_size=1000,
        specific_max_df_ratio=0.02,
    )
    assert result.specific_terms == ["widget-created"]
    assert "consume" in result.content_terms  # still in the general channel
    assert "microservicio" in result.content_terms


def test_empty_corpus_yields_no_specific_terms():
    result = analyze_query(
        "algo", document_frequency=_df_from({}), corpus_size=0, specific_max_df_ratio=0.02
    )
    assert result.content_terms == ["algo"]
    assert result.specific_terms == []


def test_analyzed_query_is_falsy_when_empty():
    from know.retrieval.query_analysis import AnalyzedQuery

    assert not AnalyzedQuery(content_terms=[], specific_terms=[])
    assert AnalyzedQuery(content_terms=["x"], specific_terms=[])
