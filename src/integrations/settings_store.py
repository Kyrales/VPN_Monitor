from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from domain.types import ApplicationConfig, NotificationSettings, PermanentServiceConfig, Settings
from integrations.logger import Logger


DEFAULT_GOOGLE_IPS = "8.8.4.0/24, 8.8.8.0/24, 8.34.208.0/20, 8.35.192.0/20, 8.228.0.0/14, 8.232.0.0/14, 8.236.0.0/15, 23.236.48.0/20, 23.251.128.0/19, 34.0.0.0/15, 34.2.0.0/16, 34.3.0.0/23, 34.3.3.0/24, 34.3.4.0/24, 34.3.8.0/21, 34.3.16.0/20, 34.3.32.0/19, 34.3.64.0/18, 34.4.0.0/14, 34.8.0.0/13, 34.16.0.0/12, 34.32.0.0/11, 34.64.0.0/10, 34.128.0.0/10, 35.184.0.0/13, 35.192.0.0/14, 35.196.0.0/15, 35.198.0.0/16, 35.199.0.0/17, 35.199.128.0/18, 35.200.0.0/13, 35.208.0.0/12, 35.224.0.0/12, 35.240.0.0/13, 35.252.0.0/14, 64.15.112.0/20, 64.233.160.0/19, 66.102.0.0/20, 66.249.64.0/19, 70.32.128.0/19, 72.14.192.0/18, 74.114.24.0/21, 74.125.0.0/16, 104.154.0.0/15, 104.196.0.0/14, 104.237.160.0/19, 107.167.160.0/19, 107.178.192.0/18, 108.59.80.0/20, 108.170.192.0/18, 108.177.0.0/17, 130.211.0.0/16, 136.22.2.0/23, 136.22.4.0/23, 136.22.8.0/22, 136.22.160.0/20, 136.22.176.0/21, 136.22.184.0/23, 136.22.186.0/24, 136.23.48.0/20, 136.23.64.0/18, 136.64.0.0/11, 136.107.0.0/16, 136.108.0.0/14, 136.112.0.0/13, 136.120.0.0/22, 136.124.0.0/15, 142.250.0.0/15, 146.148.0.0/17, 162.120.128.0/17, 162.216.148.0/22, 162.222.176.0/21, 172.110.32.0/21, 172.217.0.0/16, 172.253.0.0/16, 173.194.0.0/16, 173.255.112.0/20, 192.104.160.0/23, 192.158.28.0/22, 192.178.0.0/15, 193.186.4.0/24, 199.36.154.0/23, 199.36.156.0/24, 199.192.112.0/22, 199.223.232.0/21, 207.175.0.0/16, 207.223.160.0/20, 208.65.152.0/22, 208.68.108.0/22, 208.81.188.0/22, 208.117.224.0/19, 209.85.128.0/17, 216.58.192.0/19, 216.73.80.0/20, 216.239.32.0/19, 216.252.220.0/22"


class SettingsStore:
    def __init__(self, path: Path, logger: Logger) -> None:
        self.path = path
        self.logger = logger

    def load(self) -> Settings:
        if not self.path.exists():
            settings = Settings()
            self.save(settings)
            return settings
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            settings = Settings()
            self.save(settings)
            self.logger.warning("settings.json сброшен к дефолтам")
            return settings
        return self._from_dict(data)

    def save(self, settings: Settings) -> None:
        data = self._to_dict(settings)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def sanitize_conf_name(self, name: str) -> str:
        sanitized = "".join(ch for ch in name.replace(" ", "_") if ch.isalnum() or ch in "_.-")
        if not sanitized.endswith(".conf"):
            sanitized += ".conf"
        return sanitized
    
    def _normalize_conf_value(self, value: object) -> str:
        text = str(value).strip()
        if not text:
            return ""
        path = Path(text)
        if path.is_absolute():
            return str(path)
        return path.name

    def _from_dict(self, data: dict) -> Settings:
        conf_dir = data.get("КаталогКонфигураций", "./conf")
        ip_dir = data.get("КаталогIPПриложений", "./ip_app")
        log_dir = data.get("КаталогЛогов", "./logs")
        poll = data.get("poll_interval_seconds", 2)
        mask_prefix = data.get("mask_prefix", 8)
        notifications_data = data.get("notifications", {})
        notifications = NotificationSettings(
            tray=bool(notifications_data.get("tray", True)),
            in_app=bool(notifications_data.get("in_app", True)),
            sound=bool(notifications_data.get("sound", True)),
        )
        applications_data = data.get("Приложения", [])
        applications = []
        for item in applications_data:
            name = str(item.get("Приложение", "")).strip()
            if not name:
                continue
            conf_files_raw = item.get("conf_файл", [])
            conf_files = [self._normalize_conf_value(p) for p in conf_files_raw]
            conf_files = [p for p in conf_files if p]
            use = bool(item.get("Использовать", True))
            applications.append(ApplicationConfig(name=name, conf_files=conf_files, use=use))

        permanent_data = data.get("ПостоянныеСервисы", [])
        permanent_services = []
        has_google = False
        for item in permanent_data:
            name = str(item.get("Сервис", "")).strip()
            if not name:
                continue
            if name.lower() == "google":
                has_google = True
            conf_files_raw = item.get("conf_файл", [])
            conf_files = [self._normalize_conf_value(p) for p in conf_files_raw]
            conf_files = [p for p in conf_files if p]
            use = bool(item.get("Использовать", True))
            allowed_ips = str(item.get("AllowedIP", ""))
            process_mask = bool(item.get("ОбрабатыватьДляКонфига_Mask_prefix", False))
            permanent_services.append(PermanentServiceConfig(
                service_name=name,
                use=use,
                conf_files=conf_files,
                allowed_ips=allowed_ips,
                process_mask_prefix=process_mask
            ))
        
        if not has_google:
            permanent_services.insert(0, PermanentServiceConfig(
                service_name="Google",
                use=True,
                conf_files=[],
                allowed_ips=DEFAULT_GOOGLE_IPS,
                process_mask_prefix=False
            ))

        return Settings(
            conf_dir=conf_dir,
            ip_dir=ip_dir,
            log_dir=log_dir,
            applications=applications,
            permanent_services=permanent_services,
            poll_interval_seconds=int(poll),
            mask_prefix=int(mask_prefix),
            notifications=notifications,
        )

    def _to_dict(self, settings: Settings) -> dict:
        ordered = {
            "КаталогКонфигураций": settings.conf_dir,
            "КаталогIPПриложений": settings.ip_dir,
            "КаталогЛогов": settings.log_dir,
            "Приложения": [
                {
                    "Приложение": app.name,
                    "conf_файл": list(app.conf_files),
                    "Использовать": app.use,
                }
                for app in settings.applications
            ],
            "ПостоянныеСервисы": [
                {
                    "Сервис": srv.service_name,
                    "Использовать": srv.use,
                    "conf_файл": list(srv.conf_files),
                    "AllowedIP": srv.allowed_ips,
                    "ОбрабатыватьДляКонфига_Mask_prefix": srv.process_mask_prefix,
                }
                for srv in settings.permanent_services
            ],
            "poll_interval_seconds": settings.poll_interval_seconds,
            "mask_prefix": settings.mask_prefix,
            "notifications": asdict(settings.notifications),
        }
        return ordered
