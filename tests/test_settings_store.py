from unittest.mock import Mock
import pytest
from domain.types import ApplicationConfig, PermanentServiceConfig, Settings
from integrations.settings_store import SettingsStore

@pytest.fixture
def mock_logger():
    return Mock()

@pytest.fixture
def settings_store(tmp_path, mock_logger):
    return SettingsStore(tmp_path / "settings.json", mock_logger)

def test_load_defaults_if_not_exists(settings_store):
    settings = settings_store.load()
    assert isinstance(settings, Settings)
    assert settings.poll_interval_seconds == 2
    assert settings_store.path.exists()

def test_save_and_load(settings_store):
    settings = Settings(poll_interval_seconds=10)
    settings_store.save(settings)
    
    loaded = settings_store.load()
    assert loaded.poll_interval_seconds == 10

def test_load_invalid_json(settings_store, mock_logger):
    settings_store.path.write_text("{invalid_json", encoding="utf-8")
    
    settings = settings_store.load()
    assert settings.poll_interval_seconds == 2  # Default
    mock_logger.warning.assert_called_with("settings.json сброшен к дефолтам")

def test_sanitize_conf_name(settings_store):
    assert settings_store.sanitize_conf_name("My Config") == "My_Config.conf"
    assert settings_store.sanitize_conf_name("config.conf") == "config.conf"
    assert settings_store.sanitize_conf_name("Bad/Name*") == "BadName.conf"

def test_applications_persistence(settings_store):
    from domain.types import ApplicationConfig
    
    app = ApplicationConfig(name="TestApp", conf_files=["test.conf"], use=True)
    settings = Settings(applications=[app])
    settings_store.save(settings)
    
    loaded = settings_store.load()
    assert len(loaded.applications) == 1
    assert loaded.applications[0].name == "TestApp"
    assert loaded.applications[0].conf_files == ["test.conf"]
    assert loaded.applications[0].use is True


def test_conf_files_absolute_and_relative(settings_store, tmp_path):
    abs_conf = str((tmp_path / "external.conf").resolve())
    app = ApplicationConfig(name="TestApp", conf_files=[abs_conf, "local.conf"], use=True)
    settings = Settings(applications=[app])
    settings_store.save(settings)

    loaded = settings_store.load()
    assert loaded.applications[0].conf_files == [abs_conf, "local.conf"]


def test_permanent_services_conf_files_absolute_and_relative(settings_store, tmp_path):
    abs_conf = str((tmp_path / "external.conf").resolve())
    srv = PermanentServiceConfig(
        service_name="Srv",
        use=True,
        conf_files=[abs_conf, "local.conf"],
        allowed_ips="1.1.1.1",
        process_mask_prefix=False,
    )
    settings = Settings(permanent_services=[srv])
    settings_store.save(settings)

    loaded = settings_store.load()
    target = loaded.permanent_services[1]
    assert target.conf_files == [abs_conf, "local.conf"]
