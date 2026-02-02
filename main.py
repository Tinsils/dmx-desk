import sys
import math
import threading
from PySide6.QtWidgets import *
from PySide6.QtGui import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtGui import QPainter, QColor, QPen
from engine import LightingEngine
from fixtures import Fixture
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtCore import QUrl

engine = LightingEngine()
fixtures = []
clipboard_fixtures = []
copied_fixtures = []

# ===== CLASS DEFINITIONS FIRST =====
class FixtureList(QListWidget):
    def keyPressEvent(self, event):
        global copied_fixtures

        if event.key() == Qt.Key_Delete:
            delete_selected_fixtures()
            return

        if event.matches(QKeySequence.Copy):
            copied_fixtures.clear()
            for item in self.selectedItems():
                copied_fixtures.append(fixtures[self.row(item)])
            return

        if event.matches(QKeySequence.Paste):
            for f in copied_fixtures:
                new = Fixture(f.name + " Copy", f.address, list(f.channels))
                new.x = f.x + 30
                new.y = f.y + 30
                new.angle = f.angle
                fixtures.append(new)
                self.addItem(f"{new.name} @ {new.address} ({len(new.channels)}ch)")

            refresh_dimmer_labels()
            preview.update()
            return

        super().keyPressEvent(event)

def delete_selected_fixtures():
    selected = fix_list.selectedIndexes()
    if not selected:
        return

    error_sound.play()

    reply = QMessageBox.question(
        window,
        "Delete Fixtures",
        f"Delete {len(selected)} selected fixture(s)?",
        QMessageBox.Yes | QMessageBox.No
    )

    if reply != QMessageBox.Yes:
        return

    for idx in sorted(selected, key=lambda x: x.row(), reverse=True):
        fixtures.pop(idx.row())
        fix_list.takeItem(idx.row())

    refresh_dimmer_labels()
    preview.update()

def fixture_menu(pos):
    item = fix_list.itemAt(pos)
    if not item:
        return

    if not item.isSelected():
        fix_list.clearSelection()
        item.setSelected(True)

    menu = QMenu(window)
    rename = menu.addAction("Rename")
    duplicate = menu.addAction("Duplicate")
    delete = menu.addAction("Delete")
    props = menu.addAction("Properties")

    action = menu.exec(fix_list.mapToGlobal(pos))
    if not action:
        return

    if action == delete:
        delete_selected_fixtures()
        return

    rows = [fix_list.row(i) for i in fix_list.selectedItems()]
    if len(rows) != 1:
        QMessageBox.information(window, "Multiple selected",
            "This action only works on one fixture.")
        return

    index = rows[0]
    f = fixtures[index]
    item = fix_list.item(index)

    if action == rename:
        new, ok = QInputDialog.getText(window, "Rename Fixture", "New name:", text=f.name)
        if ok and new:
            f.name = new
            item.setText(f"{f.name} @ {f.address} ({len(f.channels)}ch)")
            refresh_dimmer_labels()
            preview.update()

    elif action == duplicate:
        new = Fixture(f.name + " Copy", f.address, list(f.channels))
        new.x = f.x + 40
        new.y = f.y + 40
        new.angle = f.angle
        fixtures.append(new)
        fix_list.addItem(f"{new.name} @ {new.address} ({len(new.channels)}ch)")
        refresh_dimmer_labels()
        preview.update()

    elif action == props:
        dlg = FixturePropertiesDialog(f)
        if dlg.exec() == QDialog.Accepted:
            dlg.apply()
            item.setText(f"{f.name} @ {f.address} ({len(f.channels)}ch)")
            refresh_dimmer_labels()
            preview.update()
            
CHANNEL_TYPES = ["Dimmer", "Red", "Green", "Blue", "Strobe", "Pan", "Tilt", "Custom"]

