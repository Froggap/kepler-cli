import mimetypes
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path

SMTP_TIMEOUT_SECONDS = 30

# Proveedores conocidos: dominio del correo -> servidor SMTP
SMTP_PRESETS = {
    "gmail": {"host": "smtp.gmail.com", "port": 587, "security": "starttls"},
    "outlook": {"host": "smtp.office365.com", "port": 587, "security": "starttls"},
}
DOMAIN_TO_PRESET = {
    "gmail.com": "gmail",
    "googlemail.com": "gmail",
    "outlook.com": "outlook",
    "outlook.es": "outlook",
    "hotmail.com": "outlook",
    "hotmail.es": "outlook",
    "live.com": "outlook",
}

_EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


class EmailError(Exception):
    """Error al enviar correo, con un mensaje listo para mostrar al usuario."""


# Límite práctico de adjuntos de la mayoría de proveedores (Gmail/Outlook: ~25 MB
# incluyendo la codificación base64, que aumenta el tamaño en ~33 %).
MAX_ATTACHMENTS_BYTES = 18 * 1024 * 1024

EMAIL_TEMPLATE_NAME = "email_template.md"
EMAIL_TEMPLATE_EXAMPLE_NAME = "email_template.example.md"
_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_SUBJECT_RE = re.compile(r"^\s*asunto\s*:\s*(.*)$", re.IGNORECASE)


def user_template_path() -> Path:
    from config.config_impl import CONFIG_DIR

    return CONFIG_DIR / EMAIL_TEMPLATE_NAME


def default_template_text() -> str:
    path = _PROMPTS_DIR / EMAIL_TEMPLATE_EXAMPLE_NAME
    if path.exists():
        return path.read_text(encoding="utf-8")
    from importlib.resources import files

    return files("prompts").joinpath(EMAIL_TEMPLATE_EXAMPLE_NAME).read_text(encoding="utf-8")


def active_template_path() -> Path | None:
    """Plantilla personalizada en uso, si existe (~/.kepler > prompts/)."""
    for candidate in (user_template_path(), _PROMPTS_DIR / EMAIL_TEMPLATE_NAME):
        if candidate.is_file():
            return candidate
    return None


def render_email_template(context: dict, template_text: str | None = None) -> tuple[str, str]:
    """Devuelve (asunto, cuerpo) a partir de la plantilla y las variables dadas.

    Las variables desconocidas se dejan tal cual para que el error sea visible
    en el resumen antes de enviar.
    """
    if template_text is None:
        path = active_template_path()
        template_text = path.read_text(encoding="utf-8") if path else default_template_text()

    text = _COMMENT_RE.sub("", template_text)
    for key, value in context.items():
        text = text.replace("{" + key + "}", str(value))

    lines = text.strip("\n").splitlines()
    subject = ""
    if lines:
        match = _SUBJECT_RE.match(lines[0])
        if match:
            subject = match.group(1).strip()
            lines = lines[1:]
    # Limpia separadores vacíos que quedan si falta alguna variable (ej. " - " final)
    subject = re.sub(r"(\s*-\s*)+$", "", subject).strip()
    body = "\n".join(lines).strip("\n") + "\n"
    return subject, body


def is_valid_email(address: str) -> bool:
    return bool(_EMAIL_RE.match(address.strip()))


def parse_recipients(values: list[str] | str | None) -> list[str]:
    """Acepta varias opciones y/o listas separadas por coma o punto y coma.

    Devuelve direcciones únicas (sin distinguir mayúsculas) en el orden dado.
    Lanza ValueError si alguna dirección no es válida.
    """
    if not values:
        return []
    if isinstance(values, str):
        values = [values]
    result, seen, invalid = [], set(), []
    for value in values:
        for part in re.split(r"[,;]", value or ""):
            address = part.strip()
            if not address:
                continue
            if not is_valid_email(address):
                invalid.append(address)
                continue
            if address.lower() not in seen:
                seen.add(address.lower())
                result.append(address)
    if invalid:
        raise ValueError(f"Correo(s) no válido(s): {', '.join(invalid)}")
    return result


def detect_preset(address: str) -> str | None:
    domain = address.rsplit("@", 1)[-1].lower()
    return DOMAIN_TO_PRESET.get(domain)


