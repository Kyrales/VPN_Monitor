import json

from ui.main_window import MainWindow


class DummyResponse:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class DummyOpener:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def open(self, req, timeout=10):
        return DummyResponse(self._data)


def test_fetch_my_ip_data(monkeypatch) -> None:
    payload = json.dumps(
        {
            "status": "success",
            "country": "Russia",
            "countryCode": "RU",
            "region": "SPE",
            "regionName": "St.-Petersburg",
            "city": "St Petersburg",
            "lat": 59.9367,
            "lon": 30.3639,
            "timezone": "Europe/Moscow",
            "isp": "\"OBIT\" Ltd",
            "org": "Obit-Telecommunications Ltd",
            "as": "AS8492 \"OBIT\" Ltd.",
            "query": "93.191.63.190",
        }
    ).encode("utf-8")

    def fake_build_opener(*handlers):
        return DummyOpener(payload)

    def fake_powershell():
        raise RuntimeError("ps failed")

    monkeypatch.setattr(MainWindow, "_fetch_my_ip_data_powershell", staticmethod(fake_powershell))
    monkeypatch.setattr("urllib.request.build_opener", fake_build_opener)
    class DummySSLContext:
        def __init__(self):
            self.check_hostname = True
            self.verify_mode = 0

    monkeypatch.setattr("ssl.create_default_context", lambda: DummySSLContext())
    
    # Also mock ProxyHandler and HTTPSHandler since they are instantiated before build_opener
    monkeypatch.setattr("urllib.request.ProxyHandler", lambda x: None)
    monkeypatch.setattr("urllib.request.HTTPSHandler", lambda context=None: None)

    data = MainWindow._fetch_my_ip_data()

    assert data["status"] == "success"
    assert data["query"] == "93.191.63.190"
    assert data["_source"] == "Python urllib"
