from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QLabel,
    QHBoxLayout,
    QWidget,
)
from typing import Callable, List, Dict, Optional


class CommandItem:
    def __init__(self, name: str, category: str, hotkey: str, action: Callable[[], None]):
        self.name = name
        self.category = category
        self.hotkey = hotkey
        self.action = action


class CommandPaletteDialog(QDialog):
    """
    Universal Command Palette (`Ctrl + Shift + P` / `Ctrl + K`)
    Keyboard-first command launcher inspired by VS Code, Obsidian, and Cursor.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Command Palette")
        self.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setFixedSize(620, 380)

        self.commands: List[CommandItem] = []
        self.init_ui()
        self.apply_styles()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Header Search Input
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Type a command or search... (e.g. Open PDF, Reading Mode, Export)")
        self.search_input.textChanged.connect(self.filter_commands)
        layout.addWidget(self.search_input)

        # Commands List
        self.cmd_list = QListWidget()
        self.cmd_list.itemActivated.connect(self.execute_selected_command)
        layout.addWidget(self.cmd_list)

        # Footer Hint
        lbl_hint = QLabel("↑↓ Navigate  •  Enter Execute  •  Esc Dismiss")
        lbl_hint.setStyleSheet("color: #A1A1AA; font-size: 11px;")
        layout.addWidget(lbl_hint)

    def apply_styles(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #121215;
                border: 1px solid #27272A;
                border-radius: 10px;
            }
            QLineEdit {
                background-color: #18181B;
                border: 1px solid #3B82F6;
                border-radius: 6px;
                padding: 9px 14px;
                color: #FAFAFA;
                font-size: 13px;
                selection-background-color: #2563EB;
            }
            QListWidget {
                background-color: #121215;
                border: 1px solid #27272A;
                border-radius: 6px;
                padding: 4px;
            }
            QListWidget::item {
                padding: 7px 10px;
                border-radius: 5px;
                color: #FAFAFA;
            }
            QListWidget::item:hover {
                background-color: #18181B;
            }
            QListWidget::item:selected {
                background-color: #2563EB;
                color: #FFFFFF;
            }
        """)

    def register_command(self, name: str, category: str, hotkey: str, action: Callable[[], None]):
        self.commands.append(CommandItem(name, category, hotkey, action))
        self.populate_list(self.commands)

    def populate_list(self, cmd_items: List[CommandItem]):
        self.cmd_list.clear()
        for cmd in cmd_items:
            disp_text = f"> [{cmd.category}] {cmd.name}"
            if cmd.hotkey:
                disp_text += f" ({cmd.hotkey})"
            item = QListWidgetItem(disp_text)
            item.setData(Qt.UserRole, cmd)
            self.cmd_list.addItem(item)

        if self.cmd_list.count() > 0:
            self.cmd_list.setCurrentRow(0)

    def filter_commands(self, text: str):
        query = text.strip().lower()
        if not query:
            self.populate_list(self.commands)
            return

        filtered = [
            c for c in self.commands
            if query in c.name.lower() or query in c.category.lower() or query in c.hotkey.lower()
        ]
        self.populate_list(filtered)

    def execute_selected_command(self):
        current = self.cmd_list.currentItem()
        if current:
            cmd: CommandItem = current.data(Qt.UserRole)
            self.hide()
            if cmd and cmd.action:
                cmd.action()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide()
            event.accept()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.execute_selected_command()
            event.accept()
        elif event.key() == Qt.Key_Down:
            row = min(self.cmd_list.count() - 1, self.cmd_list.currentRow() + 1)
            self.cmd_list.setCurrentRow(row)
            event.accept()
        elif event.key() == Qt.Key_Up:
            row = max(0, self.cmd_list.currentRow() - 1)
            self.cmd_list.setCurrentRow(row)
            event.accept()
        else:
            super().keyPressEvent(event)
