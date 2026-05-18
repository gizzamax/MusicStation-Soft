import sys
import numpy as np
from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *
from audio_engine import AudioEngine


class DrumPad(QPushButton):
    def __init__(self, name, sample_name, color="#3498db"):
        super().__init__()
        self.sample_name = sample_name
        self.setFixedSize(80, 70)
        self.setText(name)
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {color};
                color: white;
                border-radius: 6px;
                font-size: 12px;
                font-weight: bold;
            }}
            QPushButton:pressed {{
                background-color: {self._darken(color)};
            }}
        """)

    def _darken(self, color):
        dark = {
            "#e74c3c": "#c0392b", "#e67e22": "#d35400", "#f1c40f": "#f39c12",
            "#2ecc71": "#27ae60", "#9b59b6": "#8e44ad", "#1abc9c": "#16a085"
        }
        return dark.get(color, "#2980b9")


class SynthKey(QPushButton):
    def __init__(self, note, color="#3498db", is_black=False):
        super().__init__()
        self.note = note
        self.is_black = is_black
        if is_black:
            self.setFixedSize(45, 80)
            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: #2c3e50;
                    color: white;
                    border: 2px solid #1a252f;
                    border-radius: 4px;
                    font-size: 10px;
                    font-weight: bold;
                }}
                QPushButton:pressed {{
                    background-color: {color};
                }}
            """)
        else:
            self.setFixedSize(55, 100)
            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: #ecf0f1;
                    color: #2c3e50;
                    border-radius: 4px;
                    font-size: 11px;
                    font-weight: bold;
                }}
                QPushButton:pressed {{
                    background-color: {color};
                }}
            """)
        self.setText(note)


class MusicStationWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.audio = AudioEngine()
        self.sequencer_running = False
        self.sequencer_timer = None
        self.drum_pattern = [[False] * 16 for _ in range(6)]
        self.current_step = 0
        self.step_buttons = []
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("Music Station - 6 каналов + Синтезатор")
        self.setMinimumSize(1200, 800)
        self.setStyleSheet("""
            QMainWindow { background-color: #2c3e50; }
            QGroupBox {
                color: white;
                border: 2px solid #34495e;
                border-radius: 6px;
                margin-top: 10px;
                font-weight: bold;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 6px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #2980b9; }
            QSlider::groove:horizontal {
                height: 4px;
                background: #34495e;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #3498db;
                width: 12px;
                height: 12px;
                margin: -4px 0;
                border-radius: 6px;
            }
            QLabel { color: white; }
            QListWidget { background-color: #34495e; color: white; border: none; }
            QScrollArea { border: none; }
        """)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setSpacing(10)

        left = self._create_drum_panel()
        center = self._create_center_panel()
        right = self._create_mixer_panel()

        main_layout.addWidget(left, 2)
        main_layout.addWidget(center, 3)
        main_layout.addWidget(right, 2)

    def _create_drum_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)

        drum_group = QGroupBox("Drum Machine (6 семплов)")
        drum_layout = QVBoxLayout()

        pads_layout = QGridLayout()
        pads = [
            ("KICK", "kick", "#e74c3c"),
            ("SNARE", "snare", "#e67e22"),
            ("HIHAT", "hihat", "#f1c40f"),
            ("CLAP", "clap", "#2ecc71"),
            ("TOM", "tom", "#9b59b6"),
            ("CRASH", "crash", "#1abc9c")
        ]

        self.drum_buttons = []
        for i, (name, sample, color) in enumerate(pads):
            btn = DrumPad(name, sample, color)
            btn.clicked.connect(lambda checked, s=sample: self.audio.play_sample(s, 0.6))
            pads_layout.addWidget(btn, i // 2, i % 2)
            self.drum_buttons.append(btn)

        drum_layout.addLayout(pads_layout)

        load_btn = QPushButton("Загрузить семпл")
        load_btn.clicked.connect(self._load_sample)
        drum_layout.addWidget(load_btn)

        drum_group.setLayout(drum_layout)
        layout.addWidget(drum_group)

        seq_group = QGroupBox("Секвенсор 16 шагов (6 дорожек)")
        seq_layout = QVBoxLayout()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background-color: transparent; border: none;")

        seq_widget = QWidget()
        grid = QGridLayout(seq_widget)
        grid.setSpacing(2)

        instruments = ["KICK", "SNARE", "HIHAT", "CLAP", "TOM", "CRASH"]
        colors = ["#e74c3c", "#e67e22", "#f1c40f", "#2ecc71", "#9b59b6", "#1abc9c"]

        for row, (instr, color) in enumerate(zip(instruments, colors)):
            label = QLabel(instr)
            label.setStyleSheet(f"color: {color}; font-weight: bold;")
            label.setFixedWidth(50)
            grid.addWidget(label, row, 0)
            row_buttons = []
            for col in range(16):
                btn = QPushButton(str(col + 1))
                btn.setFixedSize(32, 32)
                btn.setCheckable(True)
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: #34495e;
                        color: white;
                        font-size: 9px;
                    }}
                    QPushButton:checked {{
                        background-color: {color};
                    }}
                """)
                btn.clicked.connect(lambda checked, r=row, c=col: self._toggle_step(r, c))
                grid.addWidget(btn, row, col + 1)
                row_buttons.append(btn)
            self.step_buttons.append(row_buttons)

        scroll.setWidget(seq_widget)
        seq_layout.addWidget(scroll)

        start_btn = QPushButton("Запустить секвенсор")
        start_btn.clicked.connect(self._toggle_sequencer)
        seq_layout.addWidget(start_btn)

        seq_group.setLayout(seq_layout)
        layout.addWidget(seq_group)
        layout.addStretch()

        return panel

    def _create_center_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)

        looper_group = QGroupBox("Looper")
        looper_layout = QVBoxLayout()

        self.rec_btn = QPushButton("🔴 Записать")
        self.rec_btn.setStyleSheet("background-color: #e74c3c;")
        self.rec_btn.clicked.connect(self._toggle_recording)
        looper_layout.addWidget(self.rec_btn)

        self.loops_list = QListWidget()
        self.loops_list.itemDoubleClicked.connect(self._toggle_loop)
        looper_layout.addWidget(self.loops_list)

        btn_layout = QHBoxLayout()
        play_btn = QPushButton("▶ Воспроизвести")
        play_btn.clicked.connect(lambda: setattr(self.audio, 'playing', True))
        stop_btn = QPushButton("⏹ Остановить")
        stop_btn.clicked.connect(lambda: setattr(self.audio, 'playing', False))
        clear_btn = QPushButton("🗑 Очистить")
        clear_btn.clicked.connect(self._clear_loops)
        btn_layout.addWidget(play_btn)
        btn_layout.addWidget(stop_btn)
        btn_layout.addWidget(clear_btn)
        looper_layout.addLayout(btn_layout)

        looper_group.setLayout(looper_layout)
        layout.addWidget(looper_group)

        synth_group = QGroupBox("Синтезатор (виртуальная клавиатура)")
        synth_layout = QVBoxLayout()

        info = QLabel("Нажмите на клавиши мышью или используйте клавиатуру:")
        info.setAlignment(Qt.AlignCenter)
        synth_layout.addWidget(info)

        keyboard_layout = QHBoxLayout()
        keyboard_layout.setSpacing(2)
        keyboard_layout.setAlignment(Qt.AlignCenter)

        notes = [
            ("C", "Z", "#e74c3c"), ("D", "X", "#e67e22"), ("E", "C", "#f1c40f"),
            ("F", "V", "#2ecc71"), ("G", "B", "#3498db"), ("A", "N", "#9b59b6"), ("B", "M", "#1abc9c")
        ]

        self.synth_buttons = []
        for note, key, color in notes:
            btn = SynthKey(f"{note} ({key})", color, is_black=False)
            btn.clicked.connect(lambda checked, n=note: self.audio.play_synth_note(n))
            keyboard_layout.addWidget(btn)
            self.synth_buttons.append(btn)

        synth_layout.addLayout(keyboard_layout)

        info2 = QLabel("💡 Подсказка: также можно использовать клавиши Z X C V B N M на клавиатуре")
        info2.setAlignment(Qt.AlignCenter)
        info2.setStyleSheet("font-size: 10px; color: #95a5a6; margin-top: 10px;")
        synth_layout.addWidget(info2)

        synth_group.setLayout(synth_layout)
        layout.addWidget(synth_group)
        layout.addStretch()

        return panel

    def _create_mixer_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)

        mixer_group = QGroupBox("Микшер (6 каналов)")
        mixer_layout = QVBoxLayout()

        self.volume_sliders = []
        channels = ["KICK", "SNARE", "HIHAT", "CLAP", "TOM", "CRASH"]
        colors = ["#e74c3c", "#e67e22", "#f1c40f", "#2ecc71", "#9b59b6", "#1abc9c"]

        for i, (channel, color) in enumerate(zip(channels, colors)):
            track_layout = QHBoxLayout()
            label = QLabel(channel)
            label.setStyleSheet(f"color: {color}; font-weight: bold;")
            label.setFixedWidth(50)
            slider = QSlider(Qt.Horizontal)
            slider.setRange(0, 100)
            slider.setValue(80)
            slider.valueChanged.connect(lambda val, t=i: self.audio.set_track_volume(t, val / 100))
            value_label = QLabel("80%")
            value_label.setFixedWidth(35)
            slider.valueChanged.connect(lambda v, lbl=value_label: lbl.setText(f"{v}%"))
            track_layout.addWidget(label)
            track_layout.addWidget(slider)
            track_layout.addWidget(value_label)
            mixer_layout.addLayout(track_layout)
            self.volume_sliders.append(slider)

        mixer_group.setLayout(mixer_layout)
        layout.addWidget(mixer_group)

        effects_group = QGroupBox("Эффекты")
        effects_layout = QVBoxLayout()

        reverb_layout = QHBoxLayout()
        reverb_layout.addWidget(QLabel("Reverb"))
        reverb_slider = QSlider(Qt.Horizontal)
        reverb_slider.setRange(0, 100)
        reverb_slider.valueChanged.connect(lambda v: self.audio.set_effect('reverb', v / 100))
        reverb_label = QLabel("0%")
        reverb_label.setFixedWidth(35)
        reverb_slider.valueChanged.connect(lambda v, lbl=reverb_label: lbl.setText(f"{v}%"))
        reverb_layout.addWidget(reverb_slider)
        reverb_layout.addWidget(reverb_label)
        effects_layout.addLayout(reverb_layout)

        delay_layout = QHBoxLayout()
        delay_layout.addWidget(QLabel("Delay"))
        delay_slider = QSlider(Qt.Horizontal)
        delay_slider.setRange(0, 100)
        delay_slider.valueChanged.connect(lambda v: self.audio.set_effect('delay', v / 100))
        delay_label = QLabel("0%")
        delay_label.setFixedWidth(35)
        delay_slider.valueChanged.connect(lambda v, lbl=delay_label: lbl.setText(f"{v}%"))
        delay_layout.addWidget(delay_slider)
        delay_layout.addWidget(delay_label)
        effects_layout.addLayout(delay_layout)

        effects_group.setLayout(effects_layout)
        layout.addWidget(effects_group)

        bpm_group = QGroupBox("BPM")
        bpm_layout = QVBoxLayout()

        self.bpm_slider = QSlider(Qt.Horizontal)
        self.bpm_slider.setRange(60, 180)
        self.bpm_slider.setValue(120)
        self.bpm_slider.valueChanged.connect(self._change_bpm)
        bpm_layout.addWidget(self.bpm_slider)

        self.bpm_label = QLabel("120 BPM")
        self.bpm_label.setAlignment(Qt.AlignCenter)
        self.bpm_label.setStyleSheet("font-size: 16px; font-weight: bold;")
        bpm_layout.addWidget(self.bpm_label)

        bpm_group.setLayout(bpm_layout)
        layout.addWidget(bpm_group)
        layout.addStretch()

        return panel

    def _toggle_step(self, row, col):
        self.drum_pattern[row][col] = not self.drum_pattern[row][col]
        btn = self.step_buttons[row][col]
        if self.drum_pattern[row][col]:
            btn.setChecked(True)
        else:
            btn.setChecked(False)

    def _toggle_sequencer(self):
        if self.sequencer_running:
            self.sequencer_running = False
            if self.sequencer_timer:
                self.sequencer_timer.stop()
            self.sender().setText("Запустить секвенсор")
        else:
            self.sequencer_running = True
            self.sequencer_timer = QTimer()
            self.sequencer_timer.timeout.connect(self._sequencer_step)
            step_ms = int(60 / (self.audio.bpm * 4) * 1000)
            self.sequencer_timer.start(step_ms)
            self.sender().setText("Остановить секвенсор")

    def _sequencer_step(self):
        samples = ["kick", "snare", "hihat", "clap", "tom", "crash"]
        for row, sample in enumerate(samples):
            if self.drum_pattern[row][self.current_step]:
                self.audio.play_sample(sample, 0.4)

        for row in range(6):
            for col in range(16):
                btn = self.step_buttons[row][col]
                if col == self.current_step and self.drum_pattern[row][col]:
                    btn.setStyleSheet(f"background-color: #27ae60; color: white;")
                elif self.drum_pattern[row][col]:
                    pass
                else:
                    if col == self.current_step:
                        btn.setStyleSheet(f"background-color: #2c3e50; color: white;")
                    else:
                        btn.setStyleSheet(f"background-color: #34495e; color: white;")

        self.current_step = (self.current_step + 1) % 16

    def _change_bpm(self, value):
        self.audio.set_bpm(value)
        self.bpm_label.setText(f"{value} BPM")
        if self.sequencer_running:
            step_ms = int(60 / (value * 4) * 1000)
            self.sequencer_timer.start(step_ms)

    def _toggle_recording(self):
        if not self.audio.is_recording:
            self.audio.start_recording()
            self.rec_btn.setText("⏹ Остановить запись")
            self.rec_btn.setStyleSheet("background-color: #c0392b;")
        else:
            if self.audio.stop_recording():
                loop_idx = len(self.audio.loops)
                self.loops_list.addItem(f"Луп {loop_idx + 1}")
            self.rec_btn.setText("🔴 Записать")
            self.rec_btn.setStyleSheet("background-color: #e74c3c;")

    def _toggle_loop(self, item):
        idx = self.loops_list.row(item)
        if idx < len(self.audio.loops):
            self.audio.toggle_loop(idx)
            if self.audio.loops[idx]['active']:
                item.setForeground(Qt.green)
            else:
                item.setForeground(Qt.gray)

    def _clear_loops(self):
        self.audio.loops.clear()
        self.loops_list.clear()

    def _load_sample(self):
        filepath, _ = QFileDialog.getOpenFileName(self, "Выбрать WAV", "", "WAV (*.wav)")
        if filepath:
            name = filepath.split("/")[-1].split(".")[0][:8]
            if self.audio.load_sample(name, filepath):
                row = len(self.drum_buttons)
                if row < 12:
                    btn = DrumPad(name[:6], name, "#3498db")
                    btn.clicked.connect(lambda checked, s=name: self.audio.play_sample(s, 0.6))
                    self.drum_buttons.append(btn)
                    self.drum_buttons[0].parent().layout().addWidget(btn)

                    new_row = len(self.step_buttons)
                    if new_row < 12:
                        label = QLabel(name[:4])
                        self.step_buttons[0][0].parent().layout().addWidget(label, new_row, 0)
                        row_buttons = []
                        for col in range(16):
                            btn_seq = QPushButton(str(col + 1))
                            btn_seq.setFixedSize(32, 32)
                            btn_seq.setCheckable(True)
                            btn_seq.setStyleSheet("background-color: #34495e; color: white; font-size: 9px;")
                            btn_seq.clicked.connect(lambda checked, r=new_row, c=col: self._toggle_step(r, c))
                            self.step_buttons[0][0].parent().layout().addWidget(btn_seq, new_row, col + 1)
                            row_buttons.append(btn_seq)
                        self.step_buttons.append(row_buttons)
                        self.drum_pattern.append([False] * 16)
                        self.audio.mixer_tracks.append({'volume': 0.8, 'muted': False})

                        track_layout = QHBoxLayout()
                        label_mix = QLabel(name[:4])
                        slider = QSlider(Qt.Horizontal)
                        slider.setRange(0, 100)
                        slider.setValue(80)
                        slider.valueChanged.connect(
                            lambda val, t=len(self.audio.mixer_tracks) - 1: self.audio.set_track_volume(t, val / 100))
                        value_label = QLabel("80%")
                        value_label.setFixedWidth(35)
                        slider.valueChanged.connect(lambda v, lbl=value_label: lbl.setText(f"{v}%"))
                        track_layout.addWidget(label_mix)
                        track_layout.addWidget(slider)
                        track_layout.addWidget(value_label)
                        self.volume_sliders[0].parent().layout().addLayout(track_layout)
                        self.volume_sliders.append(slider)

                QMessageBox.information(self, "Успех", f"Загружен: {name}")

    def keyPressEvent(self, event):
        key_map = {
            Qt.Key_Z: 'C', Qt.Key_X: 'D', Qt.Key_C: 'E',
            Qt.Key_V: 'F', Qt.Key_B: 'G', Qt.Key_N: 'A', Qt.Key_M: 'B'
        }
        if event.key() in key_map:
            note = key_map[event.key()]
            self.audio.play_synth_note(note)
            for btn in self.synth_buttons:
                if btn.note.startswith(note):
                    btn.setStyleSheet("background-color: #2ecc71; color: white;")
                    QTimer.singleShot(100, lambda b=btn: b.setStyleSheet(b.styleSheet()))

    def closeEvent(self, event):
        self.audio.shutdown()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MusicStationWindow()
    window.show()
    sys.exit(app.exec())
