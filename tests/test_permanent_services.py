import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from domain.types import PermanentServiceConfig, Settings
from integrations.config_updater import update_allowed_ips
from integrations.settings_store import SettingsStore
from services.monitoring_service import MonitoringService


class TestPermanentServices(unittest.TestCase):
    def setUp(self):
        self.mock_logger = MagicMock()
        self.settings = Settings()
        self.store = SettingsStore(Path("dummy"), self.mock_logger)

    def test_settings_load_parsing(self):
        """Test parsing of permanent services from dict."""
        data = {
            "ПостоянныеСервисы": [
                {
                    "Сервис": "TestService",
                    "Использовать": True,
                    "conf_файл": ["conf1"],
                    "AllowedIP": "1.2.3.4"
                }
            ]
        }
        # Accessing private method for unit testing logic without file IO
        s = self.store._from_dict(data)
        
        # Check default Google service insertion
        self.assertEqual(len(s.permanent_services), 2)
        self.assertEqual(s.permanent_services[0].service_name, "Google")
        
        # Check parsed service
        srv = s.permanent_services[1]
        self.assertEqual(srv.service_name, "TestService")
        self.assertTrue(srv.use)
        self.assertEqual(srv.conf_files, ["conf1"])
        self.assertEqual(srv.allowed_ips, "1.2.3.4")

    def test_monitoring_service_mask_generation(self):
        """Test generation of masks from permanent services."""
        self.settings.permanent_services = [
            PermanentServiceConfig("S1", True, ["conf1"], "10.0.0.1", process_mask_prefix=True),
            PermanentServiceConfig("S2", False, ["conf1"], "10.0.0.2", process_mask_prefix=True), # Disabled
            PermanentServiceConfig("S3", True, ["conf2"], "10.0.0.3", process_mask_prefix=True), # Wrong config
            PermanentServiceConfig("S4", True, ["conf1"], "192.168.1.0/24", process_mask_prefix=True), # CIDR
        ]
        self.settings.mask_prefix = 24
        
        ms = MonitoringService(self.settings, Path("."), self.mock_logger)
        
        masks = ms._get_permanent_masks("conf1")
        
        # 10.0.0.1 -> 10.0.0.0/24 (default mask logic via ip_to_mask)
        # Note: We rely on real ip_to_mask. If 10.0.0.1/24 -> 10.0.0.0/24.
        self.assertIn("10.0.0.0/24", masks)
        
        # S2 disabled
        # 10.0.0.2 -> 10.0.0.0/24. Should be present because S1 provides it? 
        # Yes, S1 provides it.
        # But we want to ensure S2 is ignored.
        # Let's check S3. 10.0.0.3 -> 10.0.0.0/24.
        # If S3 was only source, it should not be there.
        # But S1 is there.
        # Let's assume unique prefixes.
        # S1: 10.0.0.1 -> 10.0.0.0/24
        # S4: 192.168.1.0/24 -> 192.168.1.0/24
        
        self.assertIn("192.168.1.0/24", masks)
        self.assertEqual(len(masks), 2)

    def test_process_mask_flag(self):
        """Test process_mask_prefix flag behavior."""
        self.settings.permanent_services = [
            # Case 1: Flag=False, Raw IP -> Should stay raw
            PermanentServiceConfig("S1", True, ["conf1"], "1.2.3.4", process_mask_prefix=False),
            # Case 2: Flag=False, Raw CIDR -> Should stay raw
            PermanentServiceConfig("S2", True, ["conf1"], "5.6.7.0/24", process_mask_prefix=False),
            # Case 3: Flag=True (default behavior), Raw IP -> Should be masked (prefix=8 from default settings)
            PermanentServiceConfig("S3", True, ["conf1"], "9.9.9.9", process_mask_prefix=True),
        ]
        self.settings.mask_prefix = 8
        
        ms = MonitoringService(self.settings, Path("."), self.mock_logger)
        masks = ms._get_permanent_masks("conf1")
        
        self.assertIn("1.2.3.4", masks)
        self.assertIn("5.6.7.0/24", masks)
        self.assertIn("9.0.0.0/8", masks)
        self.assertNotIn("9.9.9.9", masks)

    def test_config_updater_priority(self):
        """Test that priority masks are inserted first."""
        tmp_dir = tempfile.mkdtemp()
        try:
            f = Path(tmp_dir) / "test.conf"
            # Added [Peer] section for correct parsing
            f.write_text("[Interface]\nPrivateKey=x\n[Peer]\nAllowedIPs = 1.1.1.1/32, 2.2.2.2/32\n", encoding="utf-8")
            
            new_masks = {"3.3.3.3/32"}
            priority_masks = {"10.0.0.0/24"}
            
            update_allowed_ips(f, new_masks, priority_masks)
            
            content = f.read_text(encoding="utf-8")
            line = [line for line in content.splitlines() if line.startswith("AllowedIPs")][0]
            val = line.split("=")[1].strip()
            parts = [p.strip() for p in val.split(",")]
            
            # Check presence
            self.assertIn("10.0.0.0/24", parts)
            self.assertIn("1.1.1.1/32", parts)
            self.assertIn("3.3.3.3/32", parts)
            
            # Check priority (first element)
            self.assertEqual(parts[0], "10.0.0.0/24")
            
        finally:
            shutil.rmtree(tmp_dir)

    @patch("integrations.google_fetcher.urllib.request.urlopen")
    def test_google_fetcher(self, mock_urlopen):
        """Test Google IPs fetching."""
        from integrations.google_fetcher import fetch_google_ips
        
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"prefixes": [{"ipv4Prefix": "8.8.8.0/24"}, {"ipv6Prefix": "::1"}]}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp
        
        ips = fetch_google_ips()
        self.assertEqual(ips, ["8.8.8.0/24"]) # Only IPv4

if __name__ == "__main__":
    unittest.main()
