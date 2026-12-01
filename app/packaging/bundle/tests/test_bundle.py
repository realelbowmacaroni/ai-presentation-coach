import hashlib
import importlib.util
import json
import urllib.request
import zipfile
from pathlib import Path

import pytest

BUNDLE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bundle_script", BUNDLE / "bundle.py")
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)


def test_verify_pass_and_fail(tmp_path):
    f = tmp_path / "a.bin"
    f.write_bytes(b"hello")
    digest = hashlib.sha256(b"hello").hexdigest()
    assert bundle.verify_file(f, digest) == digest
    with pytest.raises(bundle.BundleError):
        bundle.verify_file(f, "0" * 64)
    assert not f.exists()  # deleted on mismatch


def test_md5_fallback(tmp_path):
    f = tmp_path / "a.bin"
    f.write_bytes(b"hello")
    assert bundle.verify_file(f, None, hashlib.md5(b"hello").hexdigest())
    with pytest.raises(bundle.BundleError):
        bundle.verify_file(f, None, "0" * 32)
    g = tmp_path / "b.bin"
    g.write_bytes(b"x")
    with pytest.raises(bundle.BundleError):
        bundle.verify_file(g, None, None)


def test_pins_complete():
    pins = bundle.load_pins()
    for key in ("python", "ffmpeg"):
        pin = pins[key]
        assert pin["url"].startswith("https://") and pin["version"]
        if pin["sha256"] is None:
            assert pin["sha256_reason"] and pin["md5"]
        else:
            assert len(pin["sha256"]) == 64
    assert "/download/latest/" not in pins["ffmpeg"]["url"]


def test_patch_pth():
    src = "python312.zip\r\n.\r\n\r\n# Uncomment to run site.main() automatically\r\n#import site\r\n"
    out = bundle.patch_pth(src)
    lines = out.splitlines()
    assert "Lib\\site-packages" in lines
    assert lines.count("import site") == 1
    assert "#import site" not in lines
    assert bundle.patch_pth(out).splitlines().count("Lib\\site-packages") == 1


