import hashlib
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
WINDOWS = os.name == "nt"
PIP_VERSION = (ROOT / "backend" / "pip-version.txt").read_text(encoding="utf-8").strip()


def ensure_installer(python: Path) -> None:
    installed = subprocess.check_output(
        [str(python), "-c", "from importlib.metadata import version; print(version('pip'))"],
        text=True,
    ).strip()
    if installed != PIP_VERSION:
        subprocess.run(
            [
                str(python),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--only-binary=:all:",
                "--no-deps",
                f"pip=={PIP_VERSION}",
            ],
            check=True,
        )


def install_if_changed(command, dependency_files, marker, cwd, installed, runtime=""):
    digest = hashlib.sha256(runtime.encode())
    for dependency_file in dependency_files:
        digest.update(dependency_file.read_bytes())
    expected = digest.hexdigest()
    if marker.is_file() and marker.read_text(encoding="utf-8") == expected and installed():
        return
    marker.unlink(missing_ok=True)
    subprocess.run(command, cwd=cwd, check=True)
    marker.write_text(expected, encoding="utf-8")


def python_dependencies_present(python: Path, manifests: tuple[Path, ...]) -> bool:
    packages = json.loads(
        subprocess.check_output([str(python), "-m", "pip", "list", "--format=json"], text=True)
    )
    versions = {package["name"].lower(): package["version"] for package in packages}
    pins = dict(
        line.split("==", 1)
        for manifest in manifests
        for line in manifest.read_text(encoding="utf-8").splitlines()
        if "==" in line
    )
    return (
        all(versions.get(name.lower()) == version for name, version in pins.items())
        and subprocess.run([str(python), "-m", "pip", "check"], capture_output=True, check=False).returncode
        == 0
    )


def stop(children: list[subprocess.Popen]):
    for child in reversed(children):
        if child.poll() is None:
            try:
                if WINDOWS:
                    child.send_signal(signal.CTRL_BREAK_EVENT)
                else:
                    os.killpg(child.pid, signal.SIGTERM)
            except OSError:
                child.terminate()
    for child in children:
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def main() -> int:
    if sys.version_info < (3, 11):  # noqa: UP036 - The launcher runs before dependency setup.
        print("Python 3.11 or newer is required.", file=sys.stderr)
        return 1

    node = shutil.which("node")
    npm = shutil.which("npm.cmd" if WINDOWS else "npm")
    node_version = subprocess.check_output([node, "--version"], text=True).strip() if node else ""
    if not node or not npm or int(node_version.lstrip("v").split(".")[0]) < 22:
        print("Node.js 22 or newer with npm is required.", file=sys.stderr)
        return 1

    venv = ROOT / ".venv"
    executable = "Scripts/python.exe" if WINDOWS else "bin/python"
    foreign = "bin/python" if WINDOWS else "Scripts/python.exe"
    if (venv / foreign).exists() or (venv / foreign).is_symlink():
        venv = ROOT / (".venv-windows" if WINDOWS else ".venv-posix")
    python = venv / executable
    if not python.is_file():
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    if subprocess.run(
        [str(python), "-c", "import sys; sys.exit(sys.version_info < (3, 11))"], check=False
    ).returncode:
        print(f"{venv.name} uses an incompatible Python. Move it aside and rerun startup.", file=sys.stderr)
        return 1
    ensure_installer(python)
    manifests = tuple(ROOT / "backend" / name for name in ("requirements.txt", "requirements-runtime.txt"))
    install_if_changed(
        [str(python), "-m", "pip", "install", "-r", str(manifests[0])],
        manifests,
        venv / ".requirements-sha256",
        ROOT,
        lambda: python_dependencies_present(python, manifests),
    )
    vite = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
    install_if_changed(
        [npm, "ci", "--include=dev", "--no-audit", "--no-fund"],
        (FRONTEND / "package.json", FRONTEND / "package-lock.json"),
        FRONTEND / "node_modules" / ".lock-sha256",
        FRONTEND,
        lambda: (
            vite.is_file()
            and subprocess.run(
                [npm, "ls", "--depth=0"], cwd=FRONTEND, capture_output=True, check=False
            ).returncode
            == 0
        ),
        f"{sys.platform}/{platform.machine()}/{node_version}",
    )

    launcher = (
        "from dotenv import load_dotenv; from os import getenv; import uvicorn; "
        "load_dotenv('.env'); uvicorn.run('backend.app.main:app', "
        "host=getenv('APP_HOST','127.0.0.1'), port=int(getenv('API_PORT','8000')))"
    )
    commands = [
        ([str(python), "-c", launcher], ROOT),
        ([node, str(vite)], FRONTEND),
    ]
    process_options = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
    )
    children = []

    def interrupt(_number, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    try:
        for command, cwd in commands:
            children.append(subprocess.Popen(command, cwd=cwd, **process_options))
        while all(child.poll() is None for child in children):
            time.sleep(0.25)
        return next(child.returncode or 1 for child in children if child.poll() is not None)
    except KeyboardInterrupt:
        return 0
    finally:
        stop(children)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Startup failed: {exc}", file=sys.stderr)
        sys.exit(1)
