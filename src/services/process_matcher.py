import re


def matches(pattern: str, process_name: str) -> bool:
    if pattern.lower().startswith("re:"):
        expr = pattern[3:]
        try:
            return re.search(expr, process_name, re.IGNORECASE) is not None
        except re.error:
            return False
    return pattern.lower() in process_name.lower()
