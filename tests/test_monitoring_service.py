from unittest.mock import Mock, patch
import pytest
from domain.types import PermanentServiceConfig, Settings, ApplicationConfig
from integrations.config_updater import read_allowed_ips
from services.monitoring_service import MonitoringService

@pytest.fixture
def mock_logger():
    return Mock()

@pytest.fixture
def monitoring_service(tmp_path, mock_logger):
    settings = Settings(
        applications=[
            ApplicationConfig(name="test_app", conf_files=["test.conf"], use=True)
        ],
        mask_prefix=32
    )
    # Ensure directories exist
    (tmp_path / "conf").mkdir()
    (tmp_path / "ip_app").mkdir()
    return MonitoringService(settings, tmp_path, mock_logger)

def test_poll_no_processes(monitoring_service):
    with patch("psutil.process_iter", return_value=[]), \
         patch("psutil.net_connections", return_value=[]):
        
        updates = monitoring_service.poll()
        
        assert len(updates) == 1
        assert updates[0].app.name == "test_app"
        assert updates[0].matched_processes == []

def test_poll_matched_process_no_connections(monitoring_service):
    mock_proc = Mock()
    mock_proc.info = {"name": "test_app.exe"}
    
    with patch("psutil.process_iter", return_value=[mock_proc]), \
         patch("psutil.net_connections", return_value=[]):
        
        updates = monitoring_service.poll()
        
        assert len(updates) == 1
        assert updates[0].matched_processes == ["test_app.exe"]
        assert updates[0].new_ips == []

def test_poll_matched_process_with_connections(monitoring_service):
    # Setup process
    mock_proc_iter = Mock()
    mock_proc_iter.info = {"name": "test_app.exe"}
    
    # Setup connection
    mock_conn = Mock()
    mock_conn.pid = 123
    mock_conn.raddr = Mock()
    mock_conn.raddr.ip = "8.8.8.8"
    
    # Mock Process(pid).name()
    mock_psutil_proc = Mock()
    mock_psutil_proc.name.return_value = "test_app.exe"
    
    with patch("psutil.process_iter", return_value=[mock_proc_iter]), \
         patch("psutil.net_connections", return_value=[mock_conn]), \
         patch("psutil.Process", return_value=mock_psutil_proc), \
         patch("services.monitoring_service.read_ips", return_value=set()), \
         patch("services.monitoring_service.append_new_ips", return_value=1), \
         patch("services.monitoring_service.ensure_conf_file"), \
         patch("services.monitoring_service.update_allowed_ips", return_value=(True, 1)):
        
        updates = monitoring_service.poll()
        
        assert len(updates) == 1
        assert updates[0].matched_processes == ["test_app.exe"]
        assert "8.8.8.8" in updates[0].new_ips


def test_update_from_ip_files_removes_disabled_service_ips(tmp_path, mock_logger):
    settings = Settings(
        applications=[ApplicationConfig(name="test_app", conf_files=["test.conf"], use=True)],
        permanent_services=[
            PermanentServiceConfig(
                service_name="docs.planka.cloud",
                use=False,
                conf_files=["test.conf"],
                allowed_ips="1.1.1.1",
                process_mask_prefix=False,
            )
        ],
        mask_prefix=32,
    )
    (tmp_path / "conf").mkdir()
    (tmp_path / "ip_app").mkdir()
    conf_path = tmp_path / "conf" / "test.conf"
    conf_path.write_text(
        "[Peer]\nAllowedIPs = 1.1.1.1/32, 2.2.2.2/32\n", encoding="utf-8"
    )
    ip_file = tmp_path / "ip_app" / "test_app.txt"
    ip_file.write_text("2.2.2.2\n", encoding="utf-8")

    service = MonitoringService(settings, tmp_path, mock_logger)
    updated = service.update_from_ip_files()

    assert any(item[0] == "test.conf" for item in updated)
    allowed_line = read_allowed_ips(conf_path)
    assert allowed_line == "AllowedIPs = 2.2.2.2/32"


def test_update_from_ip_files_no_changes_with_shared_conf(tmp_path, mock_logger):
    settings = Settings(
        applications=[
            ApplicationConfig(name="app1", conf_files=["shared.conf"], use=True),
            ApplicationConfig(name="app2", conf_files=["shared.conf"], use=True),
        ],
        mask_prefix=32,
    )
    (tmp_path / "conf").mkdir()
    (tmp_path / "ip_app").mkdir()
    conf_path = tmp_path / "conf" / "shared.conf"
    conf_path.write_text(
        "[Peer]\nAllowedIPs = 1.1.1.1/32, 2.2.2.2/32\n", encoding="utf-8"
    )
    (tmp_path / "ip_app" / "app1.txt").write_text("1.1.1.1\n", encoding="utf-8")
    (tmp_path / "ip_app" / "app2.txt").write_text("2.2.2.2\n", encoding="utf-8")

    service = MonitoringService(settings, tmp_path, mock_logger)
    updated = service.update_from_ip_files()

    assert updated == []