def build_message(
    sender_address: str,
    sender_name: str | None,
    to: list[str],
    cc: list[str],
    subject: str,
    body: str,
    attachments: list[Path],
) -> EmailMessage:
    """Construye el mensaje. Los CCO no van en las cabeceras: se pasan al enviar."""
    msg = EmailMessage()
    msg["From"] = formataddr((sender_name or "", sender_address))
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg["Subject"] = subject
    # Sin fecha, los filtros antispam penalizan el mensaje (MISSING_DATE)
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=sender_address.rsplit("@", 1)[-1])
    msg.set_content(body)

    for path in attachments:
        mime, _ = mimetypes.guess_type(path.name)
        if path.suffix.lower() == ".docx":
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        maintype, subtype = (mime or "application/octet-stream").split("/", 1)
        msg.add_attachment(
            path.read_bytes(), maintype=maintype, subtype=subtype, filename=path.name
        )
    return msg


def _connect(settings: dict) -> smtplib.SMTP:
    host, port = settings["host"], int(settings["port"])
    security = settings.get("security", "starttls")
    context = ssl.create_default_context()
    if security == "ssl":
        return smtplib.SMTP_SSL(host, port, timeout=SMTP_TIMEOUT_SECONDS, context=context)
    server = smtplib.SMTP(host, port, timeout=SMTP_TIMEOUT_SECONDS)
    if security == "starttls":
        server.starttls(context=context)
    return server


def _auth_help(settings: dict) -> str:
    host = settings.get("host", "")
    if "gmail" in host:
        return (
            "Gmail requiere una 'Contraseña de aplicación' (no tu contraseña normal): "
            "activa la verificación en dos pasos y créala en https://myaccount.google.com/apppasswords. "
            "Luego ejecuta 'kepler config --email-setup'."
        )
    if "office365" in host or "outlook" in host:
        return (
            "Revisa la contraseña. En cuentas de empresa, el administrador debe tener habilitado "
            "'SMTP AUTH' para tu buzón; algunas cuentas solo permiten contraseñas de aplicación."
        )
    return "Revisa el usuario y la contraseña con 'kepler config --email-setup'."


def _send_or_login(settings: dict, password: str, message: EmailMessage | None, recipients: list[str]):
    try:
        with _connect(settings) as server:
            server.login(settings.get("username") or settings["address"], password)
            if message is not None:
                refused = server.send_message(
                    message, from_addr=settings["address"], to_addrs=recipients
                )
                return refused
    except smtplib.SMTPAuthenticationError as exc:
        raise EmailError(f"El servidor rechazó el usuario o la contraseña. {_auth_help(settings)}") from exc
    except smtplib.SMTPRecipientsRefused as exc:
        raise EmailError(
            f"El servidor rechazó todos los destinatarios: {', '.join(exc.recipients)}"
        ) from exc
    except smtplib.SMTPSenderRefused as exc:
        raise EmailError(
            f"El servidor rechazó el remitente {exc.sender}: {exc.smtp_error.decode(errors='replace')}"
        ) from exc
    except smtplib.SMTPException as exc:
        raise EmailError(f"Error del servidor de correo: {exc}") from exc
    except ssl.SSLError as exc:
        raise EmailError(
            f"Error de seguridad (SSL/TLS) con {settings['host']}:{settings['port']}. "
            "Revisa el puerto y el tipo de seguridad."
        ) from exc
    except OSError as exc:
        raise EmailError(
            f"No se pudo conectar con {settings['host']}:{settings['port']} ({exc}). "
            "Revisa tu conexión a internet y el servidor configurado."
        ) from exc
    return {}


def verify_login(settings: dict, password: str) -> None:
    """Comprueba conexión y credenciales sin enviar ningún correo."""
    _send_or_login(settings, password, None, [])


def send_email(
    settings: dict,
    password: str,
    to: list[str],
    cc: list[str],
    bcc: list[str],
    subject: str,
    body: str,
    attachments: list[Path],
) -> dict:
    """Envía el correo. Devuelve los destinatarios rechazados (si los hubo)."""
    message = build_message(
        sender_address=settings["address"],
        sender_name=settings.get("name"),
        to=to,
        cc=cc,
        subject=subject,
        body=body,
        attachments=attachments,
    )
    return _send_or_login(settings, password, message, [*to, *cc, *bcc])
