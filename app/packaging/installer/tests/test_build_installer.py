from __future__ import annotations

import importlib.util
import re
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
INSTALLER = HERE.parent
_spec = importlib.util.spec_from_file_location("build_installer", INSTALLER / "build_installer.py")
bi = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bi)

ISS = (INSTALLER / "coach.iss").read_text(encoding="utf-8")


def _fake_bundle(root: Path) -> Path:
    for rel in ("python/python.exe", "frontend/out/index.html", "bin/ffmpeg.exe",
                "tools/install_models.py", "config/models.yaml",
                "AI Presentation Coach.exe", "BUNDLE_MANIFEST.json"):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
    return root


def test_version_read_from_pyproject(tmp_path):
    p = tmp_path / "pyproject.toml"
    p.write_text('[project]\nname = "x"\nversion = "9.8.7"\n', encoding="utf-8")
    assert bi.read_version(p) == "9.8.7"
    assert re.fullmatch(r"\d+\.\d+\.\d+.*", bi.read_version())


def test_iscc_command_composition(tmp_path):
    cmd = bi.iscc_command("iscc", "1.2.3", tmp_path / "b", tmp_path / "o")
    assert cmd[0] == "iscc"
    assert "/DAppVersion=1.2.3" in cmd
    assert f"/DBundleDir={tmp_path / 'b'}" in cmd
    assert f"/O{tmp_path / 'o'}" in cmd
    assert cmd[-1].endswith("coach.iss")


def test_find_iscc_uses_env_roots(tmp_path):
    exe = tmp_path / "Inno Setup 6" / "ISCC.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"")
    assert bi.find_iscc({"PATH": "", "ProgramFiles(x86)": str(tmp_path)}) == exe
    assert bi.find_iscc({"PATH": ""}) is None


def test_dry_run_output(capsys, monkeypatch):
    monkeypatch.setattr(bi, "find_iscc", lambda env=None: None)
    assert bi.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    version = bi.read_version()
    assert f"version: {version}" in out
    assert "iscc: not found" in out
    assert "/DAppVersion=" + version in out
    assert f"AI-Presentation-Coach-{version}-portable.zip" in out


def test_missing_iscc_fails_clearly(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(bi, "find_iscc", lambda env=None: None)
    bundle = _fake_bundle(tmp_path / "bundle")
    rc = bi.main(["--bundle-dir", str(bundle), "--out-dir", str(tmp_path / "out")])
    assert rc != 0
    assert "iscc" in capsys.readouterr().err
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").glob("*.zip"))


def test_missing_bundle_fails(tmp_path, capsys):
    rc = bi.main(["--zip-only", "--bundle-dir", str(tmp_path / "nope"), "--out-dir", str(tmp_path / "o")])
    assert rc != 0
    assert "bundle folder not found" in capsys.readouterr().err


def test_zip_build_from_fake_bundle(tmp_path):
    bundle = _fake_bundle(tmp_path / "bundle")
    rc = bi.main(["--zip-only", "--bundle-dir", str(bundle), "--out-dir", str(tmp_path / "out")])
    assert rc == 0
    version = bi.read_version()
    z = tmp_path / "out" / f"AI-Presentation-Coach-{version}-portable.zip"
    assert z.is_file()
    root = f"AI-Presentation-Coach-{version}/"
    with zipfile.ZipFile(z) as zf:
        names = zf.namelist()
        assert names == sorted(names)
        assert f"{root}python/python.exe" in names
        assert f"{root}AI Presentation Coach.exe" in names
        assert f"{root}config/models.yaml" in names
        assert {i.date_time for i in zf.infolist()} == {bi.ZIP_STAMP}


def test_zip_is_deterministic(tmp_path):
    bundle = _fake_bundle(tmp_path / "bundle")
    a = bi.build_zip(bundle, tmp_path / "a", "1.0.0").read_bytes()
    b = bi.build_zip(bundle, tmp_path / "b", "1.0.0").read_bytes()
    assert a == b


def test_iss_static_checks():
    assert "PrivilegesRequired=lowest" in ISS
    assert "#ifndef AppVersion" in ISS and "#error" in ISS
    assert "AppVersion={#AppVersion}" in ISS
    assert "Source: \"{#BundleDir}" in ISS
    assert "{userprograms}" in ISS
    run = [ln for ln in ISS.splitlines() if ln.startswith("Filename:") and "install_models.py" in ln]
    assert len(run) == 1
    assert "postinstall" in run[0] and "skipifsilent" in run[0] and "unchecked" in run[0]
    assert "--manifest" in run[0] and "--yes" not in run[0]
    assert "CC-BY-NC-4.0" in run[0]
    forbidden = [r"[A-Za-z]:[\\/][A-Za-z]", "/Us" + "ers/", "/ho" + "me/", "One" + "Drive"]
    assert not any(re.search(pat, ISS) for pat in forbidden)
    for ln in ISS.splitlines():
        if ln.startswith("Type:") and "Name:" in ln:
            assert '"{app}\\' in ln


def _make_iscc(root, version):
    exe = root / f"Inno Setup {version}" / "ISCC.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    return exe


def test_find_iscc_prefers_7_over_6(tmp_path):
    _make_iscc(tmp_path, 6)
    seven = _make_iscc(tmp_path, 7)
    assert bi.find_iscc({"PATH": "", "ProgramFiles": str(tmp_path)}) == seven


def test_find_iscc_7_per_user_localappdata(tmp_path):
    exe = _make_iscc(tmp_path / "Programs", 7)
    assert bi.find_iscc({"PATH": "", "LOCALAPPDATA": str(tmp_path)}) == exe


def test_find_iscc_7_beats_6_across_roots(tmp_path):
    _make_iscc(tmp_path / "pf", 6)
    seven = _make_iscc(tmp_path / "la" / "Programs", 7)
    env = {"PATH": "", "ProgramFiles": str(tmp_path / "pf"), "LOCALAPPDATA": str(tmp_path / "la")}
    assert bi.find_iscc(env) == seven


def test_find_iscc_falls_back_to_6(tmp_path):
    six = _make_iscc(tmp_path, 6)
    assert bi.find_iscc({"PATH": "", "ProgramFiles(x86)": str(tmp_path)}) == six


def test_missing_iscc_message_names_6_or_7(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(bi, "find_iscc", lambda env=None: None)
    (tmp_path / "b").mkdir()
    bi.main(["--bundle-dir", str(tmp_path / "b"), "--out-dir", str(tmp_path / "o")])
    assert "Inno Setup 6 or 7" in capsys.readouterr().err


def test_variant_suffixes_artifact_names(capsys, monkeypatch):
    monkeypatch.setattr(bi, "find_iscc", lambda env=None: None)
    assert bi.main(["--dry-run", "--variant", "gpu"]) == 0
    out = capsys.readouterr().out
    version = bi.read_version() + "-gpu"
    assert f"version: {version}" in out
    assert "/DAppVersion=" + version in out
    assert f"AI-Presentation-Coach-{version}-portable.zip" in out
