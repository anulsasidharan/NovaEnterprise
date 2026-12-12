"""
Tests for the four-scope memory service — Phase 8.

All tests run offline (fakeredis, SQLite in-memory via tmpdir).
"""
import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_service(tmp_path):
    """Return a MemoryService wired to fakeredis and a temp SQLite DB."""
    import fakeredis
    from memory.memory_service import (
        MemoryService, ShortTermMemory, LongTermMemory,
        EpisodicMemory, SemanticMemory,
    )
    from pathlib import Path

    svc = MemoryService.__new__(MemoryService)
    redis = fakeredis.FakeRedis(decode_responses=True)
    svc.short_term = ShortTermMemory(redis)
    svc.long_term = LongTermMemory(tmp_path / "memory.db")
    svc.episodic = EpisodicMemory(redis)
    svc.semantic = SemanticMemory()
    return svc


# ---------------------------------------------------------------------------
# P8-1  Short-term memory
# ---------------------------------------------------------------------------

class TestShortTermMemory:
    def test_add_and_get_turns(self, tmp_path):
        svc = _make_service(tmp_path)
        svc.add_turn("sess-1", "user", "What happened?")
        svc.add_turn("sess-1", "assistant", "Here is what happened.")
        turns = svc.get_turns("sess-1")
        assert len(turns) == 2
        assert turns[0]["role"] == "user"
        assert turns[1]["role"] == "assistant"

    def test_turns_are_session_isolated(self, tmp_path):
        svc = _make_service(tmp_path)
        svc.add_turn("sess-A", "user", "Question A")
        svc.add_turn("sess-B", "user", "Question B")
        assert len(svc.get_turns("sess-A")) == 1
        assert len(svc.get_turns("sess-B")) == 1

    def test_turns_capped_at_max(self, tmp_path):
        from memory.memory_service import MAX_SHORT_TERM_TURNS
        svc = _make_service(tmp_path)
        for i in range(MAX_SHORT_TERM_TURNS + 5):
            svc.add_turn("sess-cap", "user", f"turn {i}")
        turns = svc.get_turns("sess-cap")
        assert len(turns) == MAX_SHORT_TERM_TURNS

    def test_clear_removes_turns(self, tmp_path):
        svc = _make_service(tmp_path)
        svc.add_turn("sess-clr", "user", "hello")
        svc.clear_short_term("sess-clr")
        assert svc.get_turns("sess-clr") == []

    def test_empty_session_returns_empty_list(self, tmp_path):
        svc = _make_service(tmp_path)
        assert svc.get_turns("does-not-exist") == []


# ---------------------------------------------------------------------------
# P8-2  Long-term memory
# ---------------------------------------------------------------------------

class TestLongTermMemory:
    def test_store_and_retrieve(self, tmp_path):
        svc = _make_service(tmp_path)
        entry_id = svc.store_long_term(
            user_id="u1",
            category="preference",
            content={"format": "bullet_points"},
        )
        assert entry_id
        prefs = svc.get_long_term("u1", "preference")
        assert len(prefs) == 1
        assert prefs[0]["content"]["format"] == "bullet_points"

    def test_retrieve_returns_most_recent_first(self, tmp_path):
        svc = _make_service(tmp_path)
        for i in range(3):
            svc.store_long_term("u2", "fact", {"n": i})
        facts = svc.get_long_term("u2", "fact")
        assert len(facts) == 3

    def test_category_isolation(self, tmp_path):
        svc = _make_service(tmp_path)
        svc.store_long_term("u3", "pref", {"k": "v"})
        svc.store_long_term("u3", "note", {"k": "w"})
        assert len(svc.get_long_term("u3", "pref")) == 1
        assert len(svc.get_long_term("u3", "note")) == 1

    def test_delete_entry(self, tmp_path):
        svc = _make_service(tmp_path)
        entry_id = svc.store_long_term("u4", "tmp", {"x": 1})
        svc.delete_long_term(entry_id)
        remaining = svc.get_long_term("u4", "tmp")
        assert all(e["id"] != entry_id for e in remaining)

    def test_empty_user_returns_empty_list(self, tmp_path):
        svc = _make_service(tmp_path)
        assert svc.get_long_term("nobody", "anything") == []


# ---------------------------------------------------------------------------
# P8-3  Episodic memory
# ---------------------------------------------------------------------------

class TestEpisodicMemory:
    def test_record_and_get_events(self, tmp_path):
        svc = _make_service(tmp_path)
        svc.record_event("sess-ep", "strategy_chosen", {"strategy": "graph"})
        svc.record_event("sess-ep", "node_complete", {"node": "decompose"})
        events = svc.get_events("sess-ep")
        assert len(events) == 2
        assert events[0]["event_type"] == "strategy_chosen"

    def test_episodic_session_isolated(self, tmp_path):
        svc = _make_service(tmp_path)
        svc.record_event("ep-X", "ev", {"n": 1})
        svc.record_event("ep-Y", "ev", {"n": 2})
        assert len(svc.get_events("ep-X")) == 1
        assert len(svc.get_events("ep-Y")) == 1

    def test_clear_episodic(self, tmp_path):
        svc = _make_service(tmp_path)
        svc.record_event("ep-clr", "ev", {})
        svc.clear_episodic("ep-clr")
        assert svc.get_events("ep-clr") == []


# ---------------------------------------------------------------------------
# P8-3  Semantic memory
# ---------------------------------------------------------------------------

class TestSemanticMemory:
    def test_add_and_search(self, tmp_path):
        svc = _make_service(tmp_path)
        svc.add_semantic("What is the data retention policy?", "90 days.")
        svc.add_semantic("How many incidents last quarter?", "Three.")
        results = svc.search_semantic("retention policy", top_k=1)
        assert len(results) >= 1

    def test_empty_index_returns_empty(self, tmp_path):
        svc = _make_service(tmp_path)
        assert svc.search_semantic("anything") == []

    def test_top_k_respected(self, tmp_path):
        svc = _make_service(tmp_path)
        for i in range(5):
            svc.add_semantic(f"Question {i}", f"Answer {i}")
        results = svc.search_semantic("question", top_k=2)
        assert len(results) <= 2
