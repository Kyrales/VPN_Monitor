from pathlib import Path


def read_ips(path: Path) -> set[str]:
    if not path.exists():
        return set()
    data = path.read_text(encoding="utf-8").splitlines()
    return {line.strip() for line in data if line.strip()}


def append_new_ips(path: Path, new_ips: set[str]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = read_ips(path)
    to_add = sorted(new_ips - existing)
    if not to_add:
        return 0
    with path.open("a", encoding="utf-8") as handle:
        for ip in to_add:
            handle.write(ip + "\n")
    return len(to_add)
