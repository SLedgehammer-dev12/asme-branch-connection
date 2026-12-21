"""Tests for PyInstaller packaging arguments and standalone launcher helpers."""

import os
import sys

import build_exe
import launcher


def test_build_pyinstaller_args_includes_required_hidden_imports():
    args = build_exe.build_pyinstaller_args(mode="onefile", is_win=False)
    assert "--hidden-import=ui.ui_2d_section" in args
    assert "--hidden-import=ui.ui_3d_viewer" in args
    assert "--hidden-import=ui.ui_modes" in args
    assert "--hidden-import=logs.logbook_structure" in args
    assert "--hidden-import=streamlit.components.v1" in args
    assert "--hidden-import=reportlab.graphics.shapes" in args
    assert "--hidden-import=reportlab.pdfbase.ttfonts" in args
    # Must never bundle local runtime logbook JSON
    assert not any("logs:logs" in a or "logs;logs" in a for a in args)


def test_launcher_get_free_port_and_base_dir(monkeypatch):
    port = launcher.get_free_port()
    assert isinstance(port, int) and port > 0
    assert os.path.isdir(launcher.get_base_dir())

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", "/tmp/fake_meipass", raising=False)
    assert launcher.get_base_dir() == "/tmp/fake_meipass"
