import json
import os
from pathlib import Path

import keyring
from keyring.errors import KeyringError
from dotenv import load_dotenv
from cli.app_info import APP_NAME

APP_NAME = APP_NAME
CONFIG_DIR = Path.home() / ".kepler"
CONFIG_FILE = CONFIG_DIR / "config.json"

# Se cargan los .env de forma explicita para que funcionen sin importar
# donde este instalado el paquete. El .env del directorio actual tiene
# prioridad sobre el global (~/.kepler/.env). Las variables ya definidas
# en el sistema nunca se sobrescriben.
load_dotenv(Path.cwd() / ".env")
load_dotenv(CONFIG_DIR / ".env")

DEFAULTS = {
    "model": "gemini-2.5-flash",
    "output_path": str(Path.home() / "Documents"),
}

# Campos del encabezado del reporte: clave en config.json -> variable de entorno.
REPORT_FIELDS = {
    "company_name": "COMPANY_NAME",
    "employee_name": "EMPLOYEE_NAME",
    "project_name": "PROJECT_NAME",
}


class Config:
    API_KEY_USERNAME = "gemini_api_key"

    @classmethod
    def _ensure_config_file(cls) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        if not CONFIG_FILE.exists():
            CONFIG_FILE.write_text(
                json.dumps(DEFAULTS, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

    @classmethod
    def _read(cls) -> dict:
        cls._ensure_config_file()
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))

    @classmethod
    def _write(cls, data: dict) -> None:
        cls._ensure_config_file()
        CONFIG_FILE.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    @classmethod
    def _get_keyring_api_key(cls) -> str | None:
        try:
            return keyring.get_password(APP_NAME, cls.API_KEY_USERNAME)
        except KeyringError:
            return None

    @classmethod
    def get_api_key_source(cls) -> str | None:
        if cls._get_keyring_api_key():
            return "system"
        if os.getenv("GEMINI_API_KEY"):
            return "env"
        return None

    @classmethod
    def get_api_key(cls) -> str:
        key = cls._get_keyring_api_key() or os.getenv("GEMINI_API_KEY")
        if not key:
            raise ValueError(
                "GEMINI_API_KEY no configurada. Ejecuta: kepler config --set-key "
                "o define GEMINI_API_KEY en tu .env"
            )
        return key

    @classmethod
    def set_api_key(cls, key: str) -> None:
        normalized_key = key.strip()
        if not normalized_key:
            raise ValueError("La API key no puede estar vacia.")

        cls._ensure_config_file()
        try:
            keyring.set_password(APP_NAME, cls.API_KEY_USERNAME, normalized_key)
        except KeyringError as exc:
            raise RuntimeError(
                "No se pudo guardar la API key en el almacenamiento seguro del sistema."
            ) from exc

    @classmethod
    def delete_api_key(cls) -> None:
        try:
            keyring.delete_password(APP_NAME, cls.API_KEY_USERNAME)
        except KeyringError:
            return

    @classmethod
    def has_api_key(cls) -> bool:
        return bool(cls._get_keyring_api_key() or os.getenv("GEMINI_API_KEY"))

    @classmethod
    def get_model_name(cls) -> str:
        return cls._read().get("model") or os.getenv(
            "GEMINI_MODEL", DEFAULTS["model"]
        )

    @classmethod
    def set_model(cls, model: str) -> None:
        data = cls._read()
        data["model"] = model
        cls._write(data)

    @classmethod
    def get_output_path(cls) -> Path:
        return Path(cls._read().get("output_path", DEFAULTS["output_path"]))

    @classmethod
    def set_output_path(cls, path: str) -> None:
        resolved = Path(path).expanduser().resolve()
        data = cls._read()
        data["output_path"] = str(resolved)
        cls._write(data)

    @classmethod
    def get_report_value(cls, field: str) -> str | None:
        """Valor de un campo del reporte: config.json > variable de entorno."""
        if field not in REPORT_FIELDS:
            raise KeyError(field)
        value = cls._read().get(field) or os.getenv(REPORT_FIELDS[field])
        return value.strip() if isinstance(value, str) and value.strip() else None

    @classmethod
    def set_report_value(cls, field: str, value: str | None) -> None:
        """Guarda (o elimina si value esta vacio) un campo del reporte."""
        if field not in REPORT_FIELDS:
            raise KeyError(field)
        data = cls._read()
        normalized = (value or "").strip()
        if normalized:
            data[field] = normalized
        else:
            data.pop(field, None)
        cls._write(data)

    @classmethod
    def has_filesystem_permission(cls) -> bool:
        """Si el usuario ya autorizó los comandos del sistema (dir, cd, tree...)."""
        try:
            return cls._read().get("filesystem_permission") is True
        except (OSError, ValueError):
            return False

    @classmethod
    def set_filesystem_permission(cls, granted: bool) -> None:
        data = cls._read()
        if granted:
            data["filesystem_permission"] = True
        else:
            data.pop("filesystem_permission", None)
        cls._write(data)

    # ------------------------------------------------------------------ correo

    EMAIL_KEY = "email"
    EMAIL_LAST_RECIPIENTS_KEY = "email_last_recipients"

    @classmethod
    def _smtp_password_username(cls, address: str) -> str:
        return f"smtp:{address.lower()}"

    @classmethod
    def get_email_settings(cls) -> dict | None:
        """Remitente configurado: {address, name, host, port, security} o None."""
        settings = cls._read().get(cls.EMAIL_KEY)
        if isinstance(settings, dict) and settings.get("address") and settings.get("host"):
            return settings
        return None

    @classmethod
    def set_email_settings(cls, settings: dict, password: str) -> None:
        if not password:
            raise ValueError("La contraseña del correo no puede estar vacía.")
        try:
            keyring.set_password(
                APP_NAME, cls._smtp_password_username(settings["address"]), password
            )
        except KeyringError as exc:
            raise RuntimeError(
                "No se pudo guardar la contraseña del correo en el almacenamiento seguro del sistema."
            ) from exc
        data = cls._read()
        previous = data.get(cls.EMAIL_KEY)
        data[cls.EMAIL_KEY] = settings
        cls._write(data)
        # Si cambió la cuenta, se borra la contraseña de la anterior
        if (
            isinstance(previous, dict)
            and previous.get("address")
            and previous["address"].lower() != settings["address"].lower()
        ):
            cls._delete_smtp_password(previous["address"])

    @classmethod
    def get_email_password(cls) -> str | None:
        settings = cls.get_email_settings()
        if not settings:
            return None
        try:
            stored = keyring.get_password(
                APP_NAME, cls._smtp_password_username(settings["address"])
            )
        except KeyringError:
            stored = None
        return stored or os.getenv("SMTP_PASSWORD")

    @classmethod
    def _delete_smtp_password(cls, address: str) -> None:
        try:
            keyring.delete_password(APP_NAME, cls._smtp_password_username(address))
        except KeyringError:
            pass

    @classmethod
    def clear_email_settings(cls) -> None:
        settings = cls._read().get(cls.EMAIL_KEY)
        if isinstance(settings, dict) and settings.get("address"):
            cls._delete_smtp_password(settings["address"])
        data = cls._read()
        data.pop(cls.EMAIL_KEY, None)
        data.pop(cls.EMAIL_LAST_RECIPIENTS_KEY, None)
        cls._write(data)

    @classmethod
    def get_last_recipients(cls) -> dict:
        value = cls._read().get(cls.EMAIL_LAST_RECIPIENTS_KEY)
        return value if isinstance(value, dict) else {}

    @classmethod
    def set_last_recipients(cls, to: list[str], cc: list[str], bcc: list[str]) -> None:
        data = cls._read()
        data[cls.EMAIL_LAST_RECIPIENTS_KEY] = {"to": to, "cc": cc, "bcc": bcc}
        cls._write(data)

    @classmethod
    def get_last_report(cls) -> Path | None:
        """Último reporte generado por 'kepler generate', si todavía existe."""
        value = cls._read().get("last_report")
        if isinstance(value, str) and value and Path(value).is_file():
            return Path(value)
        return None

    @classmethod
    def set_last_report(cls, path: Path) -> None:
        data = cls._read()
        data["last_report"] = str(Path(path).resolve())
        cls._write(data)

    @classmethod
    def get_prompt_override_path(cls) -> Path:
        """Prompt personalizado del usuario, independiente de la instalacion."""
        return CONFIG_DIR / "generate_summary.md"

    @classmethod
    def get_commits_cache_path(cls) -> Path:
        cls._ensure_config_file()
        return CONFIG_DIR / "commits.json"

    @classmethod
    def all(cls) -> dict:
        data = cls._read()
        data["has_api_key"] = cls.has_api_key()
        data["api_key_source"] = cls.get_api_key_source()
        data["commits_cache_path"] = str(cls.get_commits_cache_path())
        return data
