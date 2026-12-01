import logging

import pytest

from coach.settings.keys import PROVIDERS, KeyStore, KeyStoreError, mask

SECRET = "sk-test-SECRET-1234567890abcd"


@pytest.fixture
def ks(tmp_path):
    return KeyStore(tmp_path / "appdata", use_keyring=False)


def test_blank_key_means_metrics_only(ks):
    assert ks.is_metrics_only()
    ks.set_key("openai", "   ")
    assert ks.is_metrics_only() and ks.get_secret("openai") is None
    ks.set_key("openai", SECRET)
    assert not ks.is_metrics_only()
    ks.set_key("openai", "")
    assert ks.is_metrics_only()
    ks.set_key("gemini", SECRET)
    ks.clear_key("gemini")
    assert ks.is_metrics_only()


def test_toggle_forces_metrics_only(ks):
    ks.set_key("anthropic", SECRET)
    assert not ks.is_metrics_only()
    ks.set_metrics_only(True)
    assert ks.is_metrics_only()
    assert ks.get_secret("anthropic") == SECRET  # key kept, just unused
    ks.set_metrics_only(False)
    assert not ks.is_metrics_only()
    assert KeyStore(ks.dir, use_keyring=False).metrics_only_toggle() is False


def test_key_never_in_logs_or_repr(ks, caplog):
    with caplog.at_level(logging.DEBUG):
        for p in PROVIDERS:
            ks.set_key(p, SECRET)
        ks.get_masked("openai")
        ks.ui_status()
        ks.clear_key("asr_api")
        with pytest.raises(KeyStoreError) as exc:
            ks.set_key(SECRET, SECRET)  # bad provider name must not echo anything secret
    assert SECRET not in caplog.text and "SECRET" not in caplog.text
    assert SECRET not in repr(ks) and SECRET not in str(ks)
    assert SECRET not in str(exc.value) and SECRET not in repr(exc.value)
    assert SECRET not in str(ks.ui_status())


def test_ui_getter_masks_key(ks):
    ks.set_key("openrouter", SECRET)
    assert ks.get_masked("openrouter") == "****abcd"
    assert ks.get_masked("gemini") is None
    assert SECRET not in str(ks.ui_status()) and ks.ui_status()["keys"]["openrouter"] == "****abcd"
    assert mask("abcd") == "****" and mask("ab") == "****" and mask(None) is None


def test_unknown_provider_rejected(ks):
    for fn in (ks.get_secret, ks.get_masked, ks.clear_key):
        with pytest.raises(KeyStoreError):
            fn("nope")


def test_file_lives_under_given_dir_only(ks):
    ks.set_key("openai", SECRET)
    assert (ks.dir / "keys.json").is_file()
    assert KeyStore(ks.dir, use_keyring=False).get_secret("openai") == SECRET


def test_keep_media_is_off_by_default_and_survives_a_new_store(tmp_path):
    first = KeyStore(tmp_path / "appdata", use_keyring=False)
    assert first.keep_media_toggle() is False
    first.set_keep_media(True)
    assert KeyStore(tmp_path / "appdata", use_keyring=False).keep_media_toggle() is True
    first.set_keep_media(False)
    assert KeyStore(tmp_path / "appdata", use_keyring=False).keep_media_toggle() is False


def test_keep_media_and_metrics_only_do_not_overwrite_each_other(tmp_path):
    ks = KeyStore(tmp_path / "appdata", use_keyring=False)
    ks.set_keep_media(True)
    ks.set_metrics_only(True)
    again = KeyStore(tmp_path / "appdata", use_keyring=False)
    assert again.keep_media_toggle() is True and again.metrics_only_toggle() is True
