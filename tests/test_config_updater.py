from pathlib import Path

from integrations.config_updater import ensure_conf_file, replace_allowed_ips, update_allowed_ips


def test_update_allowed_ips_existing_peer(tmp_path: Path) -> None:
    conf = tmp_path / "a.conf"
    conf.write_text("[Peer]\nAllowedIPs = 1.0.0.0/8\n", encoding="utf-8")
    changed, added = update_allowed_ips(conf, {"2.0.0.0/8"})
    assert changed is True
    assert added == 1
    content = conf.read_text(encoding="utf-8")
    assert "1.0.0.0/8" in content
    assert "2.0.0.0/8" in content


def test_update_allowed_ips_insert(tmp_path: Path) -> None:
    conf = tmp_path / "b.conf"
    conf.write_text("[Peer]\nPublicKey = abc\n", encoding="utf-8")
    changed, added = update_allowed_ips(conf, {"3.0.0.0/8"})
    assert changed is True
    assert added == 1
    content = conf.read_text(encoding="utf-8")
    assert "AllowedIPs = 3.0.0.0/8" in content


def test_ensure_conf_file(tmp_path: Path) -> None:
    conf = tmp_path / "c.conf"
    ensure_conf_file(conf)
    content = conf.read_text(encoding="utf-8")
    assert "[Peer]" in content


def test_replace_allowed_ips_removes(tmp_path: Path) -> None:
    conf = tmp_path / "d.conf"
    conf.write_text("[Peer]\nAllowedIPs = 1.0.0.0/8, 2.0.0.0/8\n", encoding="utf-8")
    changed, added, removed = replace_allowed_ips(conf, {"2.0.0.0/8"})
    assert changed is True
    assert added == set()
    assert removed == {"1.0.0.0/8"}
    content = conf.read_text(encoding="utf-8")
    assert "2.0.0.0/8" in content
    assert "1.0.0.0/8" not in content