class FixturePropertiesDialog(QDialog):
    def __init__(self, fixture):
        super().__init__()
        self.setWindowTitle("Fixture Properties")
        self.fixture = fixture

        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.name_in = QLineEdit(fixture.name)
        self.addr_in = QSpinBox()
        self.addr_in.setRange(1, 512)
        self.addr_in.setValue(fixture.address)

        self.ch_count = QSpinBox()
        self.ch_count.setRange(1, 32)
        self.ch_count.setValue(len(fixture.channels))

        form.addRow("Name", self.name_in)
        form.addRow("Start Channel", self.addr_in)
        form.addRow("Channel Count", self.ch_count)
        layout.addLayout(form)

        self.channel_box = QVBoxLayout()
        layout.addLayout(self.channel_box)

        self.build_channels()

        self.ch_count.valueChanged.connect(self.build_channels)

        btns = QHBoxLayout()
        save = QPushButton("Save")
        cancel = QPushButton("Cancel")
        btns.addWidget(save)
        btns.addWidget(cancel)
        layout.addLayout(btns)

        save.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)

    def build_channels(self):
        while self.channel_box.count():
            item = self.channel_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                while item.layout().count():
                    sub = item.layout().takeAt(0)
                    if sub.widget():
                        sub.widget().deleteLater()

        for i in range(self.ch_count.value()):
            row = QHBoxLayout()
            row.addWidget(QLabel(f"Channel {i+1}"))
            combo = QComboBox()
            combo.addItems(CHANNEL_TYPES)

            if i < len(self.fixture.channels):
                combo.setCurrentText(self.fixture.channels[i])

            row.addWidget(combo)
            self.channel_box.addLayout(row)

    def apply(self):
        self.fixture.name = self.name_in.text()
        self.fixture.address = self.addr_in.value()
        self.fixture.channels = []

        for i in range(self.channel_box.count()):
            row = self.channel_box.itemAt(i).layout()
            combo = row.itemAt(1).widget()
            self.fixture.channels.append(combo.currentText())

ROLE_ICONS = {
    "Dimmer": ("☀", "white"),
    "Red": ("●", "red"),
    "Green": ("●", "lime"),
    "Blue": ("●", "blue"),
    "Strobe": ("⚡", "yellow"),
    "Pan": ("↔", "cyan"),
    "Tilt": ("↕", "magenta"),
    "Custom": ("❓", "grey"),
}

HEADER_STYLE = """
QLabel {
    border-bottom: 2px solid #555;
    padding-bottom: 2px;
    font-weight: bold;
}
"""

# ================= PREVIEW =================

class PreviewWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.dragging = None
        self.drag_offset = QPoint()
        self.selected = None

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#111"))

        for f in fixtures:
            r = g = b = d = 0
            pan = None
            tilt = None

            for i, role in enumerate(f.channels):
                ch = f.address - 1 + i
                if 0 <= ch < 512:
                    val = engine.live[ch]
                    if role == "Red": r = val
                    if role == "Green": g = val
                    if role == "Blue": b = val
                    if role == "Dimmer": d = val
                    if role == "Pan": pan = val
                    if role == "Tilt": tilt = val

            # Use pan/tilt if present
            if pan is not None:
                f.angle = (pan / 255) * 360
            elif tilt is not None:
                f.angle = (tilt / 255) * 180


            master = engine.master
            if d == 0 or master == 0:
                r = g = b = 0
            else:
                scale = (d / 255) * master
                r = int(r * scale)
                g = int(g * scale)
                b = int(b * scale)

            if getattr(engine, "blackout", False):
                r = g = b = 0

            p.setBrush(QColor(r, g, b))

            if f == self.selected:
                p.setPen(QPen(QColor("#4FC3F7"), 2))
            else:
                p.setPen(Qt.NoPen)

            p.drawEllipse(f.x, f.y, 30, 30)
            p.setPen(QColor("white"))
            p.drawText(f.x - 10, f.y - 5, f.name)

            # 🔺 BIG visible beam arrow
            angle = math.radians(getattr(f, "angle", 0))
            cx = f.x + 15
            cy = f.y + 15

            p.setBrush(QColor("#00e5ff"))
            p.setPen(Qt.NoPen)

            p1 = QPoint(int(cx + 25 * math.cos(angle)), int(cy + 25 * math.sin(angle)))
            p2 = QPoint(int(cx + 10 * math.cos(angle + 2.7)), int(cy + 10 * math.sin(angle + 2.7)))
            p3 = QPoint(int(cx + 10 * math.cos(angle - 2.7)), int(cy + 10 * math.sin(angle - 2.7)))

            p.drawPolygon(p1, p2, p3)

            if getattr(engine, "blackout", False):
                r = g = b = 0

    def fixture_at(self, pos):
        for f in fixtures:
            if abs(pos.x() - f.x) < 30 and abs(pos.y() - f.y) < 30:
                return f
        return None

    def mousePressEvent(self, e):
        f = self.fixture_at(e.pos())
        if e.button() == Qt.LeftButton and f:
            self.dragging = f
            self.selected = f
            self.drag_offset = QPoint(e.x() - f.x, e.y() - f.y)
            self.update()
        else:
            self.selected = None
            self.update()

    def mouseMoveEvent(self, e):
        if self.dragging:
            self.dragging.x = max(0, min(self.width()-30, e.x()-self.drag_offset.x()))
            self.dragging.y = max(0, min(self.height()-30, e.y()-self.drag_offset.y()))
            self.update()

    def mouseReleaseEvent(self, e):
        self.dragging = None

    def contextMenuEvent(self, event):
        f = self.fixture_at(event.pos())
        if not f:
            return

        # If DMX pan/tilt exists, don't allow manual rotation
        if "Pan" in f.channels or "Tilt" in f.channels:
            return

        menu = QMenu(self)
        left = menu.addAction("Rotate Left")
        right = menu.addAction("Rotate Right")

        action = menu.exec(self.mapToGlobal(event.pos()))

        if action == left:
            f.angle = (f.angle - 15) % 360
        elif action == right:
            f.angle = (f.angle + 15) % 360

        self.update()


