from dataclasses import dataclass, field


@dataclass
class NotificationSettings:
    tray: bool = True
    in_app: bool = True
    sound: bool = True


@dataclass
class ApplicationConfig:
    name: str
    conf_files: list[str] = field(default_factory=list)
    use: bool = True


@dataclass
class PermanentServiceConfig:
    service_name: str
    use: bool = True
    conf_files: list[str] = field(default_factory=list)
    allowed_ips: str = ""
    process_mask_prefix: bool = False


@dataclass
class Settings:
    conf_dir: str = "./conf"
    ip_dir: str = "./ip_app"
    log_dir: str = "./logs"
    applications: list[ApplicationConfig] = field(default_factory=list)
    permanent_services: list[PermanentServiceConfig] = field(default_factory=list)
    poll_interval_seconds: int = 2
    mask_prefix: int = 16
    notifications: NotificationSettings = field(default_factory=NotificationSettings)
