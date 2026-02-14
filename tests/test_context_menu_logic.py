from integrations.config_updater import read_allowed_ips, clear_allowed_ips

def test_read_allowed_ips(tmp_path):
    conf_file = tmp_path / "test.conf"
    conf_file.write_text("[Interface]\nPrivateKey = ...\n\n[Peer]\nPublicKey = ...\nAllowedIPs = 10.0.0.1/32, 192.168.1.0/24\nEndpoint = ...\n", encoding="utf-8")
    
    result = read_allowed_ips(conf_file)
    assert result == "AllowedIPs = 10.0.0.1/32, 192.168.1.0/24"

def test_read_allowed_ips_empty(tmp_path):
    conf_file = tmp_path / "test_empty.conf"
    conf_file.write_text("[Interface]\n\n[Peer]\nAllowedIPs =\n", encoding="utf-8")
    
    result = read_allowed_ips(conf_file)
    assert result == "AllowedIPs ="

def test_read_allowed_ips_missing_file(tmp_path):
    conf_file = tmp_path / "missing.conf"
    result = read_allowed_ips(conf_file)
    assert result is None

def test_clear_allowed_ips(tmp_path):
    conf_file = tmp_path / "test_clear.conf"
    content = "[Interface]\n\n[Peer]\nAllowedIPs = 10.0.0.1/32\nEndpoint = ...\n"
    conf_file.write_text(content, encoding="utf-8")
    
    changed = clear_allowed_ips(conf_file)
    assert changed is True
    
    new_content = conf_file.read_text(encoding="utf-8")
    assert "AllowedIPs =" in new_content
    assert "AllowedIPs = 10.0.0.1/32" not in new_content
    
    # Check exact line
    lines = new_content.splitlines()
    assert "AllowedIPs =" in [line.strip() for line in lines]

    # Test idempotency
    changed_again = clear_allowed_ips(conf_file)
    assert changed_again is False

def test_clear_allowed_ips_no_peer(tmp_path):
    conf_file = tmp_path / "test_no_peer.conf"
    conf_file.write_text("[Interface]\n", encoding="utf-8")
    changed = clear_allowed_ips(conf_file)
    assert changed is False