# ================= APP =================

app = QApplication(sys.argv)
window = QWidget()
window.setWindowTitle("My Lighting Desk")
window.showMaximized()
error_sound = QSoundEffect()
error_sound.setSource(QUrl.fromLocalFile("C:/Windows/Media/Windows Error.wav"))
error_sound.setVolume(0.9)

main_layout = QVBoxLayout(window)
tabs = QTabWidget()
main_layout.addWidget(tabs)

# ================= FIXTURES TAB =================

fix_tab = QWidget()
fix_layout = QVBoxLayout(fix_tab)

form = QFormLayout()
name_in = QLineEdit()
addr_in = QSpinBox(); addr_in.setRange(1, 512)
ch_in = QSpinBox(); ch_in.setRange(1, 32)

form.addRow("Fixture Name", name_in)
form.addRow("Start Channel", addr_in)
form.addRow("Number of Channels", ch_in)
fix_layout.addLayout(form)

channel_type_box = QVBoxLayout()
fix_layout.addLayout(channel_type_box)

def build_channel_selectors():
    while channel_type_box.count():
        item = channel_type_box.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            while item.layout().count():
                sub = item.layout().takeAt(0)
                if sub.widget():
                    sub.widget().deleteLater()

    for i in range(ch_in.value()):
        row = QHBoxLayout()
        row.addWidget(QLabel(f"Channel {i+1}"))
        combo = QComboBox()
        combo.addItems(CHANNEL_TYPES)
        row.addWidget(combo)
        channel_type_box.addLayout(row)

ch_in.valueChanged.connect(build_channel_selectors)
build_channel_selectors()

fix_list = FixtureList()
fix_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
fix_layout.addWidget(fix_list)
fix_list.setContextMenuPolicy(Qt.CustomContextMenu)
fix_list.customContextMenuRequested.connect(fixture_menu)

def refresh_dimmer_labels():
    for fix_lbl, role_lbl in channel_labels:
        fix_lbl.setText("")
        role_lbl.setText("")
        role_lbl.setStyleSheet("color:white;")

    for f in fixtures:
        for i, role in enumerate(f.channels):
            ch = f.address - 1 + i
            if 0 <= ch < 512:
                icon, color = ROLE_ICONS.get(role, ("?", "white"))
                fix_lbl, role_lbl = channel_labels[ch]
                fix_lbl.setText(f.name)
                role_lbl.setText(icon)
                role_lbl.setStyleSheet(f"color:{color}; font-size:18px;")

