"""Comprobación e instalación de actualizaciones de Kepler desde GitHub.

Se compara el *commit* instalado con el último commit publicado (no solo el
número de versión), así cualquier cambio subido a GitHub llega a los usuarios
aunque no se haya cambiado VERSION.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from importlib import metadata
from pathlib import Path

from cli.app_info import APP_NAME, VERSION

GITHUB_REPO = "Froggap/kepler-cli"
GITHUB_BRANCH = "main"
GIT_URL = f"git+https://github.com/{GITHUB_REPO}.git"
HTTP_TIMEOUT_SECONDS = 15
_VERSION_RE = re.compile(r'^VERSION\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)


class UpdateCheckError(Exception):
    """No se pudo consultar la versión publicada."""


@dataclass
class RemoteRelease:
    commit: str
    version: str
    date: datetime  # hora local
    message: str

    @property
    def install_url(self) -> str:
        return f"{GIT_URL}@{self.commit}"


@dataclass
class InstalledRelease:
    version: str
    commit: str | None
    date: datetime | None  # cuándo se instaló
    editable: bool
    source: str | None  # carpeta del código si es una instalación de desarrollo


def format_date(value: datetime | None) -> str:
    return value.strftime("%d/%m/%Y %H:%M") if value else "fecha desconocida"


def parse_version(value: str) -> tuple[int, ...]:
    parts = []
    for piece in value.split("."):
        match = re.match(r"\d+", piece)
        parts.append(int(match.group()) if match else 0)
    return tuple(parts)


# ----------------------------------------------------------------- remoto


def _http_get(url: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": APP_NAME, "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            raise UpdateCheckError(
                "GitHub limitó las consultas temporalmente. Inténtalo en unos minutos."
            ) from exc
        raise UpdateCheckError(f"GitHub respondió con el error {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateCheckError(
            "No se pudo conectar con GitHub. Revisa tu conexión a internet."
        ) from exc


def fetch_latest_release() -> RemoteRelease:
    """Último commit de la rama principal y la versión que declara."""
    try:
        data = json.loads(
            _http_get(
                f"https://api.github.com/repos/{GITHUB_REPO}/commits/{GITHUB_BRANCH}"
            )
        )
        commit = data["sha"]
        raw_date = data["commit"]["committer"]["date"]
        message = data["commit"]["message"].splitlines()[0]
    except (KeyError, ValueError, TypeError) as exc:
        raise UpdateCheckError("GitHub devolvió una respuesta inesperada.") from exc

    app_info = _http_get(
        f"https://raw.githubusercontent.com/{GITHUB_REPO}/{commit}/cli/app_info.py"
    ).decode("utf-8", errors="replace")
    match = _VERSION_RE.search(app_info)
    date = datetime.fromisoformat(raw_date.replace("Z", "+00:00")).astimezone()
    return RemoteRelease(
        commit=commit,
        version=match.group(1) if match else "?",
        date=date,
        message=message,
    )


# ----------------------------------------------------------------- local


def get_installed_release() -> InstalledRelease:
    try:
        dist = metadata.distribution(APP_NAME)
    except metadata.PackageNotFoundError:
        return InstalledRelease(
            version=VERSION, commit=None, date=None, editable=True,
            source=str(Path(__file__).resolve().parent.parent),
        )

    commit, editable, source = None, False, None
    try:
        direct_url = json.loads(dist.read_text("direct_url.json") or "{}")
    except ValueError:
        direct_url = {}
    commit = (direct_url.get("vcs_info") or {}).get("commit_id")
    editable = bool((direct_url.get("dir_info") or {}).get("editable"))
    if direct_url.get("url", "").startswith("file:"):
        source = direct_url["url"].removeprefix("file:///").removeprefix("file://")

    # Si el código que se está ejecutando no vive dentro de site-packages,
    # es una instalación de desarrollo aunque falte direct_url.json.
    package_root = Path(__file__).resolve().parent.parent
    site_root = Path(dist.locate_file("")).resolve()
    if site_root not in package_root.parents and package_root != site_root:
        editable, source = True, str(package_root)

    installed_at = None
    for file in dist.files or []:
        if file.name == "METADATA":
            try:
                installed_at = datetime.fromtimestamp(
                    Path(dist.locate_file(file)).stat().st_mtime
                )
            except OSError:
                pass
            break

    return InstalledRelease(
        version=dist.version, commit=commit, date=installed_at,
        editable=editable, source=source,
    )


def is_up_to_date(installed: InstalledRelease, remote: RemoteRelease) -> bool:
    if installed.commit:
        return installed.commit == remote.commit
    # Instalaciones antiguas sin commit registrado: solo se puede comparar la versión
    return parse_version(installed.version) >= parse_version(remote.version)


# ------------------------------------------------------------- instalación

# Se ejecuta en un proceso aparte: espera a que Kepler se cierre (en Windows el
# .exe queda bloqueado mientras corre), instala, reintenta si el archivo está en
# uso, guarda un log y deja la ventana abierta para ver el resultado.
UPDATER_SCRIPT = r'''
import subprocess, sys, time
from datetime import datetime

parent_pid, url, version, log_path, keep_open = (
    int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5] == "1"
)
LOCKED = ("WinError 32", "being used by another process", "utilizado por otro proceso",
          "Access is denied", "Acceso denegado")

def log(text):
    with open(log_path, "a", encoding="utf-8") as fh:
        fh.write(text + "\n")

def wait_for_exit(pid, timeout=30):
    if sys.platform == "win32":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if handle:
            ctypes.windll.kernel32.WaitForSingleObject(handle, timeout * 1000)
            ctypes.windll.kernel32.CloseHandle(handle)
    else:
        import os
        end = time.time() + timeout
        while time.time() < end:
            try:
                os.kill(pid, 0)
            except OSError:
                return
            time.sleep(0.2)

def pip(*args):
    result = subprocess.run([sys.executable, "-m", "pip", *args, "--disable-pip-version-check"],
                            capture_output=True, text=True)
    log(f"$ pip {' '.join(args)}\n{result.stdout}\n{result.stderr}")
    return result

log(f"===== {datetime.now():%Y-%m-%d %H:%M:%S} actualización a v{version} ({url})")
print(f"\n  Actualizando Kepler a v{version}...\n")
if parent_pid > 0:
    wait_for_exit(parent_pid)

ok = False
for attempt in range(1, 4):
    result = pip("install", "--upgrade", "--force-reinstall", "--no-deps", url)
    if result.returncode == 0:
        ok = True
        break
    output = result.stdout + result.stderr
    if any(marker in output for marker in LOCKED) and keep_open and attempt < 3:
        print("  Kepler sigue abierto en otra ventana. Ciérrala y presiona Enter para reintentar...")
        input()
        continue
    break

if ok:
    deps = pip("install", url)  # instala dependencias nuevas, si las hay
    if deps.returncode != 0:
        print("  Kepler se actualizó, pero falló la instalación de dependencias.")
    print(f"  ✨ Kepler actualizado a v{version}. Ya puedes volver a abrirlo.")
    log("RESULTADO: OK")
else:
    tail = "\n".join((result.stdout + result.stderr).strip().splitlines()[-6:])
    print(f"  ❌ No se pudo actualizar:\n\n{tail}\n")
    print(f"  Detalles en: {log_path}")
    log("RESULTADO: ERROR")

if keep_open:
    input("\n  Presiona Enter para cerrar esta ventana...")
'''


def launch_update(remote: RemoteRelease, log_dir: Path) -> Path:
    """Lanza la instalación en un proceso aparte y devuelve la ruta del log."""
    import os
    import subprocess

    log_dir.mkdir(parents=True, exist_ok=True)
    script_path = log_dir / "updater.py"
    log_path = log_dir / "update.log"
    script_path.write_text(UPDATER_SCRIPT, encoding="utf-8")

    if sys.platform == "win32":
        # Windows bloquea kepler.exe mientras corre: se instala en otra ventana
        # que espera a que este proceso termine.
        args = [sys.executable, str(script_path), str(os.getpid()),
                remote.install_url, remote.version, str(log_path), "1"]
        subprocess.Popen(args, creationflags=subprocess.CREATE_NEW_CONSOLE, close_fds=True)
    else:
        # En Linux/macOS se puede reemplazar el programa en uso: se instala aquí mismo.
        args = [sys.executable, str(script_path), "0",
                remote.install_url, remote.version, str(log_path), "0"]
        subprocess.run(args)
    return log_path
