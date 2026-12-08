from pathlib import Path

import pytest

from scripts.start import PIP_VERSION, ensure_installer


@pytest.mark.parametrize(("version", "needs_update"), [("25.0.1", True), (PIP_VERSION, False)])
def test_bootstrap_checks_installed_pip_before_dependencies(monkeypatch, version, needs_update):
    commands = []
    monkeypatch.setattr("scripts.start.subprocess.check_output", lambda *args, **kwargs: version + "\n")
    monkeypatch.setattr("scripts.start.subprocess.run", lambda command, **kwargs: commands.append(command))

    ensure_installer(Path("python"))

    if needs_update:
        assert commands == [
            [
                "python",
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--only-binary=:all:",
                "--no-deps",
                f"pip=={PIP_VERSION}",
            ]
        ]
    else:
        assert commands == []
