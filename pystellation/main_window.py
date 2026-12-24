from __future__ import annotations

from pathlib import Path
import html
import re

from PySide6.QtCore import QEvent, QSize, Qt, QUrl
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QBrush,
    QColor,
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPalette,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QMenu,
    QPushButton,
    QToolBar,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .analyser import PythonSourceAnalyser
from .model import Node, SourceNetwork
from .network import (
    connection_network,
    file_network,
    flow_network,
    focus_network,
    primary_entry_node,
)
from .node_details import NodeDetailsDialog
from .project_source import PreparedProject, prepare_project
from .project_tree import TreeEntry, build_project_tree
from .scene3d import NetworkScene3D


REPOSITORY_URL = "https://github.com/pythoine/pystellation"
ISSUES_URL = "https://github.com/pythoine/pystellation/issues/new"
_SHORTCUT_TOKEN_RE = re.compile(r"[a-z0-9]+|[^\w\s+]", re.IGNORECASE)
_SHORTCUT_TOKEN_ALIASES = {
    "control": "ctrl",
    "ctrl": "ctrl",
    "ctl": "ctrl",
}


def shortcut_tokens(value):
    """Return comparable shortcut tokens without imposing modifier order."""
    return tuple(
        _SHORTCUT_TOKEN_ALIASES.get(token, token)
        for token in _SHORTCUT_TOKEN_RE.findall(value.casefold())
    )


def shortcut_query_matches(query, shortcut_tokens_value):
    """Match aliases, optional plus signs and reordered shortcut modifiers."""
    query_tokens = shortcut_tokens(query)
    return bool(query_tokens) and all(
        token in shortcut_tokens_value for token in query_tokens
    )


