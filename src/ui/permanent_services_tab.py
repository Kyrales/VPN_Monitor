from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from domain.types import PermanentServiceConfig, Settings
from integrations.google_fetcher import fetch_google_ips
from integrations.logger import Logger
from integrations.settings_store import SettingsStore
from ui.dialogs import PermanentServiceDialog


class PermanentServicesTab(QWidget):
    def __init__(
        self,
        settings: Settings,
        store: SettingsStore,
        logger: Logger,
        conf_dir: Path,
        on_change_callback: Callable[[str], None],
    ) -> None:
        super().__init__()
        self.settings = settings
        self.store = store
        self.logger = logger
        self.conf_dir = conf_dir
        self.on_change = on_change_callback
        self._suppress_item_change = False
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout()

        btn_layout = QHBoxLayout()
        self.btn_add = QPushButton("Добавить")
        self.btn_edit = QPushButton("Изменить")
        self.btn_del = QPushButton("Удалить")
        self.btn_google = QPushButton("Обновить автоматически адреса")

        btn_layout.addWidget(self.btn_add)
        btn_layout.addWidget(self.btn_edit)
        btn_layout.addWidget(self.btn_del)
        btn_layout.addWidget(self.btn_google)
        btn_layout.addStretch()

        layout.addLayout(btn_layout)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Сервис", "Использовать", "Конфиги", "AllowedIP"])
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        layout.addWidget(self.table)

        self.setLayout(layout)

        self.btn_add.clicked.connect(self._add)
        self.btn_edit.clicked.connect(self._edit)
        self.btn_del.clicked.connect(self._delete)
        self.btn_google.clicked.connect(self._update_google)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.itemChanged.connect(self._on_item_changed)

        self._refresh()
        self._update_buttons()

    def _refresh(self) -> None:
        self.table.setRowCount(0)
        self._suppress_item_change = True
        try:
            for srv in self.settings.permanent_services:
                row = self.table.rowCount()
                self.table.insertRow(row)

                name_item = QTableWidgetItem(srv.service_name)
                name_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
                self.table.setItem(row, 0, name_item)

                use_item = QTableWidgetItem()
                use_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                use_item.setCheckState(Qt.Checked if srv.use else Qt.Unchecked)
                use_item.setData(Qt.UserRole, srv.service_name)
                self._apply_use_style(use_item)
                self.table.setItem(row, 1, use_item)

                confs = ", ".join(srv.conf_files)
                conf_item = QTableWidgetItem(confs)
                conf_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
                self.table.setItem(row, 2, conf_item)

                # Truncate AllowedIP for display
                ip_text = srv.allowed_ips
                if len(ip_text) > 50:
                    ip_text = ip_text[:47] + "..."
                ip_item = QTableWidgetItem(ip_text)
                ip_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
                self.table.setItem(row, 3, ip_item)
        finally:
            self._suppress_item_change = False

    def _apply_use_style(self, item: QTableWidgetItem) -> None:
        checked = item.checkState() == Qt.Checked
        item.setText("✔" if checked else "")
        item.setTextAlignment(Qt.AlignCenter)

    def _update_buttons(self) -> None:
        selected = self.table.selectedItems()
        has_selection = bool(selected)
        self.btn_edit.setEnabled(has_selection)
        self.btn_del.setEnabled(has_selection)
        
        is_google = False
        if has_selection:
            row = selected[0].row()
            name_item = self.table.item(row, 0)
            if name_item and name_item.text().lower() == "google":
                is_google = True
        
        self.btn_google.setEnabled(is_google)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._suppress_item_change or item.column() != 1:
            return
        
        name = item.data(Qt.UserRole)
        for srv in self.settings.permanent_services:
            if srv.service_name == name:
                srv.use = item.checkState() == Qt.Checked
                self.store.save(self.settings)
                self._suppress_item_change = True
                self._apply_use_style(item)
                self._suppress_item_change = False
                self.logger.info(f"Постоянный сервис {name}: Использовать = {srv.use}")
                self.on_change(f"Изменен статус сервиса {name}")
                break

    def _selected_service(self) -> PermanentServiceConfig | None:
        selected = self.table.selectedItems()
        if not selected:
            return None
        row = selected[0].row()
        name_item = self.table.item(row, 0)
        if not name_item:
            return None
        name = name_item.text()
        for srv in self.settings.permanent_services:
            if srv.service_name == name:
                return srv
        return None

    def _add(self) -> None:
        dialog = PermanentServiceDialog("Добавить сервис", self.conf_dir)
        if dialog.exec() != QDialog.Accepted:
            return
        res = dialog.get_result()
        if not res:
            return
        self.settings.permanent_services.append(res)
        self.store.save(self.settings)
        self._refresh()
        self.logger.info(f"Добавлен постоянный сервис {res.service_name}")
        self.on_change(f"Добавлен сервис {res.service_name}")

    def _edit(self) -> None:
        srv = self._selected_service()
        if not srv:
            return
        dialog = PermanentServiceDialog("Изменить сервис", self.conf_dir, srv)
        if dialog.exec() != QDialog.Accepted:
            return
        res = dialog.get_result()
        if not res:
            return
        srv.service_name = res.service_name
        srv.use = res.use
        srv.conf_files = res.conf_files
        srv.allowed_ips = res.allowed_ips
        srv.process_mask_prefix = res.process_mask_prefix
        self.store.save(self.settings)
        self._refresh()
        self.logger.info(f"Изменен постоянный сервис {srv.service_name}")
        self.on_change(f"Изменен сервис {srv.service_name}")

    def _delete(self) -> None:
        srv = self._selected_service()
        if not srv:
            return
        confirm = QMessageBox.question(self, "Удалить", f"Удалить сервис {srv.service_name}?")
        if confirm != QMessageBox.Yes:
            return
        self.settings.permanent_services = [s for s in self.settings.permanent_services if s.service_name != srv.service_name]
        self.store.save(self.settings)
        self._refresh()
        self.logger.info(f"Удален постоянный сервис {srv.service_name}")
        self.on_change(f"Удален сервис {srv.service_name}")

    def _update_google(self) -> None:
        srv = self._selected_service()
        if not srv or srv.service_name.lower() != "google":
            return
        
        self.on_change("Загрузка IP Google...")
        # Run in thread ideally, but blocking is OK for now as per constraints (no heavy async)
        # But wait, fetch_google_ips does network request. UI will freeze.
        # User tolerates small freeze or we use QThread.
        # Given constraints, I'll do it synchronously but with exception handling.
        try:
            prefixes = fetch_google_ips()
            
            old_set = {ip.strip() for ip in srv.allowed_ips.split(",") if ip.strip()}
            new_set = set(prefixes)
            
            removed_count = len(old_set - new_set)
            added_count = len(new_set - old_set)
            
            srv.allowed_ips = ", ".join(prefixes)
            self.store.save(self.settings)
            self._refresh()
            
            msg = f"Google IPs обновлены. Удалено старых: {removed_count}, Добавлено новых: {added_count}"
            self.logger.info(msg)
            self.on_change(msg)
            QMessageBox.information(self, "Успех", msg)
        except Exception as e:
            self.logger.error(f"Error updating Google IPs: {e}")
            self.on_change(f"Ошибка обновления Google: {e}")
            QMessageBox.critical(self, "Ошибка", str(e))
