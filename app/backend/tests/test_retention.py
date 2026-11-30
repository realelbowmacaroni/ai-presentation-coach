import pytest

from coach.storage.retention import (
    RetentionError,
    purge_after_extraction,
    purge_on_exit,
    startup_sweep,
)


@pytest.fixture
def upload(tmp_path):
    d = tmp_path / "uploads"
    d.mkdir()
    return d


def make(upload, name="s1"):
    d = upload / name
    (d / "frames").mkdir(parents=True)
    video = d / "video.mp4"
    video.write_bytes(b"x")
    (d / "frames" / "f1.jpg").write_bytes(b"y")
    return d, video


def test_deletes_raw_media_after_extraction(upload):
    d, video = make(upload)
    removed = purge_after_extraction([video, d / "frames"], upload)
    assert len(removed) == 2 and not video.exists() and not (d / "frames").exists()
    assert purge_after_extraction([video], upload) == []  # already gone: no error


def test_deletes_on_failure(upload):
    d, video = make(upload)
    with pytest.raises(RuntimeError), purge_on_exit([video, d / "frames"], upload):
        raise RuntimeError("extraction failed")
    assert not video.exists() and not (d / "frames").exists()


def test_deletes_on_success_via_context(upload):
    _, video = make(upload)
    with purge_on_exit([video], upload):
        assert video.exists()
    assert not video.exists()


def test_refuses_path_outside_upload_dir(upload, tmp_path):
    _, video = make(upload)
    outside = tmp_path / "keep.txt"
    outside.write_text("keep")
    with pytest.raises(RetentionError):
        purge_after_extraction([video, outside], upload)
    assert outside.exists() and video.exists()  # nothing deleted on refusal
    with pytest.raises(RetentionError):
        purge_after_extraction([upload / ".." / "keep.txt"], upload)
    with pytest.raises(RetentionError):
        purge_after_extraction([upload], upload)
    with pytest.raises(RetentionError):
        purge_on_exit([outside], upload).__enter__()
    assert outside.exists()


def test_startup_sweep_removes_orphans(upload, tmp_path):
    make(upload, "a")
    make(upload, "b")
    (upload / "stray.tmp").write_bytes(b"z")
    other = tmp_path / "other.txt"
    other.write_text("keep")
    assert len(startup_sweep(upload)) == 3
    assert list(upload.iterdir()) == [] and upload.exists() and other.exists()
    assert startup_sweep(tmp_path / "missing") == []
