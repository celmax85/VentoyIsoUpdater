"""Small generic QAbstractListModel over a list of dicts."""

from PySide6.QtCore import Property, QAbstractListModel, QByteArray, QModelIndex, Qt, Signal, Slot


class DictListModel(QAbstractListModel):
    """Rows are dicts sharing the keys of `ROLES`; each key is a QML role."""

    ROLES: tuple = ()
    countChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list[dict] = []
        self._role_ids = {Qt.ItemDataRole.UserRole + 1 + i: name for i, name in enumerate(self.ROLES)}
        self._ids_by_name = {name: rid for rid, name in self._role_ids.items()}

    # -- Qt API -------------------------------------------------------------------
    def roleNames(self):  # noqa: N802
        return {rid: QByteArray(name.encode()) for rid, name in self._role_ids.items()}

    def rowCount(self, parent=QModelIndex()):  # noqa: N802
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        name = self._role_ids.get(role)
        if name is None:
            return None
        return self._rows[index.row()].get(name)

    # -- Python API -----------------------------------------------------------------
    def rows(self) -> list[dict]:
        return self._rows

    def row(self, i: int) -> dict:
        return self._rows[i] if 0 <= i < len(self._rows) else {}

    def reset(self, rows: list[dict]) -> None:
        self.beginResetModel()
        self._rows = [dict(r) for r in rows]
        self.endResetModel()
        self.countChanged.emit()

    def update_row(self, i: int, **values) -> None:
        if not 0 <= i < len(self._rows):
            return
        changed = [k for k, v in values.items() if self._rows[i].get(k) != v]
        if not changed:
            return
        self._rows[i].update(values)
        idx = self.index(i, 0)
        self.dataChanged.emit(idx, idx, [self._ids_by_name[k] for k in changed if k in self._ids_by_name])

    def _get_count(self):
        return len(self._rows)

    count = Property(int, _get_count, notify=countChanged)

    @Slot(int, result="QVariantMap")
    def get(self, i):
        return dict(self.row(i))
