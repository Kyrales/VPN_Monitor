from __future__ import annotations

from datetime import datetime
import json
import ssl
from pathlib import Path
import subprocess
import urllib.request

from PySide6.QtCore import Qt, QTimer, QEvent
from PySide6.QtGui import QAction, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QSplitter,
    QStatusBar,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from domain.ip_rules import ip_to_mask
from domain.types import ApplicationConfig
from integrations.config_updater import ensure_conf_file, read_allowed_ips, clear_allowed_ips
from integrations.logger import Logger
from integrations.settings_store import SettingsStore
from services.monitoring_service import MonitoringService
from ui.dialogs import AppDialog, SettingsDialog
from ui.monitoring_worker import MonitoringWorker
from ui.permanent_services_tab import PermanentServicesTab


class MainWindow(QMainWindow):
    def __init__(self, base_dir: Path, assets_dir: Path | None = None) -> None:
        super().__init__()
        self.base_dir = base_dir
        # If assets_dir is not provided, fallback to standard dev structure
        self.assets_dir = assets_dir if assets_dir else (self.base_dir / "src" / "ui" / "img")
        self.setWindowTitle("VPN App Monitor")

        log_dir = (base_dir / "logs").resolve()
        self.logger = Logger(log_dir=log_dir)
        self.settings_store = SettingsStore(base_dir / "settings.json", self.logger)
        self.settings = self.settings_store.load()
        self.monitoring_service = MonitoringService(self.settings, base_dir, self.logger)

        self._loading = False
        self._suppress_item_change = False
        self._last_matches: dict[str, list[str]] = {}

        self._build_ui()
        self._refresh_table()
        self._update_status("IDLE")

        self.worker: MonitoringWorker | None = None
        self._has_started = False

    def _build_ui(self) -> None:
        root = QWidget()
        layout = QVBoxLayout()

        self.banner = QLabel()
        self.banner.setStyleSheet(
            "QLabel { background: #E28A2E; color: #1E1E1E; padding: 6px; }"
        )
        self.banner.setVisible(False)
        layout.addWidget(self.banner)

        self.tabs = QTabWidget()

        # --- Main Tab ---
        main_tab = QWidget()
        main_layout = QVBoxLayout()

        splitter = QSplitter(Qt.Horizontal)

        left = QWidget()
        left_layout = QVBoxLayout()

        button_row = QHBoxLayout()
        self.add_btn = QPushButton("Добавить")
        self.edit_btn = QPushButton("Изменить")
        self.delete_btn = QPushButton("Удалить")
        button_row.addWidget(self.add_btn)
        button_row.addWidget(self.edit_btn)
        button_row.addWidget(self.delete_btn)
        left_layout.addLayout(button_row)

        search_row = QHBoxLayout()
        search_row.addWidget(QLabel("Поиск"))
        self.search_input = QLineEdit()
        search_row.addWidget(self.search_input)
        left_layout.addLayout(search_row)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Использовать", "Процесс", "Конфиги", "Статус"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        left_layout.addWidget(self.table)

        left.setLayout(left_layout)

        right = QWidget()
        right_layout = QVBoxLayout()
        self.side_image = QLabel()
        image_path = self.base_dir / "src" / "ui" / "img" / "software_8496470.png"
        if image_path.exists():
            pixmap = QPixmap(str(image_path))
            self.side_image.setPixmap(
                pixmap.scaled(180, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        self.side_image.setAlignment(Qt.AlignCenter)
        right_layout.addWidget(self.side_image)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        right_layout.addWidget(QLabel("Детали выбранного приложения"))
        right_layout.addWidget(self.details)
        right.setLayout(right_layout)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 6)

        main_layout.addWidget(splitter)

        actions = QHBoxLayout()
        self.start_btn = QPushButton("Запуск")
        self.stop_btn = QPushButton("Стоп")
        self.update_btn = QPushButton("Обновить конфиги")
        self.settings_btn = QPushButton("Настройки")
        actions.addWidget(self.start_btn)
        actions.addWidget(self.stop_btn)
        actions.addWidget(self.update_btn)
        actions.addWidget(self.settings_btn)
        main_layout.addLayout(actions)
        self._update_controls_state(False)

        main_tab.setLayout(main_layout)
        self.tabs.addTab(main_tab, "Основной")

        # --- Permanent Services Tab ---
        self.perm_tab = PermanentServicesTab(
            self.settings,
            self.settings_store,
            self.logger,
            self._conf_dir(),
            self._append_journal,
        )
        self.tabs.addTab(self.perm_tab, "Постоянные сервисы")

        my_ip_tab = QWidget()
        my_ip_layout = QVBoxLayout()
        self.my_ip_btn = QPushButton("Определить IP")
        self.my_ip_btn.setToolTip("Определяем IP через API сервис http://ip-api.com")
        my_ip_layout.addWidget(self.my_ip_btn)
        self.my_ip_output = QPlainTextEdit()
        self.my_ip_output.setReadOnly(True)
        my_ip_layout.addWidget(self.my_ip_output)
        my_ip_tab.setLayout(my_ip_layout)
        self.tabs.addTab(my_ip_tab, "Мой текущий IP")

        layout.addWidget(self.tabs)

        layout.addWidget(QLabel("Журнал событий"))
        self.journal = QPlainTextEdit()
        self.journal.setReadOnly(True)
        layout.addWidget(self.journal)

        root.setLayout(layout)
        self.setCentralWidget(root)
        self.setStatusBar(QStatusBar())

        self.add_btn.clicked.connect(self._add_app)
        self.edit_btn.clicked.connect(self._edit_app)
        self.delete_btn.clicked.connect(self._delete_app)
        self.update_btn.clicked.connect(self._update_confs)
        self.start_btn.clicked.connect(self._start_monitoring)
        self.stop_btn.clicked.connect(self._stop_monitoring)
        self.settings_btn.clicked.connect(self._open_settings)
        self.search_input.textChanged.connect(self._refresh_table)
        self.table.itemSelectionChanged.connect(self._update_details)
        self.table.itemChanged.connect(self._on_item_changed)
        self.my_ip_btn.clicked.connect(self._load_my_ip)

        self._init_tray()
        self._apply_style()

    def _init_tray(self) -> None:
        icon_path = self.assets_dir / "not_start.ico"
        self._tray_icon_default = (
            QIcon(str(icon_path))
            if icon_path.exists()
            else QApplication.style().standardIcon(QStyle.SP_ComputerIcon)
        )
        running_path = self.assets_dir / "start.png"
        self._tray_icon_running = (
            QIcon(str(running_path))
            if running_path.exists()
            else QApplication.style().standardIcon(QStyle.SP_MediaPlay)
        )

        win_icon_path = self.assets_dir / "not_start.ico"
        self._window_icon_default = (
            QIcon(str(win_icon_path))
            if win_icon_path.exists()
            else QApplication.style().standardIcon(QStyle.SP_ComputerIcon)
        )
        win_running_path = self.assets_dir / "start.ico"
        self._window_icon_running = (
            QIcon(str(win_running_path))
            if win_running_path.exists()
            else QApplication.style().standardIcon(QStyle.SP_MediaPlay)
        )

        self.tray = QSystemTrayIcon(self._tray_icon_default, self)
        self.tray.setToolTip("VPN App Monitor")
        

        menu = QMenu()
        self._tray_open_action = QAction("Открыть", self)
        self._tray_start_action = QAction("Запуск", self)
        self._tray_stop_action = QAction("Стоп", self)
        update_action = QAction("Обновить конфиги", self)
        quit_action = QAction("Выход", self)
        menu.addAction(self._tray_open_action)
        menu.addAction(self._tray_start_action)
        menu.addAction(self._tray_stop_action)
        menu.addAction(update_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)

        self._tray_open_action.triggered.connect(self._restore_from_tray)
        self._tray_start_action.triggered.connect(self._start_monitoring)
        self._tray_stop_action.triggered.connect(self._stop_monitoring)
        update_action.triggered.connect(self._update_confs)
        quit_action.triggered.connect(self.close)
        self.tray.activated.connect(self._on_tray_activated)

        self.tray.show()
        self._set_tray_running(False)

    def _show_context_menu(self, position):
        item = self.table.itemAt(position)
        if not item:
            return
        
        row = item.row()
        name_item = self.table.item(row, 0)
        if not name_item:
            return
            
        app_name = name_item.data(Qt.UserRole)
        app = next((a for a in self.settings.applications if a.name == app_name), None)
        if not app:
            return

        menu = QMenu()
        
        # 1. Copy AllowedIPs options
        if app.conf_files:
            for conf_file in app.conf_files:
                action_text = f"Копировать в буфер AllowedIPs из {conf_file}"
                action = QAction(action_text, self)
                # Use default argument to capture current conf_file in lambda closure
                action.triggered.connect(lambda checked=False, cf=conf_file: self._copy_allowed_ips(cf))
                menu.addAction(action)
        else:
            no_conf_action = QAction("Нет конфигурационных файлов", self)
            no_conf_action.setEnabled(False)
            menu.addAction(no_conf_action)

        menu.addSeparator()

        # 2. Clear configs
        clear_action = QAction("Очистить конфиг", self)
        if not app.conf_files:
            clear_action.setEnabled(False)
        else:
            clear_action.triggered.connect(lambda checked=False: self._clear_configs(app))
        menu.addAction(clear_action)

        menu.exec(self.table.viewport().mapToGlobal(position))

    def _copy_allowed_ips(self, conf_file: str) -> None:
        path = self._conf_path(conf_file)
        allowed_ips_line = read_allowed_ips(path)
        
        if allowed_ips_line:
            QApplication.clipboard().setText(allowed_ips_line)
            msg = f"Скопировано в буфер обмена из {conf_file}: {allowed_ips_line}"
            self._append_journal(msg)
            self.logger.info(msg)
        else:
            msg = f"Не удалось найти AllowedIPs в {conf_file} или файл не существует."
            self._append_journal(msg)
            self.logger.warning(msg)

    def _clear_configs(self, app: ApplicationConfig) -> None:
        files_str = "\n".join(f"- {f}" for f in app.conf_files)
        reply = QMessageBox.question(
            self,
            "Подтверждение очистки",
            f"Вы уверены, что хотите очистить AllowedIPs в следующих файлах?\n\n{files_str}",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            cleared_files = []
            for conf_file in app.conf_files:
                path = self._conf_path(conf_file)
                if clear_allowed_ips(path):
                    cleared_files.append(conf_file)
                    self.logger.info(f"Очищен конфиг: {conf_file}")
            
            if cleared_files:
                msg = f"Очищены AllowedIPs в файлах: {', '.join(cleared_files)}"
                self._append_journal(msg)
            else:
                self._append_journal("Изменений не требуется или файлы не найдены.")

    def _apply_style(self) -> None:
        self.setStyleSheet(
            "QMainWindow { background: #F5F5F5; }"
            "QLabel { color: #1F1F1F; font-size: 12px; }"
            "QPushButton { background: #6200EE; color: #FFFFFF; border: none; border-radius: 6px; padding: 8px 12px; }"
            "QPushButton:hover { background: #7B1FA2; }"
            "QPushButton:disabled { background: #BDBDBD; color: #EEEEEE; }"
            "QLineEdit, QPlainTextEdit { background: #FFFFFF; border: 1px solid #E0E0E0; border-radius: 6px; padding: 6px; }"
            "QTableWidget { background: #FFFFFF; border: 1px solid #E0E0E0; border-radius: 6px; gridline-color: #E0E0E0; }"
            "QHeaderView::section { background: #FAFAFA; color: #424242; border: none; padding: 6px; }"
            "QTableWidget::item:selected { background: #E3F2FD; color: #1F1F1F; }"
            "QStatusBar { background: #FAFAFA; color: #424242; }"
        )

    @staticmethod
    def _fetch_my_ip_data() -> dict:
        try:
            data = MainWindow._fetch_my_ip_data_powershell()
            data["_source"] = "PowerShell"
            return data
        except Exception as ps_error:
            try:
                data = MainWindow._fetch_my_ip_data_python()
                data["_source"] = "Python urllib"
                return data
            except Exception as py_error:
                raise RuntimeError(
                    f"PowerShell error: {ps_error}; Python error: {py_error}"
                )

    @staticmethod
    def _fetch_my_ip_data_powershell() -> dict:
        command = (
            "$ErrorActionPreference='Stop'; "
            "$r = Invoke-RestMethod -Uri 'http://ip-api.com/json' -Method Get; "
            "$r | ConvertTo-Json -Depth 5"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            message = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(message or "PowerShell call failed")
        return json.loads(result.stdout)

    @staticmethod
    def _fetch_my_ip_data_python() -> dict:
        services = [
            ("http://ip-api.com/json", True),
            ("https://api.ipify.org?format=json", False),
        ]

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
            "Accept": "application/json",
            "Connection": "close",
        }

        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        proxies = urllib.request.getproxies()
        try:
            if not proxies:
                registry_proxies = urllib.request.getproxies_registry()
                if registry_proxies:
                    proxies = registry_proxies
        except Exception:
            pass

        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler(proxies),
            urllib.request.HTTPSHandler(context=ctx)
        )

        last_error: Exception | None = None

        for url, is_rich_data in services:
            try:
                req = urllib.request.Request(url, headers=headers)
                with opener.open(req, timeout=5) as response:
                    raw_data = response.read().decode("utf-8")
                    data = json.loads(raw_data)

                    if not is_rich_data:
                        return {
                            "query": data.get("ip", ""),
                            "status": "success",
                            "country": "Unknown (HTTPS fallback)",
                            "countryCode": "??",
                            "region": "",
                            "regionName": "",
                            "city": "",
                            "lat": "",
                            "lon": "",
                            "timezone": "",
                            "isp": "",
                            "org": "",
                            "as": "",
                        }
                    
                    return data

            except Exception as e:
                last_error = e
                continue

        raise RuntimeError(f"All IP services failed. Last error: {last_error}")

    def _load_my_ip(self) -> None:
        self.my_ip_output.setPlainText("")
        try:
            data = self._fetch_my_ip_data()
            if data.get("status") == "fail":
                self.my_ip_output.setPlainText("Не удалось получить данные")
                return

            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            source = data.get("_source", "Python urllib")
            lines = [
                "--- ТЕКУЩЕЕ СОЕДИНЕНИЕ ---",
                f"Способ получения: {source}",
                f"Время запроса: {ts}",
                f"IP адрес:    {data.get('query', '')}",
                f"Страна:      {data.get('country', '')} ({data.get('countryCode', '')})",
                f"Город:       {data.get('city', '')}",
                f"Провайдер:   {data.get('isp', '')}",
                f"Организация: {data.get('org', '')}",
                f"Координаты:  {data.get('lat', '')}, {data.get('lon', '')}",
            ]

            isp = data.get("isp", "")
            if any(token in isp for token in ("Google", "Amazon", "M247")):
                lines.append(">>> ВНИМАНИЕ: Похоже, вы используете VPN/Cloud IP")

            self.my_ip_output.setPlainText("\n".join(lines))
        except Exception as e:
            self.my_ip_output.setPlainText(f"Ошибка соединения: {e}")

    def _refresh_table(self) -> None:
        self._loading = True
        self.table.setRowCount(0)
        query = self.search_input.text().strip().lower()
        for app in self.settings.applications:
            if query and query not in app.name.lower():
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            use_item = QTableWidgetItem()
            use_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            use_item.setCheckState(Qt.Checked if app.use else Qt.Unchecked)
            use_item.setData(Qt.UserRole, app.name)
            self._apply_use_item_style(use_item)
            self.table.setItem(row, 0, use_item)

            name_item = QTableWidgetItem(app.name)
            name_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            self.table.setItem(row, 1, name_item)

            conf_item = QTableWidgetItem(", ".join(app.conf_files) if app.conf_files else "—")
            conf_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            self.table.setItem(row, 2, conf_item)

            status_item = QTableWidgetItem("○")
            status_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            self.table.setItem(row, 3, status_item)
        self._loading = False

    def _update_details(self) -> None:
        app = self._selected_app()
        if not app:
            self.details.setPlainText("Выберите приложение")
            return
        ip_file = self._ip_file_for_app(app)
        ips = []
        if ip_file.exists():
            ips = [line.strip() for line in ip_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        masks = [ip_to_mask(ip, self.settings.mask_prefix) for ip in ips[-10:]] if ips else []
        matched = self._last_matches.get(app.name, [])

        text = [f"Имя процесса: {app.name}", f"Файл IP: {ip_file}"]
        if matched:
            text.append("Найденные процессы: " + ", ".join(matched))
        text.append("Конфиги:")
        for conf in app.conf_files:
            text.append(f"- {conf}")
        text.append("Последние IP/маски:")
        for ip, mask in zip(ips[-10:], masks[-10:]):
            text.append(f"- {ip} → {mask}")
        self.details.setPlainText("\n".join(text))

    def _selected_app(self) -> ApplicationConfig | None:
        selected = self.table.selectedItems()
        if not selected:
            return None
        row = selected[0].row()
        name_item = self.table.item(row, 1)
        if not name_item:
            return None
        name = name_item.text()
        for app in self.settings.applications:
            if app.name == name:
                return app
        return None

    def _add_app(self) -> None:
        dialog = AppDialog("Добавить приложение", self._conf_dir())
        if dialog.exec() != QDialog.Accepted:
            return
        result = dialog.get_result()
        if not result:
            return
        if not result.conf_files:
            conf_name = self.settings_store.sanitize_conf_name(result.name)
            result.conf_files = [conf_name]
            ensure_conf_file(self._conf_dir() / conf_name)
        self.settings.applications.append(result)
        self.settings_store.save(self.settings)
        self._refresh_table()
        self._append_journal(f"Добавлено приложение {result.name}")
        self.logger.info(f"Добавлено приложение {result.name}")

    def _edit_app(self) -> None:
        app = self._selected_app()
        if not app:
            return
        dialog = AppDialog("Изменить приложение", self._conf_dir(), app)
        if dialog.exec() != QDialog.Accepted:
            return
        result = dialog.get_result()
        if not result:
            return
        if not result.conf_files:
            conf_name = self.settings_store.sanitize_conf_name(result.name)
            result.conf_files = [conf_name]
            ensure_conf_file(self._conf_dir() / conf_name)
        app.name = result.name
        app.conf_files = result.conf_files
        app.use = result.use
        self.settings_store.save(self.settings)
        self._refresh_table()
        self._append_journal(f"Изменено приложение {result.name}")
        self.logger.info(f"Изменено приложение {result.name}")

    def _delete_app(self) -> None:
        app = self._selected_app()
        if not app:
            return
        confirm = QMessageBox.question(self, "Удалить", f"Удалить {app.name}?")
        if confirm != QMessageBox.Yes:
            return
        self.settings.applications = [a for a in self.settings.applications if a.name != app.name]
        self.settings_store.save(self.settings)
        self._refresh_table()
        self._append_journal(f"Удалено приложение {app.name}")
        self.logger.info(f"Удалено приложение {app.name}")

    def _update_confs(self) -> None:
        updated = self.monitoring_service.update_from_ip_files()
        if updated:
            conf_names = [conf for conf, _, _ in updated]
            self._append_journal("Обновлены конфиги: " + ", ".join(conf_names))
            for conf, added, removed in updated:
                if added:
                    self._append_journal(f"{conf}: добавлены IP\n{self._format_multiline(added)}")
                if removed:
                    self._append_journal(f"{conf}: удалены IP\n{self._format_multiline(removed)}")
            self._notify("Обновлены конфиги", ", ".join(conf_names))
        else:
            self._append_journal("Обновление конфигов: изменений нет")

    def _start_monitoring(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        self.worker = MonitoringWorker(self.settings.poll_interval_seconds, self.monitoring_service.poll)
        self.worker.result_ready.connect(self._handle_updates)
        self.worker.error.connect(self._handle_error)
        self.worker.start()
        self._set_tray_running(True)
        self._update_status("RUNNING")
        self._has_started = True
        self._update_controls_state(True)

    def _stop_monitoring(self) -> None:
        if self.worker:
            self.worker.stop()
            self.worker.wait()
            self.worker.deleteLater()
            self.worker = None
        self._last_matches.clear()
        self._refresh_status()
        self._set_tray_running(False)
        self._update_status("STOPPED")
        self._update_controls_state(False)

    def _toggle_monitoring(self) -> None:
        if self.worker and self.worker.isRunning():
            self._stop_monitoring()
        else:
            self._start_monitoring()

    def _handle_updates(self, updates: list) -> None:
        for update in updates:
            self._last_matches[update.app.name] = update.matched_processes
            if update.new_ips:
                ip_text = self._format_multiline(update.new_ips)
                self._append_journal(f"{update.app.name}: новые IP\n{ip_text}")
            if update.new_masks:
                mask_text = self._format_multiline(update.new_masks)
                self._append_journal(f"{update.app.name}: маски\n{mask_text}")
            if update.updated_confs:
                confs = ", ".join(update.updated_confs)
                self._append_journal(f"{update.app.name}: обновлены конфиги {confs}")
                self._notify("Обновление конфигов", confs)
        self._update_status("RUNNING")
        self._refresh_status()
        self._update_details()

    def _handle_error(self, message: str) -> None:
        self._append_journal("Ошибка мониторинга: " + message)
        self._notify("Ошибка", message)
        self._update_status("ERROR")

    def _refresh_status(self) -> None:
        active = {app_name for app_name, names in self._last_matches.items() if names}
        for row in range(self.table.rowCount()):
            name_item = self.table.item(row, 1)
            status_item = self.table.item(row, 3)
            if not name_item or not status_item:
                continue
            status_item.setText("●" if name_item.text() in active else "○")

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._loading or self._suppress_item_change or item.column() != 0:
            return
        name = item.data(Qt.UserRole)
        for app in self.settings.applications:
            if app.name == name:
                app.use = item.checkState() == Qt.Checked
                self.settings_store.save(self.settings)
                self._apply_use_item_style(item)
                self._append_journal(f"{app.name}: Использовать = {app.use}")
                self.logger.info(f"{app.name}: Использовать = {app.use}")
                break

    def _apply_use_item_style(self, item: QTableWidgetItem) -> None:
        checked = item.checkState() == Qt.Checked
        self._suppress_item_change = True
        try:
            item.setText("✔" if checked else "")
            item.setTextAlignment(Qt.AlignCenter)
        finally:
            self._suppress_item_change = False

    def _set_tray_running(self, running: bool) -> None:
        if not hasattr(self, "tray"):
            return
        icon = self._tray_icon_running if running else self._tray_icon_default
        self.tray.setIcon(icon)

        win_icon = self._window_icon_running if running else self._window_icon_default
        self.setWindowIcon(win_icon)
        QApplication.setWindowIcon(win_icon)

        if hasattr(self, "_tray_start_action") and hasattr(self, "_tray_stop_action"):
            self._tray_start_action.setEnabled(not running)
            self._tray_stop_action.setEnabled(running)
        # if checked:
        #     item.setBackground(Qt.GlobalColor.green)
        # else:
        #     item.setBackground(Qt.GlobalColor.lightGray)

    def _append_journal(self, text: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.journal.appendPlainText(f"{timestamp} {text}")

    def _format_multiline(self, items: list[str], chunk: int = 4) -> str:
        lines = []
        for i in range(0, len(items), chunk):
            lines.append("  " + ", ".join(items[i : i + chunk]))
        return "\n".join(lines)

    def _notify(self, title: str, message: str) -> None:
        if self.settings.notifications.tray:
            self.tray.showMessage(title, message)
        if self.settings.notifications.in_app:
            self._notify_in_app(f"{title}: {message}")
        if self.settings.notifications.sound:
            QApplication.beep()

    def _notify_in_app(self, message: str) -> None:
        self.banner.setText(message)
        self.banner.setVisible(True)
        QTimer.singleShot(4000, lambda: self.banner.setVisible(False))

    def _update_status(self, status: str) -> None:
        self.statusBar().showMessage(
            f"Статус: {status} | poll={self.settings.poll_interval_seconds}s | /{self.settings.mask_prefix}"
        )

    def _update_controls_state(self, running: bool) -> None:
        self.start_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.DoubleClick, QSystemTrayIcon.Trigger):
            self._restore_from_tray()

    def _conf_dir(self) -> Path:
        return (self.base_dir / self.settings.conf_dir).resolve()
    
    def _conf_path(self, conf_value: str) -> Path:
        path = Path(conf_value)
        if path.is_absolute():
            return path
        return (self._conf_dir() / conf_value).resolve()

    def _ip_file_for_app(self, app: ApplicationConfig) -> Path:
        name = app.name.replace(" ", "_")
        filename = "".join(ch for ch in name if ch.isalnum() or ch in "_.-") + ".txt"
        return (self.base_dir / self.settings.ip_dir / filename).resolve()

    def _open_settings(self) -> None:
        dialog = SettingsDialog(
            self.settings.poll_interval_seconds,
            self.settings.notifications.tray,
            self.settings.notifications.in_app,
            self.settings.notifications.sound,
            self.settings.mask_prefix,
        )
        if dialog.exec() != QDialog.Accepted:
            return
        poll, tray, in_app, sound, mask_prefix = dialog.get_result()
        self.settings.poll_interval_seconds = poll
        self.settings.notifications.tray = tray
        self.settings.notifications.in_app = in_app
        self.settings.notifications.sound = sound
        self.settings.mask_prefix = mask_prefix
        self.settings_store.save(self.settings)
        if self.worker and self.worker.isRunning():
            self._stop_monitoring()
            self._start_monitoring()
        self._append_journal("Настройки обновлены")

    def closeEvent(self, event) -> None:
        self._stop_monitoring()
        event.accept()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and self.isMinimized():
            self.hide()
