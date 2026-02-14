from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QPlainTextEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from domain.types import ApplicationConfig, PermanentServiceConfig


class AppDialog(QDialog):
    def __init__(self, title: str, conf_dir: Path, app: ApplicationConfig | None = None) -> None:
        super().__init__()
        self.setWindowTitle(title)
        self.conf_dir = conf_dir
        self.name_input = QLineEdit()
        self.conf_list = QListWidget()
        self.use_checkbox = QCheckBox("Использовать")

        form_layout = QVBoxLayout()
        form_layout.addWidget(QLabel("Имя процесса"))
        form_layout.addWidget(self.name_input)

        form_layout.addWidget(QLabel("Конфиги"))
        form_layout.addWidget(self.conf_list)

        conf_buttons = QHBoxLayout()
        add_btn = QPushButton("Добавить конфиг")
        remove_btn = QPushButton("Удалить")
        conf_buttons.addWidget(add_btn)
        conf_buttons.addWidget(remove_btn)
        form_layout.addLayout(conf_buttons)

        form_layout.addWidget(self.use_checkbox)

        actions = QHBoxLayout()
        save_btn = QPushButton("Сохранить")
        cancel_btn = QPushButton("Отмена")
        actions.addWidget(save_btn)
        actions.addWidget(cancel_btn)

        wrapper = QWidget()
        wrapper.setLayout(form_layout)

        root = QVBoxLayout()
        root.addWidget(wrapper)
        root.addLayout(actions)
        self.setLayout(root)

        add_btn.clicked.connect(self._add_conf)
        remove_btn.clicked.connect(self._remove_conf)
        save_btn.clicked.connect(self.accept)
        cancel_btn.clicked.connect(self.reject)

        if app:
            self.name_input.setText(app.name)
            self.use_checkbox.setChecked(app.use)
            for conf in app.conf_files:
                self.conf_list.addItem(conf)
        else:
            self.use_checkbox.setChecked(True)

    def get_result(self) -> ApplicationConfig | None:
        name = self.name_input.text().strip()
        if not name:
            return None
        confs = [self.conf_list.item(i).text() for i in range(self.conf_list.count())]
        use = self.use_checkbox.isChecked()
        return ApplicationConfig(name=name, conf_files=confs, use=use)

    def _add_conf(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Выбрать конфиг", str(self.conf_dir))
        if not file_path:
            return
        file_path = Path(file_path).resolve()
        conf_dir = self.conf_dir.resolve()
        if file_path.is_relative_to(conf_dir):
            name = file_path.name
        else:
            name = str(file_path)
        for i in range(self.conf_list.count()):
            if self.conf_list.item(i).text() == name:
                return
        self.conf_list.addItem(name)

    def _remove_conf(self) -> None:
        for item in self.conf_list.selectedItems():
            row = self.conf_list.row(item)
            self.conf_list.takeItem(row)


class SettingsDialog(QDialog):
    def __init__(
        self, poll_interval: int, tray: bool, in_app: bool, sound: bool, mask_prefix: int
    ) -> None:
        super().__init__()
        self.setWindowTitle("Настройки")

        layout = QVBoxLayout()
        layout.addWidget(QLabel("Интервал опроса (сек)"))
        self.poll_input = QSpinBox()
        self.poll_input.setMinimum(1)
        self.poll_input.setMaximum(60)
        self.poll_input.setValue(poll_interval)
        layout.addWidget(self.poll_input)

        layout.addWidget(QLabel("Маска AllowedIPs"))
        self.mask_input = QSpinBox()
        self.mask_input.setMinimum(8)
        self.mask_input.setMaximum(32)
        self.mask_input.setSingleStep(8)
        self.mask_input.setValue(mask_prefix)
        layout.addWidget(self.mask_input)

        self.tray_checkbox = QCheckBox("Системные уведомления")
        self.tray_checkbox.setChecked(tray)
        layout.addWidget(self.tray_checkbox)

        self.in_app_checkbox = QCheckBox("Уведомления в приложении")
        self.in_app_checkbox.setChecked(in_app)
        layout.addWidget(self.in_app_checkbox)

        self.sound_checkbox = QCheckBox("Звук уведомлений")
        self.sound_checkbox.setChecked(sound)
        layout.addWidget(self.sound_checkbox)

        actions = QHBoxLayout()
        save_btn = QPushButton("Сохранить")
        cancel_btn = QPushButton("Отмена")
        actions.addWidget(save_btn)
        actions.addWidget(cancel_btn)
        layout.addLayout(actions)
        self.setLayout(layout)

        save_btn.clicked.connect(self.accept)
        cancel_btn.clicked.connect(self.reject)

    def get_result(self) -> tuple[int, bool, bool, bool, int]:
        return (
            int(self.poll_input.value()),
            self.tray_checkbox.isChecked(),
            self.in_app_checkbox.isChecked(),
            self.sound_checkbox.isChecked(),
            int(self.mask_input.value()),
        )


class PermanentServiceDialog(QDialog):
    def __init__(self, title: str, conf_dir: Path, service: PermanentServiceConfig | None = None) -> None:
        super().__init__()
        self.setWindowTitle(title)
        self.conf_dir = conf_dir

        self.name_input = QLineEdit()
        self.use_checkbox = QCheckBox("Использовать")
        self.process_mask_checkbox = QCheckBox("Обрабатывать маску для конфига (из общих настроек)")
        self.conf_list = QListWidget()
        self.allowed_ips_input = QPlainTextEdit()

        layout = QVBoxLayout()

        layout.addWidget(QLabel("Название сервиса"))
        layout.addWidget(self.name_input)
        layout.addWidget(self.use_checkbox)
        layout.addWidget(self.process_mask_checkbox)

        layout.addWidget(QLabel("Конфиги"))
        layout.addWidget(self.conf_list)

        conf_btns = QHBoxLayout()
        add_btn = QPushButton("Добавить конфиг")
        rem_btn = QPushButton("Удалить")
        conf_btns.addWidget(add_btn)
        conf_btns.addWidget(rem_btn)
        layout.addLayout(conf_btns)

        layout.addWidget(QLabel("AllowedIP (IPv4 или CIDR, через запятую)"))
        layout.addWidget(self.allowed_ips_input)

        actions = QHBoxLayout()
        save_btn = QPushButton("Сохранить")
        cancel_btn = QPushButton("Отмена")
        actions.addWidget(save_btn)
        actions.addWidget(cancel_btn)
        layout.addLayout(actions)

        self.setLayout(layout)

        add_btn.clicked.connect(self._add_conf)
        rem_btn.clicked.connect(self._remove_conf)
        save_btn.clicked.connect(self.accept)
        cancel_btn.clicked.connect(self.reject)

        if service:
            self.name_input.setText(service.service_name)
            self.use_checkbox.setChecked(service.use)
            self.process_mask_checkbox.setChecked(service.process_mask_prefix)
            self.allowed_ips_input.setPlainText(service.allowed_ips)
            for conf in service.conf_files:
                self.conf_list.addItem(conf)
        else:
            self.use_checkbox.setChecked(True)

    def get_result(self) -> PermanentServiceConfig | None:
        name = self.name_input.text().strip()
        if not name:
            return None
        confs = [self.conf_list.item(i).text() for i in range(self.conf_list.count())]
        allowed = self.allowed_ips_input.toPlainText().replace("\n", "").strip()
        return PermanentServiceConfig(
            service_name=name,
            use=self.use_checkbox.isChecked(),
            process_mask_prefix=self.process_mask_checkbox.isChecked(),
            conf_files=confs,
            allowed_ips=allowed,
        )

    def _add_conf(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Выбрать конфиг", str(self.conf_dir))
        if not file_path:
            return
        file_path = Path(file_path).resolve()
        conf_dir = self.conf_dir.resolve()
        if file_path.is_relative_to(conf_dir):
            name = file_path.name
        else:
            name = str(file_path)
        for i in range(self.conf_list.count()):
            if self.conf_list.item(i).text() == name:
                return
        self.conf_list.addItem(name)

    def _remove_conf(self) -> None:
        for item in self.conf_list.selectedItems():
            row = self.conf_list.row(item)
            self.conf_list.takeItem(row)
