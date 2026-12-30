"""OCT desktop launcher. One Qt event loop and sequential background jobs."""
import os
import subprocess
import sys
import zipfile

from PySide6.QtCore import Qt, QObject, Signal, Slot, QRunnable, QThreadPool, QLockFile
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QComboBox,
                               QVBoxLayout, QHBoxLayout, QProgressBar, QButtonGroup, QMessageBox)
import backend as api

STYLE = """
QWidget {background:#f5f7fb;color:#1b273c;font:14px "Microsoft YaHei";}
QLabel#brand {color:#3152a4;font-weight:700;letter-spacing:1px;}
QLabel#title {font-size:26px;font-weight:700;}
QLabel#sub {color:#586783;font-size:12px;}
QLabel#label {font-weight:600;}
QComboBox,QPushButton {border:1px solid #cbd4e4;background:white;border-radius:8px;
    padding:0 12px;min-height:40px;}
QComboBox:focus,QPushButton:hover {border-color:#4064bf;}
QComboBox::drop-down {width:32px;border:none;}
QComboBox QAbstractItemView {background:white;selection-background-color:#dae6ff;selection-color:#153b98;}
QPushButton:checked {background:#e2ebff;border-color:#4166cb;color:#234599;font-weight:600;}
QPushButton#primary {background:#244fc1;color:white;font-weight:600;min-height:46px;border:none;}
QPushButton#primary:hover {background:#163da5;}
QPushButton:disabled,QComboBox:disabled,QPushButton#primary:disabled {
    color:#8995a8;background:#e6ebf3;border-color:#e1e6f0;}
QProgressBar {background:#dde4f0;border:none;border-radius:3px;max-height:6px;}
QProgressBar::chunk {background:#3062c7;border-radius:3px;}
"""


class Signals(QObject):
    progress = Signal(int, str)
    done = Signal(str, object)
    failed = Signal(str, str)


