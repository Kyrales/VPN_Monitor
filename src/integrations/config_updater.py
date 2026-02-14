from __future__ import annotations

from pathlib import Path


def ensure_conf_file(path: Path) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[Interface]\n\n[Peer]\nAllowedIPs = \n", encoding="utf-8")


def update_allowed_ips(path: Path, new_masks: set[str], priority_masks: set[str] | None = None) -> tuple[bool, int]:
    ensure_conf_file(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    peer_start = None
    peer_end = None
    for idx, line in enumerate(lines):
        if line.strip().lower() == "[peer]":
            peer_start = idx
            continue
        if peer_start is not None and line.strip().startswith("[") and line.strip().endswith("]"):
            peer_end = idx
            break
    if peer_start is None:
        lines.append("[Peer]")
        lines.append("AllowedIPs = ")
        peer_start = len(lines) - 2
        peer_end = len(lines)
    if peer_end is None:
        peer_end = len(lines)

    allowed_idx = None
    public_key_idx = None
    for idx in range(peer_start + 1, peer_end):
        stripped = lines[idx].strip()
        if stripped.lower().startswith("allowedips"):
            allowed_idx = idx
        if stripped.lower().startswith("publickey"):
            public_key_idx = idx

    existing_masks: list[str] = []
    if allowed_idx is not None:
        parts = lines[allowed_idx].split("=", 1)
        if len(parts) == 2:
            existing_masks = [p.strip() for p in parts[1].split(",") if p.strip()]

    if priority_masks is None:
        priority_masks = set()

    all_unique = set(existing_masks) | new_masks | priority_masks
    p_list = sorted([m for m in all_unique if m in priority_masks])
    r_list = sorted([m for m in all_unique if m not in priority_masks])
    merged_masks = p_list + r_list

    added = len(all_unique - set(existing_masks))

    new_line = "AllowedIPs = " + ", ".join(merged_masks)
    if allowed_idx is not None:
        if lines[allowed_idx] == new_line:
            return False, 0
        lines[allowed_idx] = new_line
    else:
        insert_at = peer_end
        if public_key_idx is not None:
            insert_at = public_key_idx + 1
        lines.insert(insert_at, new_line)

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return True, added


def replace_allowed_ips(
    path: Path, new_masks: set[str], priority_masks: set[str] | None = None
) -> tuple[bool, set[str], set[str]]:
    ensure_conf_file(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    peer_start = None
    peer_end = None
    for idx, line in enumerate(lines):
        if line.strip().lower() == "[peer]":
            peer_start = idx
            continue
        if peer_start is not None and line.strip().startswith("[") and line.strip().endswith("]"):
            peer_end = idx
            break
    if peer_start is None:
        lines.append("[Peer]")
        lines.append("AllowedIPs = ")
        peer_start = len(lines) - 2
        peer_end = len(lines)
    if peer_end is None:
        peer_end = len(lines)

    allowed_idx = None
    public_key_idx = None
    for idx in range(peer_start + 1, peer_end):
        stripped = lines[idx].strip()
        if stripped.lower().startswith("allowedips"):
            allowed_idx = idx
        if stripped.lower().startswith("publickey"):
            public_key_idx = idx

    existing_masks: list[str] = []
    if allowed_idx is not None:
        parts = lines[allowed_idx].split("=", 1)
        if len(parts) == 2:
            existing_masks = [p.strip() for p in parts[1].split(",") if p.strip()]

    if priority_masks is None:
        priority_masks = set()

    all_unique = set(new_masks) | priority_masks
    p_list = sorted([m for m in all_unique if m in priority_masks])
    r_list = sorted([m for m in all_unique if m not in priority_masks])
    merged_masks = p_list + r_list

    merged_set = set(merged_masks)
    existing_set = set(existing_masks)
    added = merged_set - existing_set
    removed = existing_set - merged_set

    new_line = "AllowedIPs = " + ", ".join(merged_masks)
    if allowed_idx is not None:
        if lines[allowed_idx] == new_line:
            return False, set(), set()
        lines[allowed_idx] = new_line
    else:
        insert_at = peer_end
        if public_key_idx is not None:
            insert_at = public_key_idx + 1
        lines.insert(insert_at, new_line)

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return True, added, removed


def read_allowed_ips(path: Path) -> str | None:
    if not path.exists():
        return None
    lines = path.read_text(encoding="utf-8").splitlines()
    peer_found = False
    for line in lines:
        stripped = line.strip()
        if stripped.lower() == "[peer]":
            peer_found = True
            continue
        if peer_found and stripped.lower().startswith("allowedips"):
            return stripped
        if peer_found and stripped.startswith("[") and stripped.endswith("]"):
            # End of Peer section
            break
    return None


def clear_allowed_ips(path: Path) -> bool:
    if not path.exists():
        return False
    lines = path.read_text(encoding="utf-8").splitlines()
    peer_start = None
    peer_end = None
    
    for idx, line in enumerate(lines):
        if line.strip().lower() == "[peer]":
            peer_start = idx
            continue
        if peer_start is not None and line.strip().startswith("[") and line.strip().endswith("]"):
            peer_end = idx
            break
            
    if peer_start is None:
        return False
        
    if peer_end is None:
        peer_end = len(lines)
        
    changed = False
    for idx in range(peer_start + 1, peer_end):
        stripped = lines[idx].strip()
        if stripped.lower().startswith("allowedips"):
            if stripped == "AllowedIPs =":
                return False
            lines[idx] = "AllowedIPs ="
            changed = True
            break
            
    if changed:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return True
    return False
