"""Exercise the existing project loaders through the two Open menu choices."""
from pathlib import Path
import os
from fnmatch import fnmatchcase
from unittest.mock import Mock
import zipfile

import pytest

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from pystellation.main_window import MainWindow
from pystellation.theme import apply_theme


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    instance = QApplication.instance() or QApplication([])
    apply_theme(instance)
    return instance


@pytest.fixture
def window(app):
    instance = MainWindow()
    instance.show()
    instance.activateWindow()
    app.processEvents()
    yield instance
    instance.close()
    instance.deleteLater()
    app.processEvents()


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "demo"
    folder.mkdir()
    (folder / "main.py").write_text("from helper import run\nrun()\n", encoding="utf-8")
    (folder / "helper.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    archive = tmp_path / "demo.ZiP"
    with zipfile.ZipFile(archive, "w") as z:
        for file in folder.iterdir():
            z.write(file, f"demo/{file.name}")
    return folder, archive


def test_open_menu_has_only_the_two_existing_source_types(window):
    assert window.open_button.menu() is window.open_menu
    assert [action.text() for action in window.open_menu.actions()] == [
        "Open Project Folder…", "Open ZIP Archive…"
    ]
    assert window.open_button.height() == 32
    assert window.open_button.maximumHeight() == 32


@pytest.mark.parametrize("via_shortcut", [False, True], ids=["button", "ctrl-o"])
def test_open_menu_is_accessible_from_button_and_keyboard(window, app, via_shortcut):
    shown = []
    def on_show():
        shown.append(True)
        QTimer.singleShot(0, window.open_menu.close)
    window.open_menu.aboutToShow.connect(on_show)
    if via_shortcut:
        QTest.keyClick(window, Qt.Key.Key_O, Qt.KeyboardModifier.ControlModifier)
    else:
        QTest.mouseClick(window.open_button, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert shown == [True]


def test_folder_and_zip_choices_use_native_pickers_and_same_analysis(window, project, monkeypatch):
    folder, archive = project
    folder_picker = Mock(return_value=str(folder))
    zip_picker = Mock(return_value=(str(archive), "ZIP archives"))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", folder_picker)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", zip_picker)

    window.open_project_action.trigger()
    folder_picker.assert_called_once_with(window, "Open Python project")
    assert window._input_path == folder
    assert window._source.project_name == folder.name
    nodes, edges = window._source.nodes, window._source.edges
    assert nodes and edges

    window.open_zip_action.trigger()
    args, kwargs = zip_picker.call_args
    assert args[:3] == (window, "Open ZIP archive", "")
    assert len(args) == 4 and kwargs == {}
    patterns = args[3].partition("(")[2].removesuffix(")").split()
    for suffix in ("zip", "ZIP", "Zip", "ZiP", "ZIp", "zIP", "zIp", "ziP"):
        assert any(fnmatchcase(f"demo.{suffix}", pattern) for pattern in patterns)
    assert not any(fnmatchcase("demo.py", pattern) for pattern in patterns)
    assert window._input_path == archive
    assert window._source.project_name == archive.name
    assert window._source.nodes == nodes
    assert window._source.edges == edges
    assert window.rescan_button.isEnabled()

    extracted = window._prepared.root
    assert extracted.is_dir()
    window.rescan_button.click()
    assert window._input_path == archive
    assert window._source.nodes == nodes and window._source.edges == edges
    assert not extracted.exists()
    extracted = window._prepared.root
    window.close()
    assert not extracted.exists()


@pytest.mark.parametrize("archive_choice", [False, True], ids=["folder", "zip"])
def test_cancel_leaves_current_project_intact(window, project, monkeypatch, archive_choice):
    folder, _ = project
    window.load_project(folder)
    source, prepared = window._source, window._prepared
    load = Mock(wraps=window.load_project)
    monkeypatch.setattr(window, "load_project", load)
    if archive_choice:
        monkeypatch.setattr(QFileDialog, "getOpenFileName", Mock(return_value=("", "")))
        window.open_zip_action.trigger()
    else:
        monkeypatch.setattr(QFileDialog, "getExistingDirectory", Mock(return_value=""))
        window.open_project_action.trigger()
    load.assert_not_called()
    assert window._source is source and window._prepared is prepared
    assert window._input_path == folder


def test_bad_archive_preserves_current_project(window, project, tmp_path, monkeypatch):
    folder, _ = project
    window.load_project(folder)
    source, prepared = window._source, window._prepared
    corrupt = tmp_path / "bad.zip"
    corrupt.write_text("Not an archive", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", Mock(return_value=(str(corrupt), "")))
    error = Mock()
    monkeypatch.setattr(QMessageBox, "critical", error)
    window.open_zip_action.trigger()
    error.assert_called_once()
    assert "Could not analyse project" in error.call_args.args[2]
    assert window._source is source and window._prepared is prepared
    assert window._input_path == folder


@pytest.mark.parametrize("kind", ["folder", "zip", "py"])
def test_drag_and_drop_retains_existing_input_policy(window, project, kind):
    folder, archive = project
    path = {"folder": folder, "zip": archive, "py": folder / "main.py"}[kind]
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path))])
    drag = QDragEnterEvent(QPoint(0, 0), Qt.DropAction.CopyAction, mime,
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    window.dragEnterEvent(drag)
    drop = QDropEvent(QPointF(0, 0), Qt.DropAction.CopyAction, mime,
                      Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    window.dropEvent(drop)
    if kind == "py":
        assert not drag.isAccepted() and not drop.isAccepted()
        assert window._source is None
    else:
        assert drag.isAccepted() and drop.isAccepted()
        assert window._input_path == path
        assert window._source.nodes
