from know.retrieval.hybrid_search import reciprocal_rank_fusion


def test_rrf_favors_items_ranked_high_in_both_lists():
    dense = [1, 2, 3]
    lexical = [2, 1, 4]
    fused = reciprocal_rank_fusion(dense, lexical, k=60)

    assert fused[1] > fused[3]  # appears in both, high rank
    assert fused[2] > fused[3]
    assert 4 in fused  # lexical-only hit still present
    assert 3 in fused  # dense-only hit still present


def test_rrf_empty_lists():
    assert reciprocal_rank_fusion([], [], k=60) == {}


def test_rrf_single_list_is_monotonically_decreasing():
    fused = reciprocal_rank_fusion([10, 20, 30], k=60)
    assert fused[10] > fused[20] > fused[30]
