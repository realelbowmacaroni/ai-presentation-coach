import sqlite3

import pytest

from coach.schemas import Event, SessionRecord, ShadowRating
from coach.storage.store import EventStore, default_db_path


def ev(i, metric="S1", shadows=()):
    return Event(
        id=f"e{i}", metric=metric, t_start=i, t_end=i + 1, value={"wpm": 120 + i},
        evidence_tier="E4", pipeline_version="0.1.0", config_hash="sha256:abc",
        shadow_ratings=list(shadows),
    )


@pytest.fixture
def store(tmp_path):
    s = EventStore(tmp_path / "t.db")
    yield s
    s.close()


def test_roundtrip_events(store):
    store.create_run("r1", "0.1.0", "sha256:abc", "deck", "Class")
    events = [ev(0), ev(1, "S2"), ev(2)]
    assert store.insert_events("r1", events) == 3
    assert store.list_events("r1") == events
    assert [e.id for e in store.list_events("r1", metric="S1")] == ["e0", "e2"]
    assert store.list_events("other") == []
    assert store.get_run("nope") is None


def test_pipeline_version_and_config_hash_stored(store):
    store.create_run("r1", "0.1.0", "sha256:abc", "voice_only", "Pitch")
    store.insert_events("r1", [ev(0)])
    run = store.get_run("r1")
    assert (run.pipeline_version, run.config_hash) == ("0.1.0", "sha256:abc")
    assert run.talk_type == "voice_only" and run.overall_score is None
    assert run.events[0].pipeline_version == "0.1.0"
    assert store.list_runs() == ["r1"]


def test_default_read_excludes_shadow_ratings(store):
    sr = ShadowRating(area="organization", score=3)
    rec = SessionRecord(
        session_id="r1", pipeline_version="0.1.0", config_hash="h", talk_type="deck",
        context="Class", events=[ev(0, shadows=[sr])], shadow_ratings=[sr],
    )
    store.save_session(rec)
    assert store.get_run("r1").shadow_ratings == []
    assert all(e.shadow_ratings == [] for e in store.list_events("r1"))
    assert store.internal_shadow_ratings("r1") == [sr, sr]
    store.delete_run("r1")
    assert store.internal_shadow_ratings("r1") == []


def test_duplicate_event_id_rejected(store):
    store.create_run("r1", "v", "h", "deck", "c")
    store.insert_events("r1", [ev(0)])
    with pytest.raises(sqlite3.IntegrityError):
        store.insert_events("r1", [ev(0)])


def test_default_path_is_user_dir_not_repo():
    assert default_db_path().name == "coach.db"
