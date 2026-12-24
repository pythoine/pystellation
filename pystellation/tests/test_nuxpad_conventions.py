from __future__ import annotations

import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MAIN_WINDOW = (ROOT / "pystellation" / "main_window.py").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


def test_previous_readme_is_preserved_byte_for_byte_inside_package():
    archived = ROOT / "pystellation" / "README-0.2.8.md"
    assert archived.is_file()
    assert hashlib.sha256(archived.read_bytes()).hexdigest() == (
        "73ccdde35250251401cd9285841979177f58a150220fc847057454433b69e1af"
    )


def test_about_dialog_follows_nuxpad_dialog_convention():
    assert 'dialog.setWindowTitle("About — Pystellation")' in MAIN_WINDOW
    assert 'dialog.setModal(False)' in MAIN_WINDOW
    assert 'dialog.setMinimumSize(640, 480)' in MAIN_WINDOW
    assert 'dialog.resize(640, 480)' in MAIN_WINDOW
    assert 'layout.setContentsMargins(24, 22, 24, 18)' in MAIN_WINDOW
    assert 'layout.setSpacing(10)' in MAIN_WINDOW
    assert 'pixmap = self.windowIcon().pixmap(112, 112)' in MAIN_WINDOW
    assert 'QLabel("<h2>Pystellation</h2>", dialog)' in MAIN_WINDOW
    assert 'QLabel(f"Version {__version__}", dialog)' in MAIN_WINDOW
    assert 'QLabel("<b>Python Source Visualiser</b>", dialog)' in MAIN_WINDOW
    assert 'details.setOpenExternalLinks(True)' in MAIN_WINDOW
    assert 'details.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)' in MAIN_WINDOW
    assert 'QDialogButtonBox(QDialogButtonBox.StandardButton.Ok' in MAIN_WINDOW
    assert 'self.about_dialog' in MAIN_WINDOW
    assert 'self.about_details_label' in MAIN_WINDOW


def test_shortcut_dialog_ports_nuxpad_live_searchable_inventory():
    assert 'def shortcut_tokens(value):' in MAIN_WINDOW
    assert 'def shortcut_query_matches(query, shortcut_tokens_value):' in MAIN_WINDOW
    assert 'def _shortcut_catalog(self):' in MAIN_WINDOW
    assert 'def show_keyboard_shortcuts_dialog(self):' in MAIN_WINDOW
    assert 'dialog.setWindowTitle("Keyboard Shortcuts — Pystellation")' in MAIN_WINDOW
    assert 'dialog.setModal(False)' in MAIN_WINDOW
    assert 'dialog.resize(700, 560)' in MAIN_WINDOW
    assert 'search.setPlaceholderText("Search commands or shortcuts")' in MAIN_WINDOW
    assert 'category.addItems(["All", *catalog.keys()])' in MAIN_WINDOW
    assert 'table.setAlternatingRowColors(True)' in MAIN_WINDOW
    assert 'table.setHorizontalHeaderLabels(["Command", "Shortcut"])' in MAIN_WINDOW
    assert 'QAbstractItemView.EditTrigger.NoEditTriggers' in MAIN_WINDOW
    assert 'QAbstractItemView.SelectionBehavior.SelectRows' in MAIN_WINDOW
    assert 'QLabel("No matching shortcuts.", dialog)' in MAIN_WINDOW
    assert 'shortcut_query_matches(query, shortcut_tokens_value)' in MAIN_WINDOW
    assert 'QDialogButtonBox.StandardButton.Ok' in MAIN_WINDOW
    assert 'setattr(self, "shortcuts_dialog", None)' in MAIN_WINDOW


def test_all_documented_keyboard_shortcuts_are_live_actions():
    assert 'self.open_action.setShortcut(QKeySequence.Open)' in MAIN_WINDOW
    for shortcut in ("Ctrl+1", "Ctrl+2", "Ctrl+3", "Ctrl+4"):
        assert shortcut in MAIN_WINDOW
    assert 'self.flag_action.setShortcut(QKeySequence("F"))' in MAIN_WINDOW
    assert 'self.back_action.setShortcut(QKeySequence("Esc"))' in MAIN_WINDOW
    assert 'self.help_action.setShortcut(QKeySequence.HelpContents)' in MAIN_WINDOW
    assert 'self.quit_action.setShortcut(QKeySequence.Quit)' in MAIN_WINDOW


def test_brand_menu_contains_shortcuts_repository_and_issue_links_in_expected_sequence():
    help_pos = MAIN_WINDOW.index('QAction("Help", self)')
    shortcuts_pos = MAIN_WINDOW.index('QAction("Keyboard Shortcuts", self)', help_pos)
    repo_pos = MAIN_WINDOW.index('QAction("GitHub Repository", self)', shortcuts_pos)
    issue_pos = MAIN_WINDOW.index('QAction("Raise an Issue", self)', repo_pos)
    about_pos = MAIN_WINDOW.index('QAction("About Pystellation", self)', issue_pos)
    assert help_pos < shortcuts_pos < repo_pos < issue_pos < about_pos
    assert 'REPOSITORY_URL = "https://github.com/pythoine/pystellation"' in MAIN_WINDOW
    assert 'ISSUES_URL = "https://github.com/pythoine/pystellation/issues/new"' in MAIN_WINDOW


def test_readme_follows_public_nuxpad_style_and_requested_link_order():
    assert README.startswith('<p align="center">\n  <a href="https://github.com/pythoine/pystellation">')
    assert '# Pystellation\n\n**Python Source Visualiser**' in README
    assert 'Current release: **0.3.5**' in README
    assert '## What Pystellation is' in README
    assert '## Highlights' in README
    assert '## Interface' in README
    assert '## Useful keyboard shortcuts' in README
    assert '## Running from source' in README
    assert '## Scope' in README
    assert '## License' in README
    assert '## Links' in README

    pystellation = README.index('- Pystellation: <https://github.com/pythoine/pystellation>')
    issues = README.index('- Issues: <https://github.com/pythoine/pystellation/issues>', pystellation)
    suite = README.index('- Suite Pythoine: <https://github.com/pythoine/suite>', issues)
    publisher = README.index('- Publisher: <https://github.com/brunonlinespace/brunonlinespace>', suite)
    assert pystellation < issues < suite < publisher
