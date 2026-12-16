import subprocess
from pathlib import Path


def _git(args: list[str], target_dir: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=str(target_dir),
        )
    except (OSError, ValueError):
        return None
    output = result.stdout.strip()
    return output if result.returncode == 0 and output else None


def get_project_name(target_dir: Path) -> str:
    """Obtiene el nombre del proyecto a partir del remoto 'origin' o de la carpeta."""
    url = _git(["remote", "get-url", "origin"], target_dir)
    if url:
        # Soporta https://host/org/repo.git, git@host:org/repo.git y rutas locales
        name = url.rstrip("/").replace("\\", "/").split("/")[-1].split(":")[-1]
        name = name.removesuffix(".git")
        if name:
            return name
    return target_dir.resolve().name


def get_git_user_name(target_dir: Path) -> str | None:
    """Nombre configurado en git (user.name), si existe."""
    return _git(["config", "user.name"], target_dir)
