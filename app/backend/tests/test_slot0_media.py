import shutil
import subprocess
import wave

import pytest

from coach.analyzers.slot0_media import (
    FFmpegDemuxer,
    FFmpegNotFoundError,
    MediaError,
    NoAudioStreamError,
    NoVideoStreamError,
    parse_probe,
    read_wav,
)
from coach.slots import Slot0Demuxer

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
needs_ffmpeg = pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg/ffprobe not on PATH")


def _make_clip(path, audio=True, video=True, secs=1):
    args = ["ffmpeg", "-y", "-loglevel", "error"]
    if video:
        args += ["-f", "lavfi", "-i", f"testsrc=size=64x48:rate=10:duration={secs}"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={secs}"]
    if video:
        args += ["-pix_fmt", "yuv420p"]
    args += [str(path)]
    subprocess.run(args, check=True, capture_output=True)


def test_adapter_satisfies_slot0_protocol():
    assert isinstance(FFmpegDemuxer(), Slot0Demuxer)


def test_parse_probe_detects_streams():
    probe = {
        "streams": [
            {
                "codec_type": "video",
                "avg_frame_rate": "30000/1001",
                "r_frame_rate": "30/1",
                "disposition": {"attached_pic": 0},
            },
            {"codec_type": "audio"},
        ],
        "format": {"duration": "12.5"},
    }
    info = parse_probe(probe)
    assert info["has_audio"] and info["has_video"]
    assert info["duration_s"] == 12.5
    assert info["fps"] == pytest.approx(29.97, abs=0.01)
    assert not parse_probe({"streams": [{"codec_type": "audio"}]})["has_video"]


def test_cover_art_is_not_a_video_stream():
    probe = {"streams": [{"codec_type": "video", "disposition": {"attached_pic": 1}}]}
    assert not parse_probe(probe)["has_video"]


def test_read_wav_normalises_to_floats(tmp_path):
    p = tmp_path / "a.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((16384).to_bytes(2, "little", signed=True) * 8000)
    clip = read_wav(p)
    assert clip.sample_rate == 16000
    assert clip.duration_s == pytest.approx(0.5)
    assert clip.samples[0] == pytest.approx(0.5)


def test_missing_ffmpeg_is_a_clear_error(tmp_path):
    f = tmp_path / "x.mp4"
    f.write_bytes(b"x")
    d = FFmpegDemuxer(ffprobe=str(tmp_path / "nope"))
    with pytest.raises(FFmpegNotFoundError):
        d.demux(str(f))


def test_missing_file_raises(tmp_path):
    with pytest.raises(MediaError):
        FFmpegDemuxer().demux(str(tmp_path / "absent.mp4"))


@needs_ffmpeg
def test_demux_produces_wav_and_frames(tmp_path):
    clip = tmp_path / "c.mp4"
    _make_clip(clip)
    with FFmpegDemuxer() as d:
        r = d.demux(str(clip))
        assert r.audio.sample_rate == 16000
        assert r.audio.duration_s == pytest.approx(1.0, abs=0.1)
        assert r.duration_s == pytest.approx(1.0, abs=0.2)
        assert r.frame_fps == pytest.approx(10.0)
        assert len(r.frames) == 10
        assert r.frames[1].t == pytest.approx(0.1)
        assert d.frame_path(r.frames[0]).is_file()
        assert d.wav_path.is_file()
        tmp = d.wav_path.parent
    assert not tmp.exists()


@needs_ffmpeg
def test_demux_samples_and_downscales_frames(tmp_path):
    clip = tmp_path / "c.mp4"
    _make_clip(clip, secs=2)
    with FFmpegDemuxer(sample_fps=5, max_height=24) as d:
        r = d.demux(str(clip))
        assert r.frame_fps == pytest.approx(5.0)
        assert len(r.frames) == pytest.approx(10, abs=1)
        assert r.frames[1].t == pytest.approx(0.2)
        import struct

        data = d.frame_path(r.frames[0]).read_bytes()
        # JPEG SOF0 marker: height is the 2 bytes after the precision byte
        sof = data.index(b"\xff\xc0")
        height = struct.unpack(">H", data[sof + 5 : sof + 7])[0]
        assert height == 24


def test_sampling_options_ignore_non_positive_values():
    d = FFmpegDemuxer(sample_fps=0, max_height=-1)
    assert d.sample_fps is None and d.max_height is None


@needs_ffmpeg
def test_no_audio_stream_raises(tmp_path):
    clip = tmp_path / "silent.mp4"
    _make_clip(clip, audio=False)
    with pytest.raises(NoAudioStreamError):
        FFmpegDemuxer().demux(str(clip))


@needs_ffmpeg
def test_no_video_stream_raises(tmp_path):
    clip = tmp_path / "a.m4a"
    _make_clip(clip, video=False)
    with pytest.raises(NoVideoStreamError):
        FFmpegDemuxer().demux(str(clip))
    r = FFmpegDemuxer(require_video=False).demux(str(clip))
    assert r.frames == ()
