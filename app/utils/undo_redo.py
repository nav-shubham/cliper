from typing import Any, List, Optional
from app.utils.logger import logger


class SelectionCommand:
    """Represents a discrete action on page selections for undo/redo."""

    ADD = "ADD"
    REMOVE = "REMOVE"
    CLEAR = "CLEAR"

    def __init__(self, action_type: str, item: Any, index: Optional[int] = None):
        self.action_type = action_type
        self.item = item
        self.index = index


class UndoRedoManager:
    """Manages undo and redo stacks for user interaction history."""

    def __init__(self):
        self._undo_stack: List[SelectionCommand] = []
        self._redo_stack: List[SelectionCommand] = []

    def push_command(self, command: SelectionCommand):
        self._undo_stack.append(command)
        self._redo_stack.clear()

    def can_undo(self) -> bool:
        return len(self._undo_stack) > 0

    def can_redo(self) -> bool:
        return len(self._redo_stack) > 0

    def pop_undo(self) -> Optional[SelectionCommand]:
        if self.can_undo():
            cmd = self._undo_stack.pop()
            self._redo_stack.append(cmd)
            return cmd
        return None

    def pop_redo(self) -> Optional[SelectionCommand]:
        if self.can_redo():
            cmd = self._redo_stack.pop()
            self._undo_stack.append(cmd)
            return cmd
        return None

    def clear(self):
        self._undo_stack.clear()
        self._redo_stack.clear()