class Job(QRunnable):
    def __init__(self, kind, work):
        super().__init__()
        self.kind, self.work, self.signals = kind, work, Signals()

    def run(self):
        try:
            result = self.work(self.signals.progress.emit)
        except api.LaunchError as e:
            self.signals.failed.emit(self.kind, str(e))
        except subprocess.TimeoutExpired:
            self.signals.failed.emit(self.kind, "操作超时，请检查安装目录和现有 Codex 进程。")
        except (OSError, zipfile.BadZipFile) as e:
            self.signals.failed.emit(self.kind, f"文件操作失败，请检查空间、文件完整性和本地权限（{type(e).__name__}）。")
        except Exception as e:
            self.signals.failed.emit(self.kind, f"操作未完成（{type(e).__name__}）。请检查 Rez 环境和安装包。")
        else:
            self.signals.done.emit(self.kind, result)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        if not QFontDatabase.hasFamily("Microsoft YaHei"):
            for name in ("msyh.ttc", "msyhbd.ttc"):
                QFontDatabase.addApplicationFont(os.path.join(os.environ["SystemRoot"], "Fonts", name))
        self.setWindowTitle("OCT Codex  |  十月文化")
        self.setMinimumWidth(530)
        self.resize(550, 600)
        self.setStyleSheet(STYLE)
        self.info = None
        self.busy = False
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 26)
        layout.setSpacing(10)

        def label(text, name):
            w = QLabel(text)
            w.setTextFormat(Qt.PlainText)
            w.setObjectName(name)
            layout.addWidget(w)
            return w

        label("十月文化    /    OCT CODEX", "brand")
        label("启动 Codex", "title")
        self.install_status = label("正在检查安装环境…", "sub")
        layout.addSpacing(8)
        row = QHBoxLayout()
        row.addWidget(QLabel("ShotGrid  ·  " + (os.environ.get("USERNAME") or "未识别登录用户")), 1)
        self.reload = QPushButton("刷新模型")
        self.reload.clicked.connect(self.refresh)
        row.addWidget(self.reload)
        layout.addLayout(row)
        label("192.168.16.66  ·  仅在可信内网使用，HTTP 传输未加密", "sub")
        layout.addSpacing(5)
        label("模型", "label")
        self.model = QComboBox()
        self.model.setPlaceholderText("获取列表后选择模型")
        self.model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.model.setMaxVisibleItems(12)
        self.model.currentIndexChanged.connect(self.controls)
        layout.addWidget(self.model)
        layout.addSpacing(5)
        label("思考等级", "label")
        row = QHBoxLayout()
        self.levels = QButtonGroup(self)
        for i, caption in enumerate(("Light", "Medium", "High")):
            button = QPushButton(caption)
            button.setCheckable(True)
            self.levels.addButton(button, i)
            row.addWidget(button)
        self.levels.button(1).setChecked(True)
        layout.addLayout(row)
        self.level_hint = label("Medium 适合日常编程和排错", "sub")
        self.levels.idClicked.connect(self.describe_effort)
        layout.addStretch()
        self.note = label("正在准备…", "sub")
        self.note.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        layout.addWidget(self.bar)
        self.go = QPushButton("应用配置并启动")
        self.go.setObjectName("primary")
        self.go.clicked.connect(self.start)
        layout.addWidget(self.go)
        self.personal = QPushButton("清理公司网关配置")
        self.personal.clicked.connect(self.start_personal)
        layout.addWidget(self.personal)
        self.job = None
        self.run_job("prepare", api.prepare)

    def describe_effort(self, index):
        self.level_hint.setText(("Light 适合简短问答和局部修改", "Medium 适合日常编程和排错",
                                 "High 适合复杂分析，可能耗时更长")[index])

    def controls(self):
        ready = bool(self.info) and not self.busy
        self.reload.setEnabled(ready)
        self.personal.setEnabled(ready)
        listed = ready and self.model.currentIndex() >= 0
        self.model.setEnabled(ready and self.model.count() > 0)
        for button in self.levels.buttons():
            button.setEnabled(listed)
        self.go.setEnabled(not self.busy and (not self.info or listed))
        self.go.setText("重试安装检测" if not self.info and not self.busy else "应用配置并启动")

    @Slot(int, str)
    def status(self, value, message):
        self.bar.setRange(0, 0 if value < 0 else 100)
        self.bar.setValue(max(0, value))
        self.note.setStyleSheet("")
        self.note.setText(f"{message}    {value}%" if 0 < value < 100 else message)

    def run_job(self, kind, work):
        self.busy = True
        self.controls()
        job = Job(kind, work)
        self.job = job
        job.signals.progress.connect(self.status)
        job.signals.done.connect(self.done)
        job.signals.failed.connect(self.failed)
        self.pool.start(job)

    @Slot(str, str)
    def failed(self, kind, message):
        self.busy = False
        if kind == "prepare":
            self.install_status.setText("本地环境尚未就绪")
        self.status(0, message)
        self.note.setStyleSheet("color:#ac3227;")
        if message.startswith(api.MISSING):
            self.model.clear()
            QMessageBox.warning(self, "ShotGrid", message)
        self.controls()

    @Slot(str, object)
    def done(self, kind, result):
        self.busy = False
        if kind == "prepare":
            self.info = result
            state = "安装或更新完成" if self.info.get("installed") else "版本校验通过"
            self.install_status.setText(f"{state}    ·    OCT 离线版")
            if self.info.get("personal"):
                self.personal.setText("使用个人订阅启动")
                self.reload.setText("获取公司模型")
                self.status(100, "个人订阅模式。要恢复公司网关，请获取公司模型并应用配置。")
                self.controls()
                return
            level = self.info.get("model_reasoning_effort")
            if level in api.EFFORTS:
                self.levels.button(api.EFFORTS.index(level)).setChecked(True)
                self.describe_effort(api.EFFORTS.index(level))
            self.refresh()
            return
        elif kind == "models":
            self.model.clear()
            self.model.addItems(result)
            preferred = self.info.get("model")
            selected = preferred if preferred in result else api.DEFAULT
            self.model.setCurrentIndex(result.index(selected) if selected in result else -1)
            self.reload.setText("刷新模型")
            self.status(100, f"已获取 {len(result)} 个模型。请选择模型和思考等级。")
        else:
            self.status(100, "已启动 Codex")
            self.close()
        self.controls()

    def refresh(self):
        if self.busy or not self.info:
            return
        self.model.clear()
        self.status(-1, "正在查询 ShotGrid 账户和可用模型…")
        self.run_job("models", lambda emit: api.authorized_models(self.info))

    def start_personal(self):
        if self.busy or not self.info:
            return
        if not self.info.get("personal"):
            answer = QMessageBox.question(
                self, "清理公司网关配置",
                "将移除本机 OCT 网关地址、活动密钥和公司模型设置，保留 AGENTS.md、会话和加密历史备份。\n\n"
                "随后启动 Codex，可使用个人 ChatGPT 订阅登录。需要能访问官方服务，"
                "请确认公司允许使用个人账户处理相关数据。继续吗？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
        self.run_job("personal", lambda emit: api.launch_personal(self.info, emit))

    def start(self):
        if self.busy:
            return
        if not self.info:
            self.run_job("prepare", api.prepare)
            return
        model = self.model.currentText()
        level = api.EFFORTS[self.levels.checkedId()]
        app = self.info
        self.run_job("launch", lambda emit: api.launch(app, model, level, emit))

    def closeEvent(self, event):
        if self.busy:
            self.note.setText("后台任务正在运行，请等待本次操作结束。")
            event.ignore()
        else:
            event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    lock = QLockFile(str(api.local_path(os.environ["LOCALAPPDATA"]) / "oct-codex-launch.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None, "OCT Codex", "启动器已在运行，或本地目录不可写。")
        sys.exit(1)
    window = Window()
    window.show()
    sys.exit(app.exec())