def add_fixture():
    name = name_in.text().strip()
    if not name:
        return

    addr = addr_in.value()
    chans = []

    for i in range(channel_type_box.count()):
        row = channel_type_box.itemAt(i).layout()
        combo = row.itemAt(1).widget()
        chans.append(combo.currentText())

    f = Fixture(name, addr, chans)
    f.x = 40 + len(fixtures) * 40
    f.y = 60
    f.angle = 0

    fixtures.append(f)
    fix_list.addItem(f"{name} @ {addr} ({len(chans)}ch)")
    refresh_dimmer_labels()
    preview.update()

    name_in.clear()
    addr_in.setValue(1)
    ch_in.setValue(1)
    build_channel_selectors()

fix_layout.addWidget(QPushButton("Add Fixture", clicked=add_fixture))
tabs.addTab(fix_tab, "Fixtures")

# ================= SHOW TAB =================

show_tab = QWidget()
show_layout = QGridLayout(show_tab)

# --- MASTER / BLACKOUT BAR ---
top_bar = QHBoxLayout()

master_slider = QSlider(Qt.Horizontal)
master_slider.setRange(0, 255)
master_slider.setValue(255)
top_bar.addWidget(QLabel("Master"))
top_bar.addWidget(master_slider)

blackout_btn = QPushButton("BLACKOUT")
blackout_btn.setCheckable(True)
blackout_btn.setStyleSheet("background:#400;color:white;font-weight:bold;")

top_bar.addWidget(blackout_btn)

show_layout.addLayout(top_bar, 0, 0)

preview = PreviewWidget()
preview.setMinimumHeight(260)
show_layout.addWidget(preview, 2, 0)

def set_master(v):
    engine.master = v / 255.0

master_slider.valueChanged.connect(set_master)

def toggle_blackout():
    engine.blackout = blackout_btn.isChecked()

blackout_btn.clicked.connect(toggle_blackout)

scroll = QScrollArea()
scroll.setWidgetResizable(True)
channel_widget = QWidget()
channel_layout = QHBoxLayout(channel_widget)

channel_labels = []
sliders = []

for ch in range(512):
    col = QVBoxLayout()
    fix_lbl = QLabel(""); fix_lbl.setAlignment(Qt.AlignCenter); fix_lbl.setStyleSheet(HEADER_STYLE)
    num_lbl = QLabel(str(ch+1)); num_lbl.setAlignment(Qt.AlignCenter)
    role_lbl = QLabel(""); role_lbl.setAlignment(Qt.AlignCenter)
    value_lbl = QLabel("0"); value_lbl.setAlignment(Qt.AlignCenter)

    slider = QSlider(Qt.Vertical)
    slider.setRange(0, 255)

    def move(val, c=ch, v=value_lbl):
        engine.live[c] = val
        v.setText(str(val))

    slider.valueChanged.connect(move)

    col.addWidget(fix_lbl)
    col.addWidget(num_lbl)
    col.addWidget(role_lbl)
    col.addWidget(slider)
    col.addWidget(value_lbl)

    channel_labels.append((fix_lbl, role_lbl))
    sliders.append(slider)
    channel_layout.addLayout(col)

scroll.setWidget(channel_widget)
show_layout.addWidget(scroll, 1, 0)

tabs.addTab(show_tab, "Show")

# ================= OUTPUT =================

out_tab = QWidget()
out_layout = QVBoxLayout(out_tab)

output_select = QComboBox()
output_select.addItems(["Simulator", "ENTTEC USB DMX", "Art-Net"])
out_layout.addWidget(output_select)

def change_output(text):
    engine.set_output(text)

output_select.currentTextChanged.connect(change_output)
tabs.addTab(out_tab, "Output")

# ================= TIMERS =================

blackout_flash = False

def flash_blackout():
    global blackout_flash
    if blackout_btn.isChecked():
        blackout_flash = not blackout_flash
        engine.blackout = blackout_flash
    else:
        engine.blackout = False

timer = QTimer()
timer.timeout.connect(preview.update)
timer.start(33)

threading.Thread(target=engine.render, daemon=True).start()
window.show()
sys.exit(app.exec())

flash_timer = QTimer()
flash_timer.timeout.connect(flash_blackout)
flash_timer.start(400)
