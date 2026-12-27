"""
settings_dialog.py — 设置对话框，可视化编辑所有配置项
"""
from PyQt5.QtWidgets import (
    QDialog, QTabWidget, QWidget, QFormLayout, QLineEdit,
    QSlider, QSpinBox, QComboBox, QTextEdit, QPushButton,
    QHBoxLayout, QVBoxLayout, QFileDialog, QLabel, QMessageBox,
    QCheckBox,
)
from PyQt5.QtCore import Qt
from config import cfg, DEFAULTS, is_unconfigured_api_key, relative_to_tts_dir
from memory import clear_facts, load_facts


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.resize(560, 640)
        self.setMinimumSize(480, 520)
        self.setStyleSheet(
            "QDialog { background-color: #100E16; }"

            "QTabWidget::pane {"
            "  border: 1px solid rgba(255,255,255,0.06);"
            "  background: #17141E; border-radius: 0 0 14px 14px;"
            "}"
            "QTabBar::tab {"
            "  background: transparent; color: #8E869C;"
            "  padding: 10px 22px; font-size: 13px; font-weight: 600;"
            "  border: none; margin-right: 4px;"
            "}"
            "QTabBar::tab:selected {"
            "  color: #F7F3EE;"
            "  border-bottom: 2px solid #E08AAA;"
            "}"
            "QTabBar::tab:hover:!selected { color: #E7D7EA; }"

            "QLabel { color: #C9C0D4; font-size: 13px; background: transparent; }"

            "QLineEdit, QTextEdit, QSpinBox, QComboBox {"
            "  background: rgba(255,255,255,0.04); color: #F6F1EA;"
            "  border: 1px solid rgba(255,255,255,0.08);"
            "  border-radius: 10px; padding: 8px 12px; font-size: 13px;"
            "}"
            "QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus {"
            "  border-color: rgba(224, 138, 170, 0.7);"
            "}"
            "QSpinBox::up-button, QSpinBox::down-button {"
            "  background: rgba(255,255,255,0.06);"
            "  border: none; width: 18px;"
            "}"
            "QComboBox::drop-down { border: none; width: 28px; }"
            "QComboBox QAbstractItemView {"
            "  background: #1C1824; color: #F6F1EA;"
            "  selection-background-color: rgba(224, 138, 170, 0.28);"
            "  border: 1px solid rgba(255,255,255,0.08);"
            "  outline: none;"
            "}"

            "QSlider::groove:horizontal {"
            "  height: 4px; background: rgba(255,255,255,0.08); border-radius: 2px;"
            "}"
            "QSlider::sub-page:horizontal {"
            "  background: #E08AAA; border-radius: 2px;"
            "}"
            "QSlider::handle:horizontal {"
            "  width: 16px; height: 16px; margin: -6px 0;"
            "  background: #F7F3EE; border-radius: 8px; border: none;"
            "}"

            "QPushButton { border-radius: 12px; padding: 9px 18px; font-size: 13px; font-weight: 700; }"

            "QCheckBox { color: #F6F1EA; spacing: 8px; background: transparent; }"
            "QCheckBox::indicator {"
            "  width: 16px; height: 16px; border-radius: 4px;"
            "  border: 1px solid rgba(255,255,255,0.18);"
            "  background: rgba(255,255,255,0.04);"
            "}"
            "QCheckBox::indicator:checked {"
            "  background: #E08AAA; border-color: #E08AAA;"
            "}"
        )

        self._build_ui()
        self._load_values()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(16)

        tabs = QTabWidget()
        tabs.addTab(self._llm_tab(), "模型")
        tabs.addTab(self._tts_tab(), "语音")
        tabs.addTab(self._persona_tab(), "角色")
        root.addWidget(tabs)

        # 底部按钮
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        _secondary_style = (
            "QPushButton {"
            "  background: rgba(255,255,255,0.04);"
            "  color: #C9C0D4;"
            "  border: 1px solid rgba(255,255,255,0.08);"
            "}"
            "QPushButton:hover {"
            "  background: rgba(255,255,255,0.08);"
            "  color: #F7F3EE;"
            "}")

        reset_btn = QPushButton("恢复默认")
        reset_btn.setStyleSheet(_secondary_style)
        reset_btn.clicked.connect(self._reset_defaults)

        cancel_btn = QPushButton("取消")
        cancel_btn.setStyleSheet(_secondary_style)
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton("保存")
        save_btn.setStyleSheet(
            "QPushButton {"
            "  background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "    stop:0 #7C6AD6, stop:1 #E08AAA);"
            "  color: #1A1020; border: none;"
            "}"
            "QPushButton:hover { color: #1A1020; }")
        save_btn.clicked.connect(self._save)

        btn_row.addWidget(reset_btn)
        btn_row.addStretch()
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        root.addLayout(btn_row)

    def _make_form(self) -> QFormLayout:
        form = QFormLayout()
        form.setContentsMargins(24, 20, 24, 20)
        form.setSpacing(14)
        form.setLabelAlignment(Qt.AlignRight)
        return form

    # ── LLM 页 ───────────────────────────────────────────────────────────────
    def _llm_tab(self) -> QWidget:
        w = QWidget()
        form = self._make_form()

        self.llm_key = QLineEdit()
        self.llm_key.setEchoMode(QLineEdit.Password)
        self.llm_key.setPlaceholderText("sk-xxxxxxxx")
        form.addRow("API Key *", self.llm_key)

        self.llm_url = QLineEdit()
        form.addRow("API 地址", self.llm_url)

        self.llm_model = QLineEdit()
        form.addRow("模型名称", self.llm_model)

        self.llm_temp = QSlider(Qt.Horizontal)
        self.llm_temp.setRange(0, 20)
        self.llm_temp_label = QLabel("0.8")
        temp_row = QHBoxLayout()
        temp_row.addWidget(self.llm_temp)
        temp_row.addWidget(self.llm_temp_label)
        self.llm_temp.valueChanged.connect(
            lambda v: self.llm_temp_label.setText(f"{v/10:.1f}")
        )
        form.addRow("创意度", temp_row)

        self.llm_tokens = QSpinBox()
        self.llm_tokens.setRange(50, 2000)
        self.llm_tokens.setSingleStep(50)
        form.addRow("最大回复长度", self.llm_tokens)

        w.setLayout(form)
        return w

    # ── TTS 页 ───────────────────────────────────────────────────────────────
    def _tts_tab(self) -> QWidget:
        w = QWidget()
        form = self._make_form()

        self.tts_url = QLineEdit()
        form.addRow("TTS 服务地址", self.tts_url)

        self.tts_sovits = QLineEdit()
        self.tts_sovits.setPlaceholderText("v2 的 SoVITS .pth")
        form.addRow("SoVITS 模型", self._path_row(
            self.tts_sovits, "选择 SoVITS 模型", "模型文件 (*.pth);;所有文件 (*)"
        ))

        self.tts_gpt = QLineEdit()
        self.tts_gpt.setPlaceholderText("v2 的 GPT .ckpt")
        form.addRow("GPT 模型", self._path_row(
            self.tts_gpt, "选择 GPT 模型", "模型文件 (*.ckpt);;所有文件 (*)"
        ))

        self.tts_autoplay = QCheckBox("回复后自动播放语音")
        form.addRow("", self.tts_autoplay)

        self.tts_speak_ja = QCheckBox("语音说对应的日语")
        self.tts_speak_ja.setToolTip("聊天仍显示中文。朗读前会把这句话译成口语日语再合成。")
        self.tts_speak_ja.toggled.connect(self._sync_speech_language)
        form.addRow("", self.tts_speak_ja)

        self.tts_wav = QLineEdit()
        wav_row = QHBoxLayout()
        wav_row.addWidget(self.tts_wav)
        pick_btn = QPushButton("浏览...")
        pick_btn.setStyleSheet(
            "QPushButton {"
            "  background: rgba(255,255,255,0.05); color: #E7D7EA;"
            "  padding: 8px 14px; border-radius: 10px; font-size: 12px;"
            "  border: 1px solid rgba(255,255,255,0.08);"
            "}"
            "QPushButton:hover {"
            "  background: rgba(255,255,255,0.1); color: #F7F3EE;"
            "}")
        pick_btn.clicked.connect(lambda: self._pick_wav())
        wav_row.addWidget(pick_btn)
        form.addRow("参考音频", wav_row)

        self.tts_prompt = QLineEdit()
        form.addRow("参考文本", self.tts_prompt)

        self.tts_plang = QComboBox()
        self.tts_plang.addItems(["zh", "en", "ja", "yue", "ko"])
        form.addRow("参考语言", self.tts_plang)

        self.tts_tlang = QComboBox()
        self.tts_tlang.addItems(["zh", "en", "ja", "yue", "ko"])
        form.addRow("合成语言", self.tts_tlang)

        w.setLayout(form)
        return w

    def _sync_speech_language(self, speak_japanese: bool):
        self.tts_tlang.setEnabled(not speak_japanese)

    # ── 角色页 ──────────────────────────────────────────────────────────────
    def _persona_tab(self) -> QWidget:
        w = QWidget()
        form = self._make_form()

        self.per_name = QLineEdit()
        form.addRow("AI 名字", self.per_name)

        self.per_prompt = QTextEdit()
        self.per_prompt.setMaximumHeight(160)
        form.addRow("系统 Prompt", self.per_prompt)

        self.per_history = QSpinBox()
        self.per_history.setRange(1, 100)
        self.per_history.setToolTip("一轮包含你说的一句和对方的回复")
        form.addRow("对话历史轮数", self.per_history)

        self.per_memory = QTextEdit()
        self.per_memory.setReadOnly(True)
        self.per_memory.setMaximumHeight(120)
        self.per_memory.setPlaceholderText("聊过之后，这里会留下少量事实。清空对话不会清掉这些。")
        form.addRow("记得的事", self.per_memory)

        clear_mem = QPushButton("清空记忆")
        clear_mem.setStyleSheet(
            "QPushButton {"
            "  background: rgba(255,255,255,0.05); color: #E7D7EA;"
            "  padding: 8px 14px; border-radius: 10px; font-size: 12px;"
            "  border: 1px solid rgba(255,255,255,0.08);"
            "}"
            "QPushButton:hover {"
            "  background: rgba(255,255,255,0.1); color: #F7F3EE;"
            "}"
        )
        clear_mem.clicked.connect(self._clear_memory)
        form.addRow("", clear_mem)

        w.setLayout(form)
        return w

    # ── 数据读写 ──────────────────────────────────────────────────────────────
    def _load_values(self):
        key = "" if is_unconfigured_api_key(cfg.DEEPSEEK_API_KEY) else cfg.DEEPSEEK_API_KEY
        self.llm_key.setText(key)
        self.llm_url.setText(cfg.DEEPSEEK_BASE_URL)
        self.llm_model.setText(cfg.DEEPSEEK_MODEL)
        temp_int = int(round(cfg.TEMPERATURE * 10))
        self.llm_temp.setValue(temp_int)
        self.llm_temp_label.setText(f"{temp_int/10:.1f}")
        self.llm_tokens.setValue(cfg.MAX_TOKENS)

        self.tts_url.setText(cfg.SOVITS_URL)
        self.tts_sovits.setText(cfg.SOVITS_WEIGHTS)
        self.tts_gpt.setText(cfg.GPT_WEIGHTS)
        self.tts_autoplay.setChecked(cfg.TTS_AUTOPLAY)
        self.tts_speak_ja.setChecked(cfg.TTS_SPEAK_JAPANESE)
        self.tts_wav.setText(cfg.REFER_WAV_PATH)
        self.tts_prompt.setText(cfg.PROMPT_TEXT)
        self.tts_plang.setCurrentText(cfg.PROMPT_LANGUAGE)
        self.tts_tlang.setCurrentText(cfg.TEXT_LANGUAGE)

        self.per_name.setText(cfg.AI_NAME)
        self.per_prompt.setPlainText(cfg.SYSTEM_PROMPT)
        self.per_history.setValue(cfg.MAX_HISTORY)
        self.per_memory.setPlainText("\n".join(load_facts()))
        self._sync_speech_language(self.tts_speak_ja.isChecked())

    def _save(self):
        if is_unconfigured_api_key(self.llm_key.text()):
            QMessageBox.warning(self, "提示", "请填写有效的 API Key")
            return

        updates = {
            "DEEPSEEK_API_KEY":  self.llm_key.text().strip(),
            "DEEPSEEK_BASE_URL": self.llm_url.text().strip(),
            "DEEPSEEK_MODEL":    self.llm_model.text().strip(),
            "TEMPERATURE":       self.llm_temp.value() / 10,
            "MAX_TOKENS":        self.llm_tokens.value(),
            "SOVITS_URL":        self.tts_url.text().strip(),
            "SOVITS_WEIGHTS":    self.tts_sovits.text().strip(),
            "GPT_WEIGHTS":       self.tts_gpt.text().strip(),
            "TTS_AUTOPLAY":      "1" if self.tts_autoplay.isChecked() else "0",
            "TTS_SPEAK_JAPANESE": "1" if self.tts_speak_ja.isChecked() else "0",
            "REFER_WAV_PATH":    self.tts_wav.text().strip(),
            "PROMPT_TEXT":       self.tts_prompt.text().strip(),
            "PROMPT_LANGUAGE":   self.tts_plang.currentText(),
            "TEXT_LANGUAGE":     self.tts_tlang.currentText(),
            "AI_NAME":           self.per_name.text().strip(),
            "SYSTEM_PROMPT":     self.per_prompt.toPlainText().strip(),
            "MAX_HISTORY":       self.per_history.value(),
        }
        cfg.save_to_env(updates)
        self.accept()

    def _reset_defaults(self):
        self.llm_key.clear()
        self.llm_url.setText(DEFAULTS["DEEPSEEK_BASE_URL"])
        self.llm_model.setText(DEFAULTS["DEEPSEEK_MODEL"])
        self.llm_temp.setValue(int(float(DEFAULTS["TEMPERATURE"]) * 10))
        self.llm_tokens.setValue(int(DEFAULTS["MAX_TOKENS"]))
        self.tts_url.setText(DEFAULTS["SOVITS_URL"])
        self.tts_sovits.setText(DEFAULTS["SOVITS_WEIGHTS"])
        self.tts_gpt.setText(DEFAULTS["GPT_WEIGHTS"])
        self.tts_autoplay.setChecked(DEFAULTS["TTS_AUTOPLAY"] == "1")
        self.tts_speak_ja.setChecked(DEFAULTS["TTS_SPEAK_JAPANESE"] == "1")
        self.tts_wav.setText(DEFAULTS["REFER_WAV_PATH"])
        self.tts_prompt.setText(DEFAULTS["PROMPT_TEXT"])
        self.tts_plang.setCurrentText(DEFAULTS["PROMPT_LANGUAGE"])
        self.tts_tlang.setCurrentText(DEFAULTS["TEXT_LANGUAGE"])
        self.per_name.setText(DEFAULTS["AI_NAME"])
        self.per_prompt.setPlainText(DEFAULTS["SYSTEM_PROMPT"])
        self.per_history.setValue(int(DEFAULTS["MAX_HISTORY"]))

    def _clear_memory(self):
        box = QMessageBox(self)
        box.setWindowTitle("清空记忆")
        box.setText("记下的事会删掉。聊天记录还在。")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("清空")
        box.button(QMessageBox.No).setText("取消")
        box.setDefaultButton(QMessageBox.No)
        if box.exec_() != QMessageBox.Yes:
            return
        clear_facts()
        self.per_memory.clear()

    def _browse_button(self, title: str, file_filter: str, target: QLineEdit, relative: bool):
        button = QPushButton("浏览...")
        button.setStyleSheet(
            "QPushButton {"
            "  background: rgba(255,255,255,0.05); color: #E7D7EA;"
            "  padding: 8px 14px; border-radius: 10px; font-size: 12px;"
            "  border: 1px solid rgba(255,255,255,0.08);"
            "}"
            "QPushButton:hover {"
            "  background: rgba(255,255,255,0.1); color: #F7F3EE;"
            "}")

        def choose():
            path, _ = QFileDialog.getOpenFileName(self, title, "", file_filter)
            if not path:
                return
            target.setText(relative_to_tts_dir(path) if relative else path)

        button.clicked.connect(choose)
        return button

    def _path_row(self, target: QLineEdit, title: str, file_filter: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(target)
        row.addWidget(self._browse_button(title, file_filter, target, relative=True))
        return row

    def _pick_wav(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择参考音频", "", "WAV 文件 (*.wav);;所有文件 (*)")
        if path:
            self.tts_wav.setText(relative_to_tts_dir(path))
