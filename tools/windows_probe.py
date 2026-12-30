import os, sys, tempfile, time
from pathlib import Path
os.environ["PYTUTOR_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication
app = QApplication([])
from app.main_window import MainWindow

def spin(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents(); time.sleep(0.02)

w = MainWindow(); w.resize(1100, 800); w.show(); w.show_playground()
w.show_terminal(); w.maximize_terminal(True); spin(3)
view = w.terminal.view
def key(k, text="", mods=Qt.NoModifier):
    view.keyPressEvent(QKeyEvent(QEvent.KeyPress, k, mods, text)); spin(0.05)
def line(s):
    for c in s: key(0, c)
    key(Qt.Key_Return, "\r"); spin(2.5)
def show(title):
    print(f"===== {title}\n{view.text()}")

line("ver"); line("cd \\"); line("mkdir probe_dir"); line("cd probe_d"[:-0 or None]); show("basics")
line("cls"); show("after cls")
line("cd \\"); 
for c in "cd probe_": key(0, c)
key(Qt.Key_Tab, "\t"); spin(1); key(Qt.Key_Return, "\r"); spin(2); show("tab completion")
line("cls"); line("echo one"); key(Qt.Key_Up); spin(1); key(Qt.Key_Return, "\r"); spin(2); show("history")
line("cls")
for c in "echo wrong": key(0, c)
key(Qt.Key_Escape, "\x1b"); line("echo right"); show("escape clears line")
line("cls"); line("python"); line("print(6*7)"); line("exit()"); show("python REPL")
line("cls"); line("where python"); line("pip --version"); spin(4); show("python and pip")
line("cls"); line("ping -t 127.0.0.1"); key(Qt.Key_C, "\x03", Qt.ControlModifier); spin(2); line("echo stopped-ok"); show("ctrl+c")
line("cls"); line("dir /w C:\\"); line("color"); show("dir")
w.resize(700, 500); spin(2); line("echo resized"); show("resized")
w.terminal.shutdown()
