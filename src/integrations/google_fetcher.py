import json
import subprocess
import urllib.request
from urllib.error import URLError

def fetch_google_ips() -> list[str]:
    try:
        return _fetch_via_python()
    except Exception:
        # Fallback to PowerShell if Python fails (e.g. WinError 10054)
        try:
            return _fetch_via_powershell()
        except Exception as e_ps:
            raise RuntimeError(f"All fetch methods failed. PowerShell error: {e_ps}")

def _fetch_via_python() -> list[str]:
    url = "https://www.gstatic.com/ipranges/goog.json"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))
            prefixes = []
            for item in data.get("prefixes", []):
                if "ipv4Prefix" in item:
                    prefixes.append(item["ipv4Prefix"])
            return prefixes
    except (URLError, json.JSONDecodeError, OSError) as e:
        raise RuntimeError(f"Python fetch failed: {e}")

def _fetch_via_powershell() -> list[str]:
    # Use PowerShell to fetch as it handles system certs/proxy better in some envs
    ps_script = """
    $url = "https://www.gstatic.com/ipranges/goog.json"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $data = Invoke-RestMethod -Uri $url
    $ipv4Ranges = $data.prefixes | Where-Object { $_.ipv4Prefix } | ForEach-Object { $_.ipv4Prefix }
    $ipv4Ranges -join ","
    """
    
    result = subprocess.run(
        ["powershell", "-Command", ps_script],
        capture_output=True,
        text=True,
        check=True,
        creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0
    )
    
    output = result.stdout.strip()
    if not output:
        return []
    return [ip.strip() for ip in output.split(",") if ip.strip()]