def test_dry_run_no_network_no_writes(monkeypatch, tmp_path, capsys):
    def boom(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    out = tmp_path / "out"
    rc = bundle.main(["--dry-run", "--out", str(out), "--cache-dir", str(tmp_path / "c")])
    text = capsys.readouterr().out
    assert rc == 0
    for n in range(1, 11):
        assert f"\n{n}. " in "\n" + text
    pins = bundle.load_pins()
    assert pins["python"]["url"] in text and pins["ffmpeg"]["url"] in text
    assert "pip" in text and "install_models.py" in text
    assert not out.exists() and not (tmp_path / "c").exists()


def test_offline_missing_cache_fails(tmp_path):
    pin = bundle.load_pins()["python"]
    with pytest.raises(bundle.BundleError):
        bundle.fetch(pin, tmp_path, offline=True)


def test_write_manifest(tmp_path):
    path = bundle.write_manifest(tmp_path, {"x": 1}, {"ffmpeg_exe": "ab"}, 2048, [])
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["models_bundled"] is False and data["total_size_bytes"] == 2048
    assert data["sha256"]["ffmpeg_exe"] == "ab" and "install_models.py" in data["models_note"]


def test_copy_launcher_present(tmp_path):
    src = tmp_path / "launcher"
    (src / "build").mkdir(parents=True)
    (src / "coach_launcher.py").write_text("x", encoding="utf-8")
    (src / "build" / bundle.LAUNCHER_EXE).write_bytes(b"exe")
    out = tmp_path / "out"
    out.mkdir()
    assert bundle.copy_launcher(out, src) == {"script": True, "exe": True}
    assert (out / "launcher" / "coach_launcher.py").is_file()
    assert (out / bundle.LAUNCHER_EXE).read_bytes() == b"exe"


def test_copy_launcher_missing_warns(tmp_path, capsys):
    out = tmp_path / "out"
    out.mkdir()
    assert bundle.copy_launcher(out, tmp_path / "nope") == {"script": False, "exe": False}
    assert "WARNING" in capsys.readouterr().out
    assert not (out / "launcher").exists()


def test_copy_launcher_script_only(tmp_path):
    src = tmp_path / "launcher"
    src.mkdir()
    (src / "coach_launcher.py").write_text("x", encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    assert bundle.copy_launcher(out, src) == {"script": True, "exe": False}


def test_copy_thresholds_to_python_config(tmp_path):
    src = tmp_path / "thresholds.yaml"
    src.write_text("a: 1\n", encoding="utf-8")
    out = tmp_path / "out"
    rel = bundle.copy_thresholds(out, src)
    assert rel == "python/config/thresholds.yaml"
    assert (out / "python" / "config" / "thresholds.yaml").read_text(encoding="utf-8") == "a: 1\n"


def test_copy_thresholds_missing_raises(tmp_path):
    with pytest.raises(bundle.BundleError):
        bundle.copy_thresholds(tmp_path / "out", tmp_path / "nope.yaml")


def test_real_thresholds_source_exists():
    assert bundle.THRESHOLDS_YAML.is_file()


def test_dry_run_mentions_thresholds(tmp_path, capsys):
    bundle.main(["--dry-run", "--out", str(tmp_path / "o"), "--cache-dir", str(tmp_path / "c")])
    text = capsys.readouterr().out.replace("/", "\\")
    assert "python\\config\\thresholds.yaml" in text


def test_manifest_lists_config_files(tmp_path):
    path = bundle.write_manifest(tmp_path, {}, {}, 1, [], None, ["python/config/thresholds.yaml"])
    assert json.loads(path.read_text(encoding="utf-8"))["config_files"] == [
        "python/config/thresholds.yaml"
    ]


def test_pip_install_uses_no_compile(tmp_path):
    pins = bundle.load_pins()
    cmds = bundle.pip_commands(pins, tmp_path / "w", tmp_path / "sp", tmp_path / "be")
    installs = [c for c in cmds if "install" in c]
    assert installs and all("--no-compile" in c and "--target" in c for c in installs)


def _fake_ffmpeg_zip(tmp_path, ff):
    import zipfile

    z = tmp_path / "ff.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr(ff["exe_member"], b"fake-ffmpeg")
        zf.writestr(ff["ffprobe_member"], b"fake-ffprobe")
        zf.writestr(ff["license_member"], "license")
    return z


def test_pins_have_ffprobe_member_next_to_ffmpeg():
    ff = bundle.load_pins()["ffmpeg"]
    top = ff["exe_member"].rsplit("/bin/", 1)[0]
    assert ff["ffprobe_member"] == top + "/bin/ffprobe.exe"


def test_extract_ffmpeg_writes_both_binaries_with_hashes(tmp_path):
    ff = bundle.load_pins()["ffmpeg"]
    z = _fake_ffmpeg_zip(tmp_path, ff)
    hashes = bundle.extract_ffmpeg(z, tmp_path / "bin", ff)
    assert (tmp_path / "bin" / "ffmpeg.exe").read_bytes() == b"fake-ffmpeg"
    assert (tmp_path / "bin" / "ffprobe.exe").read_bytes() == b"fake-ffprobe"
    assert (tmp_path / "bin" / "ffmpeg-LICENSE.txt").is_file()
    assert hashes["ffprobe.exe"] == hashlib.sha256(b"fake-ffprobe").hexdigest()
    assert hashes["ffmpeg.exe"] == hashlib.sha256(b"fake-ffmpeg").hexdigest()


def test_extract_ffmpeg_missing_ffprobe_member_raises(tmp_path):
    ff = dict(bundle.load_pins()["ffmpeg"])
    z = _fake_ffmpeg_zip(tmp_path, ff)
    ff["ffprobe_member"] = "nope/bin/ffprobe.exe"
    with pytest.raises(KeyError):
        bundle.extract_ffmpeg(z, tmp_path / "bin", ff)


def test_dry_run_mentions_ffprobe(tmp_path, capsys):
    bundle.main(["--dry-run", "--out", str(tmp_path / "o"), "--cache-dir", str(tmp_path / "c")])
    text = capsys.readouterr().out
    assert "ffprobe.exe" in text


def test_pip_commands_install_pinned_pywebview(tmp_path):
    pins = bundle.load_pins()
    ui = pins["launcher"]
    assert all("==" in p for p in ui["packages"] + ui["build_from_source"])
    cmds = bundle.pip_commands(pins, tmp_path / "w", tmp_path / "sp", tmp_path / "be")
    flat = [" ".join(c) for c in cmds]
    build = next(i for i, c in enumerate(flat) if "wheel" in cmds[flat.index(c)] and "proxy_tools==0.1.0" in c)
    inst = next(i for i, c in enumerate(flat) if "pywebview==6.2.1" in c)
    assert build < inst
    assert "--only-binary=:all:" in cmds[inst] and "--find-links" in cmds[inst]
    assert "--target" in cmds[inst] and "--no-compile" in cmds[inst]


def test_locked_coach_install_is_local_wheel_only(monkeypatch, tmp_path):
    (tmp_path / "requirements.lock").write_text("")
    monkeypatch.setattr(bundle, "HERE", tmp_path)
    pins = bundle.load_pins()
    wheels = tmp_path / "w"
    cmds = bundle.pip_commands(pins, wheels, tmp_path / "sp", tmp_path / "be")
    lock_i = next(i for i, c in enumerate(cmds) if "-r" in c)
    coach_i = next(i for i, c in enumerate(cmds) if "install" in c and c[-1] == "coach")
    assert lock_i < coach_i
    coach = cmds[coach_i]
    assert "--no-index" in coach and "--no-deps" in coach
    assert coach[coach.index("--find-links") + 1] == str(wheels)


def test_batch_launcher_passes_loopback_allowed_hosts():
    assert "allowed_hosts=a.LOOPBACK_HOSTS" in bundle.LAUNCHER
    assert "a.create_app(static_dir=" in bundle.LAUNCHER


CONT = " \\\n    "  # a lock entry's line continuation before its --hash line
LOCK_SAMPLE = (
    "# header\n"
    f"tokenizers==0.23.3{CONT}--hash=sha256:aaa\n"
    f"torch==2.15.0{CONT}--hash=sha256:bbb\n"
    f"tqdm==4.70.1{CONT}--hash=sha256:ccc\n"
)


def test_gpu_lock_swaps_only_torch():
    gpu = bundle.load_pins()["gpu"]
    text = bundle.gpu_lock_text(LOCK_SAMPLE, gpu)
    assert "torch==2.15.0" not in text and "sha256:bbb" not in text
    assert f"tokenizers==0.23.3{CONT}--hash=sha256:aaa\n" in text
    assert f"tqdm==4.70.1{CONT}--hash=sha256:ccc\n" in text
    assert text.endswith(f"{gpu['requirement']}{CONT}--hash=sha256:{gpu['sha256']}\n")


def test_gpu_lock_requires_a_torch_entry():
    with pytest.raises(bundle.BundleError):
        bundle.gpu_lock_text(f"tqdm==4.70.1{CONT}--hash=sha256:ccc\n", bundle.load_pins()["gpu"])


def test_gpu_pin_matches_locked_torch_version():
    pins = bundle.load_pins()
    lock = (BUNDLE / pins["backend"]["lock_file"]).read_text(encoding="utf-8")
    locked = next(line.split("==")[1].split()[0] for line in lock.splitlines() if line.startswith("torch=="))
    req = pins["gpu"]["requirement"]
    assert f"/torch-{locked}%2Bcu" in req and req.endswith("-cp312-cp312-win_amd64.whl")
    assert len(pins["gpu"]["sha256"]) == 64


def test_pip_commands_use_the_given_gpu_lock(tmp_path):
    lock = tmp_path / bundle.GPU_LOCK_NAME
    cmds = bundle.pip_commands(bundle.load_pins(), tmp_path / "w", tmp_path / "sp", tmp_path / "be", lock)
    inst = next(c for c in cmds if "-r" in c)
    assert inst[inst.index("-r") + 1] == str(lock) and "--no-deps" in inst


def test_dry_run_gpu_plan_writes_nothing(tmp_path, capsys):
    cache = tmp_path / "cache"
    assert bundle.main(["--dry-run", "--gpu", "--cache-dir", str(cache), "--out", str(tmp_path / "o")]) == 0
    out = capsys.readouterr().out
    assert bundle.GPU_LOCK_NAME in out and "cu132" in out
    assert not cache.exists()


def test_extract_cublas_puts_dlls_in_ctranslate2(tmp_path):
    pin = bundle.load_pins()["gpu"]["ctranslate2_cublas"]
    wheel = tmp_path / "cublas.whl"
    with zipfile.ZipFile(wheel, "w") as zf:
        for member in pin["members"]:
            zf.writestr(member, b"dll:" + member.encode())
        zf.writestr(pin["license_member"], "license")
    sp = tmp_path / "sp"
    (sp / pin["dest"]).mkdir(parents=True)
    hashes = bundle.extract_cublas(wheel, sp, pin)
    for member in pin["members"]:
        name = member.rsplit("/", 1)[-1]
        assert (sp / pin["dest"] / name).read_bytes() == b"dll:" + member.encode()
        assert len(hashes[name]) == 64
    assert (sp / pin["dest"] / "cublas-LICENSE.txt").read_text() == "license"


def test_extract_cublas_needs_ctranslate2_installed(tmp_path):
    pin = bundle.load_pins()["gpu"]["ctranslate2_cublas"]
    with pytest.raises(bundle.BundleError):
        bundle.extract_cublas(tmp_path / "missing.whl", tmp_path / "sp", pin)


def test_cublas_pin_is_cuda12_and_hashed():
    cb = bundle.load_pins()["gpu"]["ctranslate2_cublas"]
    assert "nvidia_cublas_cu12-" in cb["url"] and cb["url"].endswith("-win_amd64.whl")
    assert len(cb["sha256"]) == 64
    assert {m.rsplit("/", 1)[-1] for m in cb["members"]} == {"cublas64_12.dll", "cublasLt64_12.dll"}
