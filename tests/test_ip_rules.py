from domain.ip_rules import is_external_ipv4, ip_to_mask, normalize_masks


def test_is_external_ipv4() -> None:
    assert is_external_ipv4("8.8.8.8")
    assert not is_external_ipv4("127.0.0.1")
    assert not is_external_ipv4("10.0.0.1")
    assert not is_external_ipv4("192.168.1.1")
    assert not is_external_ipv4("::1")


def test_ip_to_mask() -> None:
    assert ip_to_mask("8.8.8.8") == "8.0.0.0/8"
    assert ip_to_mask("8.8.8.8", 16) == "8.8.0.0/16"
    assert ip_to_mask("8.8.8.8", 32) == "8.8.8.8/32"


def test_normalize_masks() -> None:
    assert normalize_masks(["1.0.0.0/8", "1.0.0.0/8", "2.0.0.0/8"]) == [
        "1.0.0.0/8",
        "2.0.0.0/8",
    ]
