import ipaddress


def is_external_ipv4(ip_value: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_value)
    except ValueError:
        return False
    if ip.version != 4:
        return False
    if ip.is_loopback or ip.is_unspecified or ip.is_link_local or ip.is_private:
        return False
    return True


def ip_to_mask(ip_value: str, prefix: int = 8) -> str:
    ip = ipaddress.ip_address(ip_value)
    if ip.version != 4:
        raise ValueError("IPv4 required")
    if prefix not in {8, 16, 24, 32}:
        raise ValueError("Unsupported prefix")
    octets = str(ip).split(".")
    if prefix == 8:
        return f"{octets[0]}.0.0.0/8"
    if prefix == 16:
        return f"{octets[0]}.{octets[1]}.0.0/16"
    if prefix == 24:
        return f"{octets[0]}.{octets[1]}.{octets[2]}.0/24"
    return f"{octets[0]}.{octets[1]}.{octets[2]}.{octets[3]}/32"


def normalize_masks(masks: list[str]) -> list[str]:
    unique = set(mask.strip() for mask in masks if mask.strip())
    return sorted(unique)
