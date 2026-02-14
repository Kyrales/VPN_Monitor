from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from pathlib import Path

import psutil

from domain.ip_rules import is_external_ipv4, ip_to_mask
from domain.types import ApplicationConfig, Settings
from integrations.config_updater import ensure_conf_file, replace_allowed_ips, update_allowed_ips
from integrations.ip_store import append_new_ips, read_ips
from integrations.logger import Logger
from services.process_matcher import matches


@dataclass
class AppUpdate:
    app: ApplicationConfig
    matched_processes: list[str]
    new_ips: list[str]
    new_masks: list[str]
    updated_confs: list[str]


class MonitoringService:
    def __init__(self, settings: Settings, base_dir: Path, logger: Logger) -> None:
        self.settings = settings
        self.base_dir = base_dir
        self.logger = logger
        self._last_process_snapshot: dict[str, tuple[tuple[str, int], ...]] = {}

    def poll(self) -> list[AppUpdate]:
        process_map: dict[str, set[str]] = {}
        running_processes: set[str] = set()
        for proc in psutil.process_iter(["name"]):
            try:
                name = proc.info.get("name")
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            if name:
                running_processes.add(name)
        for conn in psutil.net_connections(kind="tcp"):
            if not conn.raddr or not conn.pid:
                continue
            try:
                process_name = psutil.Process(conn.pid).name()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            remote_ip = getattr(conn.raddr, "ip", None)
            if not remote_ip or not is_external_ipv4(remote_ip):
                continue
            process_map.setdefault(process_name, set()).add(remote_ip)

        updates: list[AppUpdate] = []
        for app in self.settings.applications:
            matched_running = [name for name in running_processes if matches(app.name, name)]
            matched = [name for name in process_map if matches(app.name, name)] if app.use else []
            if not matched:
                updates.append(
                    AppUpdate(
                        app=app,
                        matched_processes=sorted(matched_running) if app.use else [],
                        new_ips=[],
                        new_masks=[],
                        updated_confs=[],
                    )
                )
                continue
            ips: set[str] = set()
            per_process_counts: list[tuple[str, int]] = []
            for name in matched:
                count = len(process_map.get(name, set()))
                per_process_counts.append((name, count))
                ips.update(process_map.get(name, set()))
            snapshot = tuple(sorted(per_process_counts))
            if self._last_process_snapshot.get(app.name) != snapshot:
                self._last_process_snapshot[app.name] = snapshot
                self.logger.info(f"{app.name}: процессы: {', '.join(matched)}")
                for name, count in per_process_counts:
                    self.logger.info(f"{app.name}: {name} IPs={count}")
            ip_file = self._ip_file_for_app(app)
            existing_ips = read_ips(ip_file)
            new_ips = sorted(ips - existing_ips)
            added_count = append_new_ips(ip_file, set(new_ips))
            if added_count:
                self.logger.info(
                    f"{app.name}: добавлены IP ({added_count}) для процессов {', '.join(matched)}"
                )
                self.logger.info(f"{app.name}: новые IP: {', '.join(new_ips)}")
            new_masks = sorted({ip_to_mask(ip, self.settings.mask_prefix) for ip in new_ips})
            updated_confs = []
            if new_masks:
                for conf in app.conf_files:
                    conf_path = self._conf_path(conf)
                    ensure_conf_file(conf_path)
                    priority_masks = self._get_permanent_masks(conf)
                    updated, added = update_allowed_ips(conf_path, set(new_masks), priority_masks)
                    if updated and added:
                        updated_confs.append(conf)
                        self.logger.info(
                            f"{conf}: добавлено масок {added} для {app.name}"
                        )
            updates.append(
                AppUpdate(
                    app=app,
                    matched_processes=sorted(matched_running) if app.use else [],
                    new_ips=new_ips,
                    new_masks=new_masks,
                    updated_confs=updated_confs,
                )
            )
        return updates

    def update_from_ip_files(self) -> list[tuple[str, list[str], list[str]]]:
        updated: list[tuple[str, list[str], list[str]]] = []
        conf_masks: dict[str, set[str]] = {}
        for app in self.settings.applications:
            if not app.use:
                continue
            ip_file = self._ip_file_for_app(app)
            ips = read_ips(ip_file)
            masks = {ip_to_mask(ip, self.settings.mask_prefix) for ip in ips if is_external_ipv4(ip)}
            for conf in app.conf_files:
                conf_masks.setdefault(conf, set()).update(masks)

        for conf, masks in conf_masks.items():
            conf_path = self._conf_path(conf)
            ensure_conf_file(conf_path)
            priority_masks = self._get_permanent_masks(conf)
            changed, added, removed = replace_allowed_ips(conf_path, masks, priority_masks)
            if changed:
                added_list = sorted(added)
                removed_list = sorted(removed)
                updated.append((conf, added_list, removed_list))
                if added_list or removed_list:
                    self.logger.info(
                        f"{conf}: добавлено масок {len(added_list)}, удалено масок {len(removed_list)} из ip_app"
                    )
        return updated

    def _get_permanent_masks(self, conf_name: str) -> set[str]:
        masks = set()
        for srv in self.settings.permanent_services:
            if not srv.use or conf_name not in srv.conf_files:
                continue
            raw_items = [x.strip() for x in srv.allowed_ips.split(",") if x.strip()]
            for item in raw_items:
                try:
                    if not srv.process_mask_prefix:
                        # Если не обрабатываем маску, используем как есть (валидируем как сеть или IP)
                        # WireGuard принимает CIDR или IP.
                        # Проверим валидность
                        if "/" in item:
                            ipaddress.ip_network(item, strict=False)
                        else:
                            ipaddress.ip_address(item)
                        masks.add(item)
                        continue

                    if "/" in item:
                        net = ipaddress.ip_network(item, strict=False)
                        ip_str = str(net.network_address)
                        mask = ip_to_mask(ip_str, self.settings.mask_prefix)
                        masks.add(mask)
                    else:
                        mask = ip_to_mask(item, self.settings.mask_prefix)
                        masks.add(mask)
                except ValueError:
                    self.logger.warning(f"Invalid IP/CIDR in permanent service {srv.service_name}: {item}")
        return masks

    def _conf_path(self, conf_name: str) -> Path:
        path = Path(conf_name)
        if path.is_absolute():
            return path
        return (self.base_dir / self.settings.conf_dir / conf_name).resolve()

    def _ip_file_for_app(self, app: ApplicationConfig) -> Path:
        name = app.name.replace(" ", "_")
        filename = "".join(ch for ch in name if ch.isalnum() or ch in "_.-") + ".txt"
        return (self.base_dir / self.settings.ip_dir / filename).resolve()
