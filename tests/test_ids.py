from know.core.ids import chunk_id, from_sqlite_id, stable_uint64, to_sqlite_id


def test_stable_uint64_is_deterministic_and_in_range():
    a = stable_uint64("foo#bar#0")
    b = stable_uint64("foo#bar#0")
    c = stable_uint64("foo#bar#1")
    assert a == b
    assert a != c
    assert 0 <= a < 2**64


def test_chunk_id_distinguishes_titles_differing_only_by_case():
    # Case-sensitive section titles must produce distinct IDs.
    a = chunk_id("EVENTOS.md", "WidgetCreated", 0)
    b = chunk_id("EVENTOS.md", "widgetCreated", 0)
    assert a != b


def test_chunk_id_deterministic_and_distinguishes_ordinal():
    id1 = chunk_id("ARCHITECTURE.md", "Stack", 0)
    id2 = chunk_id("ARCHITECTURE.md", "Stack", 0)
    id3 = chunk_id("ARCHITECTURE.md", "Stack", 1)
    id4 = chunk_id("ARCHITECTURE.md", None, 0)
    assert id1 == id2
    assert id1 != id3
    assert id1 != id4


def test_sqlite_id_roundtrip_full_uint64_range():
    values = [0, 1, 2**63 - 1, 2**63, 2**63 + 1, 2**64 - 1]
    for v in values:
        wrapped = to_sqlite_id(v)
        assert -(2**63) <= wrapped < 2**63  # fits SQLite's signed INTEGER
        assert from_sqlite_id(wrapped) == v