class MainWindow(QMainWindow):
    MODES = ("files", "connections", "focus", "flow")

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("PystellationMainWindow")
        self.setWindowTitle(f"Pystellation {__version__}")
        self.resize(1220, 780)
        self._source: SourceNetwork | None = None
        self._input_path: Path | None = None
        self._prepared: PreparedProject | None = None
        self._mode = "files"
        self._anchor_id: str | None = None
        self._mode_defaults_applied: set[str] = set()
        self._focus_history: list[str] = []
        self._details = NodeDetailsDialog(self)
        self._details_enabled = False
        self._tree_items: dict[str, QTreeWidgetItem] = {}
        self._syncing_tree = False
        self._touch_ui_active = False
        self.shortcuts_dialog = None
        self.about_dialog = None
        self.about_details_label = None
        self.setAcceptDrops(True)
        self._build_ui()
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() == QEvent.TouchBegin:
            self._enable_touch_mode()
        return super().eventFilter(watched, event)

    def _build_ui(self) -> None:
        # The first toolbar remains the only full-width row. Everything below it
        # belongs to the workspace: the Project dock occupies the full remaining
        # height while mode selection, the 3D scene and network controls live only
        # on the network side.
        toolbar = QToolBar("Controls", self)
        toolbar.setObjectName("ControlsToolbar")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setAllowedAreas(Qt.TopToolBarArea)

        top = QWidget()
        top.setObjectName("TopControls")
        top.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(8, 6, 8, 6)
        top_layout.setSpacing(7)

        self.brand_button = QToolButton()
        self.brand_button.setObjectName("BrandButton")
        self.brand_button.setText("Pystellation")
        self.brand_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.brand_button.setPopupMode(QToolButton.InstantPopup)
        self.brand_button.setToolTip("Pystellation help and configuration")
        self.brand_menu = QMenu(self.brand_button)
        self.brand_menu.setObjectName("BrandMenu")
        self.brand_button.setMenu(self.brand_menu)
        self.brand_button.setFixedHeight(32)
        top_layout.addWidget(self.brand_button)
        top_layout.addSpacing(3)

        self.open_button = QPushButton("Open")
        self.open_button.setProperty("role", "primary")
        self.open_menu = QMenu(self.open_button)
        self.open_project_action = self.open_menu.addAction("Open Project Folder…")
        self.open_project_action.triggered.connect(self.open_project)
        self.open_zip_action = self.open_menu.addAction("Open ZIP Archive…")
        self.open_zip_action.triggered.connect(self.open_zip_archive)
        self.open_button.setMenu(self.open_menu)
        self.rescan_button = QPushButton("Rescan")
        self.rescan_button.setEnabled(False)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search files, classes, functions…")
        self.search.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.fit_button = QPushButton("Fit")
        self.reset_button = QPushButton("Reset")

        self._height_locked_controls = (
            self.brand_button,
            self.open_button,
            self.rescan_button,
            self.search,
            self.fit_button,
            self.reset_button,
        )
        for widget in self._height_locked_controls[1:]:
            widget.setFixedHeight(32)
            top_layout.addWidget(widget)
        top_layout.setStretchFactor(self.search, 1)

        toolbar.addWidget(top)
        self.addToolBar(Qt.TopToolBarArea, toolbar)

        central = QWidget()
        central.setObjectName("CentralSurface")
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Row 2: viewing modes. This row is part of the network panel, so the
        # Project dock begins above it and continues alongside it to the bottom.
        mode_host = QWidget()
        mode_host.setObjectName("ModeControls")
        mode_host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        mode_layout = QHBoxLayout(mode_host)
        mode_layout.setContentsMargins(8, 5, 8, 5)
        mode_layout.setSpacing(7)
        self.mode_buttons: dict[str, QToolButton] = {}
        for mode, label in (
            ("files", "Files"),
            ("connections", "Connections"),
            ("focus", "Focus"),
            ("flow", "Flow"),
        ):
            button = QToolButton()
            button.setText(label)
            button.setCheckable(True)
            button.setProperty("role", "mode")
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.setFixedHeight(32)
            button.clicked.connect(lambda checked=False, value=mode: self.set_mode(value))
            self.mode_buttons[mode] = button
            mode_layout.addWidget(button, 1)
        self.mode_buttons["files"].setChecked(True)
        outer.addWidget(mode_host)

        network_host = QWidget()
        network_host.setObjectName("NetworkSurface")
        network_layout = QVBoxLayout(network_host)
        network_layout.setContentsMargins(9, 8, 9, 8)
        network_layout.setSpacing(6)
        self.scene = NetworkScene3D()
        network_layout.addWidget(self.scene, 1)
        outer.addWidget(network_host, 1)

        # Status and interaction information sits immediately below the 3D network.
        footer = QWidget()
        footer.setObjectName("NetworkFooter")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(9, 5, 9, 6)
        footer_layout.setSpacing(4)
        self.inspector = QLabel(
            "Drag to orbit • mouse wheel to zoom • touchpad two-finger scroll to pan • "
            "pinch to zoom • double-click to focus"
        )
        self.inspector.setObjectName("InspectorLabel")
        self.inspector.setWordWrap(True)
        self.inspector.setTextInteractionFlags(Qt.TextSelectableByMouse)
        footer_layout.addWidget(self.inspector)
        self.status = QLabel("Ready")
        self.status.setObjectName("StatusLabel")
        footer_layout.addWidget(self.status)
        outer.addWidget(footer)
        # Far-bottom 3D network-control row. The row is stable between modes; only the
        # controls relevant to the selected mode are enabled.
        network_controls = QWidget()
        network_controls.setObjectName("NetworkControls")
        network_controls.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        filters = QHBoxLayout(network_controls)
        filters.setContentsMargins(8, 5, 8, 5)
        filters.setSpacing(7)
        direction_label = QLabel("Direction")
        direction_label.setProperty("role", "caption")
        filters.addWidget(direction_label)
        self.direction_combo = QComboBox()
        self.direction_combo.addItem("Incoming", "incoming")
        self.direction_combo.addItem("Outgoing", "outgoing")
        self.direction_combo.addItem("Both", "both")
        self.direction_combo.setCurrentIndex(2)
        self.direction_combo.setFixedHeight(32)
        filters.addWidget(self.direction_combo)
        depth_label = QLabel("Depth")
        depth_label.setProperty("role", "caption")
        filters.addWidget(depth_label)
        self.depth_combo = QComboBox()
        self.depth_combo.addItem("1", 1)
        self.depth_combo.addItem("2", 2)
        self.depth_combo.addItem("3", 3)
        self.depth_combo.addItem("All", None)
        self.depth_combo.setFixedHeight(32)
        filters.addWidget(self.depth_combo)
        filters.addSpacing(10)
        show_label = QLabel("Show")
        show_label.setProperty("role", "caption")
        filters.addWidget(show_label)
        self.relationship_checks: dict[str, QCheckBox] = {}
        for kind, label in (
            ("calls", "Calls"),
            ("imports", "Imports"),
            ("contains", "Contains"),
            ("inherits", "Inherits"),
        ):
            check = QCheckBox(label)
            check.setChecked(True)
            check.setMinimumHeight(32)
            check.toggled.connect(self._filter_changed)
            self.relationship_checks[kind] = check
            filters.addWidget(check)
        filters.addStretch(1)
        outer.addWidget(network_controls)

        self.setCentralWidget(central)

        self.project_tree = QTreeWidget()
        self.project_tree.setObjectName("ProjectTree")
        self.project_tree.setHeaderHidden(True)
        self.project_tree.setUniformRowHeights(True)
        self.project_tree.setAlternatingRowColors(True)
        self.project_tree.setIndentation(17)
        self.project_tree.setMinimumWidth(170)
        self.project_dock = QDockWidget("PROJECT", self)
        self.project_dock.setObjectName("ProjectDock")
        self.project_dock.setWidget(self.project_tree)
        self.project_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.project_dock.setFeatures(
            QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable
        )
        self.addDockWidget(Qt.LeftDockWidgetArea, self.project_dock)
        self.resizeDocks([self.project_dock], [235], Qt.Horizontal)

        self._build_brand_menu()

        self.rescan_button.clicked.connect(self.rescan)
        self.fit_button.clicked.connect(self.scene.fit_view)
        self.reset_button.clicked.connect(self._reset_scene)
        self.search.returnPressed.connect(self.search_node)
        self.direction_combo.currentIndexChanged.connect(self._filter_changed)
        self.depth_combo.currentIndexChanged.connect(self._filter_changed)
        self.scene.nodeSelected.connect(self._selected)
        self.scene.nodeLongPressed.connect(self._long_pressed)
        self.scene.flagChanged.connect(self._flag_changed)
        self.scene.nodeFocused.connect(self._focused)
        self.scene.touchModeDetected.connect(self._enable_touch_mode)
        self.scene.focusBackRequested.connect(self._focus_back)
        self.project_tree.itemClicked.connect(self._tree_clicked)
        self.project_dock.visibilityChanged.connect(self._sync_project_action)

        self.open_action = QAction("Open…", self)
        self.open_action.setShortcut(QKeySequence.Open)
        self.open_action.triggered.connect(self.open_button.showMenu)
        self.addAction(self.open_action)

        self.mode_actions: dict[str, QAction] = {}
        for mode, shortcut in (
            ("files", "Ctrl+1"),
            ("connections", "Ctrl+2"),
            ("focus", "Ctrl+3"),
            ("flow", "Ctrl+4"),
        ):
            action = QAction(self.mode_buttons[mode].text(), self)
            action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(lambda checked=False, value=mode: self.set_mode(value))
            self.addAction(action)
            self.mode_actions[mode] = action

        self.flag_action = QAction("Flag / Unflag Selected Bubble", self.scene)
        self.flag_action.setShortcut(QKeySequence("F"))
        self.flag_action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.flag_action.triggered.connect(self._toggle_selected_flag)
        self.scene.addAction(self.flag_action)

        self.back_action = QAction("Back / Reset View", self.scene)
        self.back_action.setShortcut(QKeySequence("Esc"))
        self.back_action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.back_action.triggered.connect(self._shortcut_back)
        self.scene.addAction(self.back_action)

        self._update_filter_controls()

    def _build_brand_menu(self) -> None:
        self.details_action = QAction("Details on selection", self)
        self.details_action.setCheckable(True)
        self.details_action.setChecked(False)
        self.details_action.toggled.connect(self._set_details_enabled)
        self.brand_menu.addAction(self.details_action)
        self.brand_menu.addSeparator()

        self.project_action = QAction("Project sidebar", self)
        self.project_action.setCheckable(True)
        self.project_action.setChecked(True)
        self.project_action.toggled.connect(self.project_dock.setVisible)
        self.brand_menu.addAction(self.project_action)

        side_menu = self.brand_menu.addMenu("Project sidebar side")
        self.project_side_group = QActionGroup(self)
        self.project_side_group.setExclusive(True)
        self.project_left_action = QAction("Left", self)
        self.project_left_action.setCheckable(True)
        self.project_right_action = QAction("Right", self)
        self.project_right_action.setCheckable(True)
        self.project_left_action.setChecked(True)
        self.project_side_group.addAction(self.project_left_action)
        self.project_side_group.addAction(self.project_right_action)
        side_menu.addAction(self.project_left_action)
        side_menu.addAction(self.project_right_action)
        self.project_left_action.triggered.connect(
            lambda: self.addDockWidget(Qt.LeftDockWidgetArea, self.project_dock)
        )
        self.project_right_action.triggered.connect(
            lambda: self.addDockWidget(Qt.RightDockWidgetArea, self.project_dock)
        )
        self.project_dock.dockLocationChanged.connect(self._sync_project_side_actions)

        self.brand_menu.addSeparator()
        self.help_action = QAction("Help", self)
        self.help_action.setShortcut(QKeySequence.HelpContents)
        self.help_action.triggered.connect(self._show_help)
        self.brand_menu.addAction(self.help_action)

        self.shortcuts_action = QAction("Keyboard Shortcuts", self)
        self.shortcuts_action.triggered.connect(self.show_keyboard_shortcuts_dialog)
        self.brand_menu.addAction(self.shortcuts_action)

        self.brand_menu.addSeparator()
        self.repository_action = QAction("GitHub Repository", self)
        self.repository_action.triggered.connect(
            lambda _checked=False: self.open_external_url(REPOSITORY_URL)
        )
        self.brand_menu.addAction(self.repository_action)

        self.issue_action = QAction("Raise an Issue", self)
        self.issue_action.triggered.connect(
            lambda _checked=False: self.open_external_url(ISSUES_URL)
        )
        self.brand_menu.addAction(self.issue_action)

        self.brand_menu.addSeparator()
        self.about_action = QAction("About Pystellation", self)
        self.about_action.triggered.connect(self._show_about)
        self.brand_menu.addAction(self.about_action)

        self.brand_menu.addSeparator()
        self.quit_action = QAction("Quit", self)
        self.quit_action.setShortcut(QKeySequence.Quit)
        self.quit_action.triggered.connect(self.close)
        self.brand_menu.addAction(self.quit_action)

    def _sync_project_action(self, visible: bool) -> None:
        if self.project_action.isChecked() != bool(visible):
            self.project_action.blockSignals(True)
            self.project_action.setChecked(bool(visible))
            self.project_action.blockSignals(False)

    def _sync_project_side_actions(self, area: Qt.DockWidgetArea) -> None:
        left = area == Qt.LeftDockWidgetArea
        self.project_left_action.setChecked(left)
        self.project_right_action.setChecked(not left)


    def _enable_touch_mode(self) -> None:
        if self._touch_ui_active:
            return
        self._touch_ui_active = True

        # Visible controls remain geometry-stable at the 32 px release standard.
        # Touch mode enlarges tree/menu targets only, avoiding toolbar jumps.
        self.project_tree.setIndentation(21)
        self.project_tree.setProperty("touchMode", True)
        self.project_tree.style().unpolish(self.project_tree)
        self.project_tree.style().polish(self.project_tree)
        self.brand_menu.setStyleSheet(
            "QMenu::item { padding: 11px 30px 11px 12px; } "
            "QMenu::separator { margin: 6px 8px; }"
        )
        self.inspector.setText(
            "Touch: drag to rotate • pinch to zoom • two fingers to pan • "
            "double-tap a node to focus"
        )

    def _show_help(self) -> None:
        QMessageBox.information(
            self,
            "Pystellation Help",
            "Explore Python source as a 3D network.\n\n"
            "Mouse: drag empty space to rotate • wheel to zoom • middle/right drag to pan.\n"
            "Touchpad: two-finger scroll to pan • pinch to zoom • click-drag empty space to rotate.\n"
            "Touchscreen: one-finger drag to rotate • pinch to zoom • two-finger drag to pan.\n"
            "Tap selects • double-tap focuses • two-finger double-tap fits the network.\n"
            "Long-press a node to flag or unflag it. Press F for the same action with a mouse/keyboard.\n"
            "Modes: Ctrl+1 Files • Ctrl+2 Connections • Ctrl+3 Focus • Ctrl+4 Flow.\n\n"
            "Files shows import structure; Connections shows source relationships; "
            "Focus isolates a neighbourhood; Flow follows reachable relationships.",
        )

    def open_external_url(self, url: str) -> None:
        """Open a project/help URL with the operating system's default browser."""
        QDesktopServices.openUrl(QUrl(url))

    def _shortcut_catalog(self):
        """Return assigned shortcuts grouped by the live Pystellation action taxonomy."""
        return {
            "Application": [
                (self.open_action.text(), self.open_action),
                (self.quit_action.text(), self.quit_action),
            ],
            "Modes": [
                (self.mode_actions[mode].text(), self.mode_actions[mode])
                for mode in self.MODES
            ],
            "Network": [
                (self.flag_action.text(), self.flag_action),
                (self.back_action.text(), self.back_action),
            ],
            "Help": [
                (self.help_action.text(), self.help_action),
            ],
        }

    def show_keyboard_shortcuts_dialog(self):
        """Show the live shortcut inventory with searchable fuzzy filtering."""
        if self.shortcuts_dialog is not None:
            self.shortcuts_dialog.show()
            self.shortcuts_dialog.raise_()
            self.shortcuts_dialog.activateWindow()
            return

        dialog = QDialog(self)
        dialog.setObjectName("keyboardShortcutsDialog")
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dialog.setWindowTitle("Keyboard Shortcuts — Pystellation")
        dialog.setWindowIcon(self.windowIcon())
        dialog.setModal(False)
        dialog.resize(700, 560)

        outer = QVBoxLayout(dialog)
        filter_row = QHBoxLayout()

        search = QLineEdit(dialog)
        search.setPlaceholderText("Search commands or shortcuts")
        search.setClearButtonEnabled(True)
        search.setAccessibleName("Search keyboard shortcuts")

        catalog = self._shortcut_catalog()
        category = QComboBox(dialog)
        category.setObjectName("keyboardShortcutsMenu")
        category.setAccessibleName("Shortcut menu")
        category.addItems(["All", *catalog.keys()])
        category.setCurrentIndex(0)

        filter_row.addWidget(search, 1)
        filter_row.addWidget(QLabel("Menu:", dialog))
        filter_row.addWidget(category)
        outer.addLayout(filter_row)

        rows = []
        seen = set()
        for menu_name, entries in catalog.items():
            for label, action in entries:
                shortcut = action.shortcut().toString(
                    QKeySequence.SequenceFormat.NativeText
                )
                clean_label = label.replace("&", "").replace("…", "").strip()
                if not shortcut or not clean_label or (clean_label, shortcut) in seen:
                    continue
                seen.add((clean_label, shortcut))
                rows.append(
                    (
                        menu_name,
                        clean_label,
                        shortcut,
                        clean_label.casefold(),
                        shortcut_tokens(shortcut),
                    )
                )
        rows.sort(key=lambda row: row[1].casefold())

        table = QTableWidget(len(rows), 2, dialog)
        dialog.table = table
        table.setAlternatingRowColors(True)
        table.setHorizontalHeaderLabels(["Command", "Shortcut"])
        table.horizontalHeader().setStretchLastSection(True)
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        for row_index, (
            _menu_name,
            label,
            shortcut,
            _label_search,
            _shortcut_tokens_value,
        ) in enumerate(rows):
            table.setItem(row_index, 0, QTableWidgetItem(label))
            table.setItem(row_index, 1, QTableWidgetItem(shortcut))
        table.resizeColumnsToContents()
        outer.addWidget(table, 1)

        no_matches = QLabel("No matching shortcuts.", dialog)
        no_matches.setAlignment(Qt.AlignmentFlag.AlignCenter)
        no_matches.hide()
        outer.addWidget(no_matches)

        def apply_filter():
            query = search.text().strip().casefold()
            selected = category.currentText()
            any_visible = False
            for row_index, (
                menu_name,
                _label,
                _shortcut,
                label_search,
                shortcut_tokens_value,
            ) in enumerate(rows):
                row_visible = (
                    (selected == "All" or selected == menu_name)
                    and (
                        not query
                        or query in label_search
                        or shortcut_query_matches(query, shortcut_tokens_value)
                    )
                )
                table.setRowHidden(row_index, not row_visible)
                any_visible = any_visible or row_visible
            table.setVisible(any_visible)
            no_matches.setVisible(not any_visible)

        search.textChanged.connect(apply_filter)
        category.currentTextChanged.connect(apply_filter)
        apply_filter()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok,
            dialog,
        )
        ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_button is not None:
            ok_button.setText("OK")
        buttons.accepted.connect(dialog.close)
        outer.addWidget(buttons)

        dialog.finished.connect(
            lambda _result: setattr(self, "shortcuts_dialog", None)
        )
        self.shortcuts_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        search.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def apply_about_link_palette(self):
        """Render deterministic About links independent of QSS/visited state."""
        details = self.about_details_label
        if details is None:
            return

        link_hex = "#9cdcfe"
        link_style = f"color:{link_hex};"
        details.setText(
            f'<a style="{link_style}" href="{REPOSITORY_URL}">'
            f"{html.escape(REPOSITORY_URL)}</a><br>"
            "Built with Python and PySide6.<br><br>"
            f'Copyright © 2026 Bruno Machado (<a style="{link_style}" '
            'href="https://github.com/brunonlinespace/">'
            "brunonlinespace</a>)<br>"
            "Licensed under the GNU General Public License v3 or later."
        )

        palette = QPalette(details.palette())
        link_colour = QColor(link_hex)
        palette.setColor(QPalette.ColorRole.Link, link_colour)
        palette.setColor(QPalette.ColorRole.LinkVisited, link_colour)
        details.setPalette(palette)

    def _show_about(self) -> None:
        if self.about_dialog is not None:
            self.about_dialog.show()
            self.about_dialog.raise_()
            self.about_dialog.activateWindow()
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("About — Pystellation")
        dialog.setWindowIcon(self.windowIcon())
        dialog.setModal(False)
        dialog.setMinimumSize(640, 480)
        dialog.resize(640, 480)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(10)

        logo_label = QLabel(dialog)
        logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = self.windowIcon().pixmap(112, 112)
        if not pixmap.isNull():
            logo_label.setPixmap(
                pixmap.scaled(
                    112,
                    112,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            layout.addWidget(logo_label)

        title = QLabel("<h2>Pystellation</h2>", dialog)
        title.setTextFormat(Qt.TextFormat.RichText)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        version = QLabel(f"Version {__version__}", dialog)
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(version)

        tagline = QLabel("<b>Python Source Visualiser</b>", dialog)
        tagline.setTextFormat(Qt.TextFormat.RichText)
        tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(tagline)

        description = QLabel(
            "A read-only 3D source-network visualiser for exploring Python project structure and relationships.",
            dialog,
        )
        description.setWordWrap(True)
        description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(description)

        details = QLabel(dialog)
        details.setTextFormat(Qt.TextFormat.RichText)
        details.setWordWrap(True)
        details.setAlignment(Qt.AlignmentFlag.AlignCenter)
        details.setOpenExternalLinks(True)
        details.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.about_details_label = details
        self.apply_about_link_palette()
        layout.addWidget(details)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok, parent=dialog)
        buttons.accepted.connect(dialog.close)
        layout.addWidget(buttons)

        def clear_about_dialog(_result):
            self.about_dialog = None
            self.about_details_label = None

        dialog.finished.connect(clear_about_dialog)
        self.about_dialog = dialog
        dialog.show()

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        if len(urls) == 1:
            path = Path(urls[0].toLocalFile())
            if path.is_dir() or (path.is_file() and path.suffix.lower() == ".zip"):
                event.acceptProposedAction()
                return
        event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        if len(urls) == 1:
            path = Path(urls[0].toLocalFile())
            if path.is_dir() or (path.is_file() and path.suffix.lower() == ".zip"):
                self.load_project(path)
                event.acceptProposedAction()
                return
        event.ignore()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._prepared is not None:
            self._prepared.cleanup()
            self._prepared = None
        super().closeEvent(event)

    def set_icon(self, path: Path) -> None:
        icon = QIcon(str(path))
        self.setWindowIcon(icon)
        self.brand_button.setIcon(icon)
        self.brand_button.setIconSize(QSize(28, 28))

    def open_project(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Open Python project")
        if selected:
            self.load_project(Path(selected))

    def open_zip_archive(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self, "Open ZIP archive", "", "ZIP archives (*.zip *.ZIP *.Zip *.ZiP *.ZIp *.zIP *.zIp *.ziP)"
        )
        if selected:
            self.load_project(Path(selected))

    def load_project(self, input_path: Path) -> None:
        QApplication.setOverrideCursor(Qt.WaitCursor)
        prepared: PreparedProject | None = None
        try:
            prepared = prepare_project(input_path)
            source = PythonSourceAnalyser().analyse(prepared.root)
            source.project_name = prepared.display_name
        except Exception as exc:
            if prepared is not None:
                prepared.cleanup()
            QMessageBox.critical(self, "Pystellation", f"Could not analyse project:\n{exc}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        previous = self._prepared
        self._prepared = prepared
        self._input_path = input_path.expanduser().resolve()
        if previous is not None:
            previous.cleanup()
        self._source = source
        self.scene.clear_flags()
        self._anchor_id = primary_entry_node(source)
        self._focus_history.clear()
        self._mode_defaults_applied.clear()
        self.rescan_button.setEnabled(True)
        self.setWindowTitle(f"Pystellation {__version__} — {source.project_name}")
        self._populate_project_tree()
        self._apply_mode()
        if source.warnings:
            self.status.setText(
                f"{len(source.nodes)} nodes • {len(source.edges)} connections • {len(source.warnings)} warnings"
            )
        else:
            self.status.setText(f"{len(source.nodes)} nodes • {len(source.edges)} connections")

    def rescan(self) -> None:
        if self._input_path:
            self.load_project(self._input_path)

    def set_mode(self, mode: str) -> None:
        if mode not in self.MODES:
            return
        self._mode = mode
        for name, button in self.mode_buttons.items():
            button.setChecked(name == mode)
        self._focus_history.clear()
        self._apply_mode_defaults(mode)
        self._update_filter_controls()
        self._apply_mode()

    def _apply_mode_defaults(self, mode: str) -> None:
        if mode in self._mode_defaults_applied:
            return
        self._mode_defaults_applied.add(mode)
        if mode == "focus":
            self._set_combo_data(self.direction_combo, "both")
            self._set_combo_data(self.depth_combo, 1)
        elif mode == "flow":
            self._set_combo_data(self.direction_combo, "outgoing")
            self._set_combo_data(self.depth_combo, 3)

    @staticmethod
    def _set_combo_data(combo: QComboBox, value) -> None:
        for index in range(combo.count()):
            if combo.itemData(index) == value:
                combo.setCurrentIndex(index)
                return

    def _filter_changed(self, *args) -> None:
        if self._source:
            self._apply_mode()

    def _relationship_kinds(self) -> set[str]:
        return {kind for kind, check in self.relationship_checks.items() if check.isChecked()}

    def _depth(self) -> int | None:
        return self.depth_combo.currentData()

    def _direction(self) -> str:
        return str(self.direction_combo.currentData())

    def _update_filter_controls(self) -> None:
        traversed = self._mode in {"focus", "flow"}
        self.direction_combo.setEnabled(traversed)
        self.depth_combo.setEnabled(traversed)
        relevant = {
            "files": {"imports"},
            "connections": {"calls", "contains", "inherits"},
            "focus": {"calls", "imports", "contains", "inherits"},
            "flow": {"calls", "imports", "contains", "inherits"},
        }[self._mode]
        for kind, check in self.relationship_checks.items():
            check.setEnabled(kind in relevant)

    def _default_anchor(self) -> str | None:
        if not self._source:
            return None
        if self._anchor_id in self._source.nodes:
            return self._anchor_id
        entry = primary_entry_node(self._source)
        if entry:
            return entry
        files = sorted(
            (nid for nid, node in self._source.nodes.items() if node.kind == "file"),
            key=lambda nid: (self._source.nodes[nid].path.lower(), nid),
        )
        return files[0] if files else next(iter(self._source.nodes), None)

    def _apply_mode(self) -> None:
        if not self._source:
            return
        kinds = self._relationship_kinds()
        anchor = self._default_anchor()
        if self._mode == "files":
            network = file_network(self._source, kinds)
            label = "File Network"
        elif self._mode == "connections":
            network = connection_network(self._source, kinds)
            label = "Source Connections"
        elif self._mode == "focus":
            if not anchor:
                return
            network = focus_network(
                self._source,
                anchor,
                direction=self._direction(),
                depth=self._depth(),
                relationship_kinds=kinds,
            )
            label = f"Focus · {self._source.nodes[anchor].label}"
        else:
            if not anchor:
                return
            network = flow_network(
                self._source,
                anchor,
                direction=self._direction(),
                depth=self._depth(),
                relationship_kinds=kinds,
            )
            label = f"Flow · {self._source.nodes[anchor].label}"
        self.scene.set_network(network)
        if anchor and anchor in network.nodes and self._mode in {"focus", "flow"}:
            self.scene.select_node(anchor)
            self._sync_tree_selection(anchor)
        self.inspector.setText(f"{label} • {len(network.nodes)} nodes • {len(network.edges)} connections")

    def _populate_project_tree(self) -> None:
        self.project_tree.clear()
        self._tree_items.clear()
        if not self._source:
            return
        project_item = QTreeWidgetItem([self._source.project_name])
        root_font = project_item.font(0)
        root_font.setBold(True)
        project_item.setFont(0, root_font)
        self.project_tree.addTopLevelItem(project_item)
        for entry in build_project_tree(self._source):
            project_item.addChild(self._tree_item(entry))
        project_item.setExpanded(True)

    def _tree_item(self, entry: TreeEntry) -> QTreeWidgetItem:
        label = f"{entry.label}  [ENTRY]" if entry.entry else entry.label
        item = QTreeWidgetItem([label])
        item.setData(0, Qt.UserRole, entry.node_id)
        if entry.entry:
            font = item.font(0)
            font.setBold(True)
            item.setFont(0, font)
            item.setForeground(0, QBrush(self.palette().highlight().color()))
        for child in entry.children:
            item.addChild(self._tree_item(child))
        self._tree_items[entry.node_id] = item
        return item

    def _tree_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        if self._syncing_tree or not self._source:
            return
        node_id = item.data(0, Qt.UserRole)
        if not node_id or node_id not in self._source.nodes:
            return
        node = self._source.nodes[node_id]
        self._anchor_id = node_id
        if self._mode in {"focus", "flow"}:
            self._apply_mode()
            self._maybe_show_details(node)
            return
        if node_id not in self.scene.network.nodes and node.kind in {"class", "function", "method"}:
            self.set_mode("connections")
        elif node_id not in self.scene.network.nodes and node.kind == "file" and self._mode == "connections":
            # Files exist in Connections because containment begins at the file.
            self._apply_mode()
        if node_id not in self.scene.network.nodes:
            return
        self.scene.select_node(node_id)
        self.scene.focus_node(node_id)

    def _sync_tree_selection(self, node_id: str) -> None:
        item = self._tree_items.get(node_id)
        if item is None:
            return
        self._syncing_tree = True
        try:
            self.project_tree.setCurrentItem(item)
            parent = item.parent()
            while parent is not None:
                parent.setExpanded(True)
                parent = parent.parent()
            self.project_tree.scrollToItem(item)
        finally:
            self._syncing_tree = False

    def search_node(self) -> None:
        if not self._source:
            return
        query = self.search.text().strip().lower()
        if not query:
            return
        exact: list[str] = []
        partial: list[str] = []
        for nid, node in self._source.nodes.items():
            hay = " ".join((node.label, node.qualname, node.path)).lower()
            if query == node.label.lower() or query == node.qualname.lower():
                exact.append(nid)
            elif query in hay:
                partial.append(nid)
        candidates = exact or partial
        if not candidates:
            self.status.setText(f"No node matching ‘{self.search.text().strip()}’")
            return
        nid = sorted(candidates, key=lambda item: (self._source.nodes[item].label.lower(), item))[0]
        self._anchor_id = nid
        node = self._source.nodes[nid]
        if self._mode in {"focus", "flow"}:
            self._apply_mode()
            self._maybe_show_details(node)
            return
        if nid not in self.scene.network.nodes and node.kind in {"class", "function", "method"}:
            self.set_mode("connections")
        elif nid not in self.scene.network.nodes and node.kind in {"file", "external"}:
            self.set_mode("files")
        if nid in self.scene.network.nodes:
            self.scene.select_node(nid)
            self.scene.focus_node(nid)

    def _selected(self, node_id: str) -> None:
        node = self.scene.network.nodes.get(node_id)
        if not node:
            return
        self._sync_tree_selection(node_id)
        self.inspector.setText(self._node_summary(node))
        self._maybe_show_details(node)


    def _long_pressed(self, node_id: str) -> None:
        node = self.scene.network.nodes.get(node_id)
        if node is None:
            return
        self.scene.toggle_flag(node_id)
        self._sync_tree_selection(node_id)
        self.inspector.setText(self._node_summary(node))

    def _flag_changed(self, node_id: str, flagged: bool) -> None:
        network = self._source or self.scene.network
        node = network.nodes.get(node_id)
        if node is None:
            return
        self.inspector.setText(self._node_summary(node))
        self.status.setText(("Flagged " if flagged else "Unflagged ") + node.label)

    def _toggle_selected_flag(self) -> None:
        if self.scene.selected_id:
            self.scene.toggle_flag(self.scene.selected_id)

    def _shortcut_back(self) -> None:
        if self.scene.focus_id:
            self._focus_back()
        else:
            self.scene.reset_view()

    def _set_details_enabled(self, enabled: bool) -> None:
        self._details_enabled = bool(enabled)
        if not self._details_enabled:
            self._details.hide()
            return
        node_id = self.scene.selected_id
        if not node_id:
            return
        network = self._source or self.scene.network
        node = network.nodes.get(node_id)
        if node is not None:
            self._details.show_node(node, network)

    def _maybe_show_details(self, node: Node) -> None:
        if self._details_enabled:
            self._details.show_node(node, self._source or self.scene.network)

    def _focused(self, node_id: str) -> None:
        if self._mode in {"focus", "flow"} and self._source and node_id in self._source.nodes:
            self._anchor_id = node_id
            self._apply_mode()
            self._selected(node_id)
            return
        if not self._focus_history or self._focus_history[-1] != node_id:
            self._focus_history.append(node_id)
        self._selected(node_id)

    def _focus_back(self) -> None:
        if self._mode in {"focus", "flow"}:
            self._anchor_id = primary_entry_node(self._source) if self._source else None
            self._apply_mode()
            return
        if self._focus_history:
            self._focus_history.pop()
        if self._focus_history:
            nid = self._focus_history[-1]
            self.scene.focus_node(nid)
            self._selected(nid)
        else:
            self.scene.clear_focus()
            self.inspector.setText("Focus cleared • drag to rotate • wheel to zoom • double-click a node to focus")

    def _reset_scene(self) -> None:
        self._focus_history.clear()
        if self._mode in {"focus", "flow"}:
            self._anchor_id = primary_entry_node(self._source) if self._source else None
            self._apply_mode()
        self.scene.reset_view()
        self.inspector.setText("View reset • drag to rotate • wheel to zoom • double-click a node to focus")

    def _node_summary(self, node: Node) -> str:
        parts = [node.label, node.kind]
        if node.path:
            location = node.path + (f":{node.line}" if node.line else "")
            parts.append(location)
        degree = self.scene.network.degree(node.id)
        parts.append(f"{degree} connections")
        if node.meta().get("entry_primary") == "yes":
            parts.append("likely entry")
        if self.scene.is_flagged(node.id):
            parts.append("flagged")
        if node.external:
            parts.append("external")
        if node.unresolved:
            parts.append("unresolved")
        return " • ".join(parts)
