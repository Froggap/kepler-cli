import typer
from rich.console import Console
from rich.markup import escape
from rich.progress import Progress, SpinnerColumn, TextColumn
from pathlib import Path
from typing import List, Optional
import click
import subprocess
import json
import sys
from cli.app_info import APP_DESCRIPTION, APP_NAME, VERSION

app = typer.Typer(
    name="cli-kepler",
    help="A CLI tool for managing Kepler projects.",
    add_completion=False,
)

console = Console()


@app.command("generate")
def generate_content(
    branch: Optional[str] = typer.Option(
        None,
        "--branch",
        "-b",
        help="Rama específica a analizar (por defecto: rama actual)",
    ),
    days: Optional[int] = typer.Option(
        7,
        "--days",
        "-d",
        help="Número de días hacia atrás para analizar commits",
        min=1,
    ),
    author: Optional[str] = typer.Option(
        None,
        "--author",
        "-a",
        help="Filtrar commits por autor",
    ),
    detailed: bool = typer.Option(
        False,
        "--detailed",
        help="Incluir análisis detallado con IA",
    ),
    from_remote: bool = typer.Option(
        False,
        "--remote",
        help="Obtener commits desde repositorio remoto",
    ),
    since: Optional[str] = typer.Option(
        None,
        "--since",
        "-s",
        help="Fecha de inicio en formato YYYY-MM-DD (ej: 2025-02-01)",
    ),
    until: Optional[str] = typer.Option(
        None,
        "--until",
        "-u",
        help="Fecha de fin en formato YYYY-MM-DD (ej: 2025-02-28)",
    ),
    company: Optional[str] = typer.Option(
        None,
        "--company",
        "-c",
        help="Nombre de la empresa para este reporte (por defecto: el configurado)",
    ),
    employee: Optional[str] = typer.Option(
        None,
        "--employee",
        "-e",
        help="Nombre del colaborador para este reporte (por defecto: el configurado)",
    ),
    project: Optional[str] = typer.Option(
        None,
        "--project",
        "-p",
        help="Nombre del proyecto (por defecto: nombre del repositorio)",
    ),
    working_dir: Optional[Path] = typer.Option(
        None,
        "--working-dir",
        help="Directorio desde donde ejecutar los comandos git.",
        hidden=True,
    ),
):
    "Genera un reporte de commits."
    from config.config_impl import Config

    console.print(f"\n[bold cyan]Generando reporte de commits...[/bold cyan]\n")
    target_dir = working_dir or Path.cwd()
    commits_output_path = Config.get_commits_cache_path()
    reports_output_dir = Config.get_output_path()
    reports_output_dir.mkdir(parents=True, exist_ok=True)

    from config.prompt_config import ReportConfig
    from utils.git_util import get_project_name, get_git_user_name

    company_name = (company or "").strip() or _resolve_company_name()
    employee_name = (
        (employee or "").strip()
        or ReportConfig.employee_name()
        or author
        or get_git_user_name(target_dir)
        or ReportConfig.DEFAULT_EMPLOYEE_NAME
    )
    project_name = (
        (project or "").strip()
        or get_project_name(target_dir)
        or ReportConfig.project_name()
        or ReportConfig.DEFAULT_PROJECT_NAME
    )

    console.print("[bold]🏢 Encabezado del reporte:[/bold]")
    console.print(f"  - Empresa:     [green]{company_name}[/green]")
    console.print(f"  - Colaborador: [green]{employee_name}[/green]")
    console.print(f"  - Proyecto:    [green]{project_name}[/green]\n")

    console.print("[bold]🔍 Filtros aplicados:[/bold]")
    console.print(f"  - Rama:   [green]{branch or 'Actual'}[/green]")
    console.print(f"  - Autor:  [green]{author or 'Cualquiera'}[/green]")
    console.print(f"  - Desde:  [green]{since or f'últimos {days} días'}[/green]")
    console.print(f"  - Hasta:  [green]{until or 'hoy'}[/green]")
    console.print(f"  - Dir:    [green]{target_dir}[/green]\n")

    try:
        git_cmd = [
            "git",
            "log",
            "--pretty=format:%H%x00%an%x00%ad%x00%s%x01",
            "--date=iso",
        ]
        if branch:
            git_cmd.append(branch)
        if author:
            git_cmd += [f"--author={author}"]
        if since:
            git_cmd += [f"--since={since}"]
        if until:
            git_cmd += [f"--until={until}"]
        if not since and not until:
            git_cmd += [f"--since={days} days ago"]

        # console.print(f"[dim]🛠  git cmd: {' '.join(git_cmd)}[/dim]\n")
        with Progress(
            SpinnerColumn(style="cyan"),
            TextColumn("[bold cyan]Obteniendo commits desde Git...[/bold cyan]"),
            transient=True,
            console=console,
        ) as progress:
            progress.add_task("git", total=None)
            result = subprocess.run(
                git_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=True,
                cwd=str(target_dir),
            )

        lines = result.stdout.strip()
        if not lines:
            console.print(
                "[yellow]⚠️  No se encontraron commits con los filtros aplicados.[/yellow]"
            )
            return

        # Parseo seguro: separadores nulos en lugar de JSON crudo
        records = [r for r in lines.split("\x01") if r.strip()]
        data = []
        for record in records:
            parts = record.strip().split("\x00")
            if len(parts) == 4:
                data.append(
                    {
                        "hash": parts[0].strip(),
                        "author": parts[1].strip(),
                        "date": parts[2].strip(),
                        "message": parts[3].strip(),
                    }
                )

        if not data:
            console.print(
                "[yellow]⚠️  No se encontraron commits válidos tras parsear.[/yellow]"
            )
            return

        output_path = commits_output_path
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        console.print(
            f"[bold green]✅ {len(data)} commits guardados en:[/bold green] [cyan]{output_path}[/cyan]"
        )
        from service.ai_service import AIReportService
        from utils.date_util import resolve_period

        service = AIReportService()

        month, year = resolve_period(since=since, until=until, days=days)
        with Progress(
            SpinnerColumn(style="magenta"),
            TextColumn("[bold magenta][Kepler]: Generando análisis con IA...[/bold magenta]"),
            transient=True,
            console=console,
        ) as progress:
            progress.add_task("ai", total=None)
            report_data = service.generate_report(
                commits=data,
                company_name=company_name,
                employee_name=employee_name,
                month=month,
                year=year,
                project_name=project_name,
            )

        docx_path = reports_output_dir / f"reporte_{month}_{year}.docx"
        from service.word_service import WordService

        WordService(report_data).build().save(str(docx_path))
        console.print(
            f"[bold green]✅ Reporte generado en:[/bold green] [cyan]{docx_path}[/cyan]"
        )
        try:
            Config.set_last_report(docx_path)
        except OSError:
            pass
        _offer_send_after_generate(docx_path)

    except subprocess.CalledProcessError as e:
        console.print(f"[bold red]❌ Error ejecutando git:[/bold red]\n{e.stderr}")
    except json.JSONDecodeError as e:
        console.print(f"[bold red]❌ Error parseando commits:[/bold red]\n{e}")
    except ValueError as e:
        console.print(f"[bold red]❌ Configuración incompleta:[/bold red]\n{e}")
    except RuntimeError as e:
        console.print(f"[bold red]❌ Error generando el reporte con IA:[/bold red]\n{e}")
    except (KeyError, TypeError, AttributeError) as e:
        console.print(
            "[bold red]❌ La IA devolvió un reporte con un formato inesperado.[/bold red] "
            f"Intenta nuevamente. [dim]({e!r})[/dim]"
        )


def _resolve_company_name() -> str:
    """Empresa configurada; si no hay, la pide una vez y la guarda."""
    from config.config_impl import Config
    from config.prompt_config import ReportConfig

    configured = ReportConfig.company_name()
    if configured:
        return configured

    console.print(
        "[yellow]⚠️  No tienes configurado el nombre de la empresa.[/yellow]"
    )
    if not sys.stdin or not sys.stdin.isatty():
        console.print(
            "[dim]Usa 'kepler config --company \"Mi Empresa\"' para configurarlo.[/dim]\n"
        )
        return ReportConfig.DEFAULT_COMPANY_NAME

    name = typer.prompt(
        "¿Cuál es el nombre de tu empresa?",
        default=ReportConfig.DEFAULT_COMPANY_NAME,
    ).strip()
    if name and name != ReportConfig.DEFAULT_COMPANY_NAME:
        Config.set_report_value("company_name", name)
        console.print(
            "[green]Guardado. Puedes cambiarlo con 'kepler config --company'.[/green]\n"
        )
    return name or ReportConfig.DEFAULT_COMPANY_NAME



# ---------------------------------------------------------------------- correo


def _is_interactive() -> bool:
    return bool(sys.stdin) and sys.stdin.isatty()


def _prompt_recipients(label: str, default: str | None = None, required: bool = False) -> list[str]:
    """Pide direcciones separadas por coma hasta que sean válidas."""
    from service.email_service import parse_recipients

    while True:
        raw = typer.prompt(
            label,
            default=default if default else ("" if not required else None),
            show_default=bool(default),
        )
        try:
            recipients = parse_recipients(raw)
        except ValueError as exc:
            console.print(f"[red]{exc}[/red]")
            continue
        if required and not recipients:
            console.print("[red]Debes indicar al menos un destinatario.[/red]")
            continue
        return recipients


def _email_setup() -> bool:
    """Configura (de forma interactiva) la cuenta desde la que se envían los correos."""
    from config.config_impl import Config
    from config.prompt_config import ReportConfig
    from service.email_service import (
        SMTP_PRESETS, EmailError, detect_preset, is_valid_email, verify_login,
    )

    current = Config.get_email_settings() or {}
    console.print("\n[bold cyan]📧 Configuración del correo de envío[/bold cyan]\n")

    while True:
        address = typer.prompt(
            "Correo desde el que se enviarán los reportes",
            default=current.get("address") or None,
        ).strip()
        if is_valid_email(address):
            break
        console.print("[red]Ese correo no es válido.[/red]")

    name = typer.prompt(
        "Nombre que verán los destinatarios",
        default=current.get("name") or ReportConfig.employee_name() or "",
        show_default=True,
    ).strip()

    preset_key = detect_preset(address)
    settings = None
    if preset_key:
        preset = SMTP_PRESETS[preset_key]
        console.print(f"[dim]Servidor detectado: {preset['host']}:{preset['port']}[/dim]")
        if typer.confirm("¿Usar este servidor?", default=True):
            settings = {"address": address, "name": name, **preset}

    if settings is None:
        same_account = current.get("address", "").lower() == address.lower()
        host = typer.prompt(
            "Servidor SMTP (ej: smtp.miempresa.com)",
            default=(current.get("host") if same_account else None) or None,
        ).strip()
        port = typer.prompt(
            "Puerto",
            default=int(current.get("port", 587)) if same_account else 587,
            type=int,
        )
        security = typer.prompt(
            "Seguridad (starttls / ssl / none)",
            default="ssl" if port == 465 else "starttls",
            type=click.Choice(["starttls", "ssl", "none"]),
            show_choices=False,
        )
        username = typer.prompt(
            "Usuario SMTP", default=current.get("username") or address
        ).strip()
        settings = {
            "address": address, "name": name,
            "host": host, "port": port, "security": security,
        }
        if username.lower() != address.lower():
            settings["username"] = username

    if "gmail" in settings["host"]:
        console.print(
            "[yellow]Gmail necesita una 'Contraseña de aplicación' (16 letras), no tu contraseña normal.[/yellow]\n"
            "[dim]Créala en https://myaccount.google.com/apppasswords (requiere verificación en dos pasos).[/dim]"
        )
    password = typer.prompt(
        "Contraseña del correo (no se mostrará mientras escribes o pegas)",
        hide_input=True,
    ).strip()
    if "gmail" in settings["host"]:
        password = password.replace(" ", "")  # Google la muestra en grupos de 4

    with Progress(
        SpinnerColumn(style="cyan"),
        TextColumn("[bold cyan]Verificando conexión con el servidor de correo...[/bold cyan]"),
        transient=True,
        console=console,
    ) as progress:
        progress.add_task("smtp", total=None)
        try:
            verify_login(settings, password)
            error = None
        except EmailError as exc:
            error = exc

    if error:
        console.print(f"[bold red]❌ No se pudo verificar la cuenta:[/bold red] {error}")
        if not typer.confirm("¿Guardar la configuración de todas formas?", default=False):
            console.print("[dim]No se guardaron cambios.[/dim]")
            return False
    else:
        console.print("[bold green]✅ Conexión verificada (no se envió ningún correo).[/bold green]")

    try:
        Config.set_email_settings(settings, password)
    except (RuntimeError, ValueError) as exc:
        console.print(f"[bold red]No se pudo guardar:[/bold red] {exc}")
        return False
    console.print(
        "[bold green]Correo configurado.[/bold green] "
        "[dim]La contraseña se guardó en el almacenamiento seguro del sistema.[/dim]"
    )
    return True


def _open_email_template() -> None:
    """Crea (si no existe) la plantilla personalizada y la abre en el editor."""
    from service.email_service import default_template_text, user_template_path

    path = user_template_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(default_template_text(), encoding="utf-8")
        console.print(f"[bold green]Plantilla creada:[/bold green] {path}")
    else:
        console.print(f"[bold cyan]Tu plantilla de correo:[/bold cyan] {path}")
    console.print("[dim]Edítala y guarda; se usará en el próximo 'kepler send'. "
                  "Bórrala para volver a la predeterminada.[/dim]")
    try:
        if sys.platform == "win32":
            import os
            os.startfile(str(path))  # abre con el editor asociado a .md
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError:
        pass


MAX_REPORTS_LISTED = 6


def _list_reports(directory: Path) -> list[Path]:
    """Reportes de la carpeta, del periodo más reciente al más antiguo.

    Se ordena por el mes/año del nombre (reporte_MM_AAAA.docx), no por la
    fecha de modificación, que cambia si el archivo se abre y guarda en Word.
    """
    reports = [
        p for p in directory.glob("reporte_*.docx")
        if p.is_file() and not p.name.startswith("~$")  # ~$ = archivo temporal de Word
    ]

    def sort_key(path: Path):
        period = _report_period(path)
        year, month = (period[1], period[0]) if period else (0, 0)
        return (year, month, path.stat().st_mtime)

    return sorted(reports, key=sort_key, reverse=True)


def _default_report(reports: list[Path]) -> Path | None:
    """El último generado por Kepler; si no se conoce, el del periodo más reciente."""
    from config.config_impl import Config

    last = Config.get_last_report()
    if last:
        for report in reports:
            if report.resolve() == last.resolve():
                return report
    return reports[0] if reports else None


def _report_label(path: Path) -> str:
    from utils.date_util import month_name

    period = _report_period(path)
    return f"{month_name(period[0])} {period[1]}" if period else path.stem


def _choose_report(reports: list[Path], default: Path) -> Path:
    """Muestra los reportes disponibles y deja elegir uno por número."""
    from datetime import datetime
    from rich.table import Table
    from rich import box

    shown = reports[:MAX_REPORTS_LISTED]
    if default not in shown:
        shown = [default] + shown[: MAX_REPORTS_LISTED - 1]

    table = Table(box=box.SIMPLE, title="📄 Reportes disponibles", title_justify="left")
    table.add_column("#", style="bold cyan", justify="right")
    table.add_column("Periodo", style="bold")
    table.add_column("Archivo")
    table.add_column("Modificado", style="dim")
    table.add_column("")
    for index, report in enumerate(shown, start=1):
        modified = datetime.fromtimestamp(report.stat().st_mtime).strftime("%d/%m/%Y %H:%M")
        marker = "[green]← último generado[/green]" if report == default else ""
        table.add_row(str(index), _report_label(report), report.name, modified, marker)
    console.print(table)

    default_index = shown.index(default) + 1
    while True:
        choice = typer.prompt("¿Qué reporte quieres enviar?", default=default_index, type=int)
        if 1 <= choice <= len(shown):
            return shown[choice - 1]
        console.print(f"[red]Elige un número entre 1 y {len(shown)}.[/red]")


def _latest_report(directory: Path) -> Path | None:
    return _default_report(_list_reports(directory))


def _report_period(path: Path) -> tuple[int, int] | None:
    """(mes, año) a partir de un nombre como reporte_11_2026.docx."""
    import re

    match = re.fullmatch(r"reporte_(\d{1,2})_(\d{4})", path.stem)
    if match and 1 <= int(match.group(1)) <= 12:
        return int(match.group(1)), int(match.group(2))
    return None


def _parse_dropped_paths(raw: str) -> list[Path]:
    """Interpreta rutas escritas o arrastradas a la terminal.

    Soporta comillas, el prefijo "& '...'" que añade PowerShell al arrastrar,
    y varios archivos arrastrados a la vez.
    """
    import shlex

    text = raw.strip()
    if text.startswith("& "):
        text = text[2:].strip()

    def clean(token: str) -> Path:
        token = token.strip()
        if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'":
            token = token[1:-1]
        return Path(token).expanduser()

    whole = clean(text)
    if whole.is_file():
        return [whole]
    try:
        tokens = shlex.split(text, posix=False)
    except ValueError:
        tokens = [text]
    return [clean(t) for t in tokens if t.strip()]


def _format_size(size: int) -> str:
    return f"{size / 1024 / 1024:.1f} MB" if size >= 1024 * 1024 else f"{max(size / 1024, 1):.0f} KB"


def _add_attachment(attachments: list[Path], path: Path) -> str | None:
    """Añade un adjunto; devuelve un mensaje de error si no se pudo."""
    if not path.is_file():
        return f"No existe el archivo: {path}"
    resolved = path.resolve()
    if any(a.resolve() == resolved for a in attachments):
        return f"Ya está adjunto: {path.name}"
    attachments.append(path)
    return None


def _prompt_extra_attachments(attachments: list[Path]) -> None:
    console.print(
        "\n[bold]📎 Adjuntos:[/bold] "
        + ", ".join(a.name for a in attachments)
        + "\n[dim]Puedes añadir otros documentos (ej. una factura o recibo): "
        "arrastra el archivo a la terminal o escribe su ruta.[/dim]"
    )
    while True:
        raw = typer.prompt(
            "Otro documento (Enter para continuar)", default="", show_default=False
        )
        if not raw.strip():
            return
        for path in _parse_dropped_paths(raw):
            error = _add_attachment(attachments, path)
            if error:
                console.print(f"[red]{error}[/red]")
            else:
                console.print(
                    f"[green]✓ Añadido:[/green] {path.name} "
                    f"[dim]({_format_size(path.stat().st_size)})[/dim]"
                )


def _send_report_flow(
    to: list[str] | None = None,
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
    file: Path | None = None,
    subject: str | None = None,
    message: str | None = None,
    assume_yes: bool = False,
    attach: list[Path] | None = None,
) -> bool:
    from datetime import datetime
    from rich.panel import Panel
    from config.config_impl import Config
    from config.prompt_config import ReportConfig
    from service.email_service import (
        MAX_ATTACHMENTS_BYTES, EmailError, parse_recipients, render_email_template, send_email,
    )
    from utils.date_util import greeting_for, month_name

    # 1. Remitente
    settings = Config.get_email_settings()
    if not settings:
        console.print("[yellow]⚠️  Aún no has configurado el correo desde el que se envía.[/yellow]")
        if not _is_interactive() or not typer.confirm("¿Configurarlo ahora?", default=True):
            console.print("[dim]Usa 'kepler config --email-setup'.[/dim]")
            return False
        if not _email_setup():
            return False
        settings = Config.get_email_settings()
    password = Config.get_email_password()
    if not password:
        console.print(
            "[bold red]❌ No se encontró la contraseña del correo.[/bold red] "
            "Ejecuta 'kepler config --email-setup'."
        )
        return False

    # 2. Adjuntos: el reporte siempre va primero; luego los documentos extra
    if file:
        report = Path(file).expanduser()
    else:
        reports = _list_reports(Config.get_output_path())
        report = _default_report(reports)
        if len(reports) > 1 and not assume_yes and _is_interactive():
            report = _choose_report(reports, report)
    if report is None:
        console.print(
            f"[bold red]❌ No hay reportes en {Config.get_output_path()}.[/bold red] "
            "Genera uno con 'kepler generate' o indica uno con --file."
        )
        return False
    if not report.is_file():
        console.print(f"[bold red]❌ No existe el archivo:[/bold red] {report}")
        return False
    attachments = [report]
    for extra in attach or []:
        for path in _parse_dropped_paths(str(extra)):
            error = _add_attachment(attachments, path)
            if error and not error.startswith("Ya está"):
                console.print(f"[bold red]❌ {error}[/bold red]")
                return False

    # 3. Destinatarios
    try:
        to_list, cc_list, bcc_list = parse_recipients(to), parse_recipients(cc), parse_recipients(bcc)
    except ValueError as exc:
        console.print(f"[bold red]❌ {exc}[/bold red]")
        return False

    if not to_list:
        if not _is_interactive():
            console.print("[bold red]❌ Indica al menos un destinatario con --to.[/bold red]")
            return False
        last = Config.get_last_recipients()
        to_list = _prompt_recipients(
            "Para (separa varios con coma)",
            default=", ".join(last.get("to", [])) or None,
            required=True,
        )
        if not cc_list:
            cc_list = _prompt_recipients("CC (opcional, Enter para omitir)")
        if not bcc_list:
            bcc_list = _prompt_recipients("CCO (opcional, Enter para omitir)")

    # Evita duplicados entre campos (Para > CC > CCO)
    seen = {a.lower() for a in to_list}
    cc_list = [a for a in cc_list if a.lower() not in seen]
    seen |= {a.lower() for a in cc_list}
    bcc_list = [a for a in bcc_list if a.lower() not in seen]

    # Documentos adicionales (ej. factura o recibo)
    if not attach and not assume_yes and _is_interactive():
        _prompt_extra_attachments(attachments)

    total_size = sum(a.stat().st_size for a in attachments)
    if total_size > MAX_ATTACHMENTS_BYTES:
        console.print(
            f"[bold red]❌ Los adjuntos pesan {_format_size(total_size)}; "
            f"el máximo recomendado es {_format_size(MAX_ATTACHMENTS_BYTES)}.[/bold red]"
        )
        return False

    # 4. Asunto y mensaje desde la plantilla
    month, year = _report_period(report) or (datetime.now().month, datetime.now().year)
    sender_name = settings.get("name") or ReportConfig.employee_name() or ""
    template_subject, template_body = render_email_template(
        {
            "greeting": greeting_for(),
            "month": month_name(month).lower(),
            "month_title": month_name(month),
            "year": year,
            "sender_name": sender_name,
            "company_name": ReportConfig.company_name() or "",
            "attachments": "\n".join(f"- {a.name}" for a in attachments),
        }
    )
    subject = subject or template_subject or "Resumen de actividades"
    message = message.replace("\\n", "\n") if message else template_body

    # 5. Resumen y confirmación
    sender = f"{sender_name} <{settings['address']}>" if sender_name else settings["address"]
    attachment_lines = "\n".join(
        f"          • {a.name} [dim]({_format_size(a.stat().st_size)})[/dim]" for a in attachments
    ).lstrip()
    summary = (
        f"[bold]De:[/bold]      {sender}\n"
        f"[bold]Para:[/bold]    {', '.join(to_list)}\n"
        f"[bold]CC:[/bold]      {', '.join(cc_list) or '[dim]—[/dim]'}\n"
        f"[bold]CCO:[/bold]     {', '.join(bcc_list) or '[dim]—[/dim]'}\n"
        f"[bold]Asunto:[/bold]  {subject}\n"
        f"[bold]Adjuntos:[/bold] {attachment_lines}\n\n"
        f"{escape(message.strip())}"
    )
    console.print()
    console.print(Panel(summary, title="📧 Correo a enviar", border_style="cyan", expand=False))
    if not assume_yes:
        if not _is_interactive():
            console.print("[bold red]❌ Usa --yes para enviar sin confirmación.[/bold red]")
            return False
        if not typer.confirm("¿Enviar este correo?", default=True):
            console.print("[dim]Envío cancelado.[/dim]")
            return False

    # 6. Envío
    with Progress(
        SpinnerColumn(style="cyan"),
        TextColumn("[bold cyan]Enviando correo...[/bold cyan]"),
        transient=True,
        console=console,
    ) as progress:
        progress.add_task("send", total=None)
        try:
            refused = send_email(
                settings, password, to_list, cc_list, bcc_list, subject, message, attachments
            )
        except EmailError as exc:
            console.print(f"[bold red]❌ No se pudo enviar el correo:[/bold red] {exc}")
            return False

    total = len(to_list) + len(cc_list) + len(bcc_list)
    if refused:
        console.print(
            f"[yellow]⚠️  Enviado, pero el servidor rechazó: {', '.join(refused)}[/yellow]"
        )
    else:
        console.print(f"[bold green]✅ Correo enviado a {total} destinatario(s).[/bold green]")
    try:
        Config.set_last_recipients(to_list, cc_list, bcc_list)
    except OSError:
        pass
    return True


def _offer_send_after_generate(report_path: Path) -> None:
    from config.config_impl import Config

    if not _is_interactive():
        return
    if Config.get_email_settings() is None:
        console.print("[dim]💡 Configura 'kepler config --email-setup' para enviarlo por correo.[/dim]")
        return
    if typer.confirm("¿Deseas enviar el reporte por correo ahora?", default=False):
        _send_report_flow(file=report_path)


@app.command("send")
def send_report(
    to: Optional[List[str]] = typer.Option(
        None, "--to", "-t",
        help="Destinatario(s). Repite la opción o separa con coma.",
    ),
    cc: Optional[List[str]] = typer.Option(
        None, "--cc",
        help="Con copia (CC). Repite la opción o separa con coma.",
    ),
    bcc: Optional[List[str]] = typer.Option(
        None, "--bcc", "--cco",
        help="Con copia oculta (CCO). Repite la opción o separa con coma.",
    ),
    file: Optional[Path] = typer.Option(
        None, "--file", "-f",
        help="Reporte a adjuntar (por defecto: el último reporte generado).",
    ),
    attach: Optional[List[Path]] = typer.Option(
        None, "--attach", "-a",
        help="Documento adicional a adjuntar (ej. factura o recibo). Repite la opción para varios.",
    ),
    subject: Optional[str] = typer.Option(
        None, "--subject", "-s", help="Asunto del correo.",
    ),
    message: Optional[str] = typer.Option(
        None, "--message", "-m", help="Texto del correo (usa \\n para saltos de línea).",
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="Enviar sin pedir confirmación.",
    ),
):
    """
    Envía un reporte por correo (Para, CC y CCO).
    """
    ok = _send_report_flow(
        to=to if isinstance(to, list) else None,
        cc=cc if isinstance(cc, list) else None,
        bcc=bcc if isinstance(bcc, list) else None,
        file=file if isinstance(file, Path) else None,
        subject=subject if isinstance(subject, str) else None,
        message=message if isinstance(message, str) else None,
        assume_yes=yes if isinstance(yes, bool) else False,
        attach=attach if isinstance(attach, list) else None,
    )
    if not ok:
        raise typer.Exit(code=1)


@app.command("uninstall")
def uninstall_cli():
    """
    Desinstala el CLI de Kepler.
    """
    if not typer.confirm(f"¿Estás seguro de que deseas desinstalar {APP_NAME}? Se eliminarán las configuraciones guardadas."):
        raise typer.Exit()

    from cli.uninstall import handle_uninstall

    with Progress(
        SpinnerColumn(style="red"),
        TextColumn(f"[bold red]Eliminando configuraciones...[/bold red]"),
        transient=True,
        console=console,
    ) as progress:
        progress.add_task("uninstall", total=None)
        handle_uninstall() 

    uninstall_script = (
        f"import subprocess, sys;"
        f"r = subprocess.run("
        f"[sys.executable, '-m', 'pip', 'uninstall', '{APP_NAME}', '-y'],"
        f"capture_output=True, text=True);"
        f"print('✅ Kepler desinstalado correctamente.' if r.returncode == 0 else f'❌ Error: {{r.stderr}}')"
    )

    console.print(f"[yellow]⚡ Desinstalando {APP_NAME}...[/yellow]")
    console.print("[dim]Nota: El ejecutable se eliminará al cerrar esta terminal.[/dim]")

    platform = sys.platform

    if platform == "win32":
        subprocess.Popen(
            [sys.executable, "-c", uninstall_script],
            creationflags=subprocess.CREATE_NEW_CONSOLE,
            close_fds=True,
        )
    else:
        subprocess.Popen(
            [sys.executable, "-c", uninstall_script],
            start_new_session=True,
        )

    sys.exit(0)

@app.command("update")
def update_cli(
    check_only: bool = typer.Option(
        False, "--check", help="Solo comprobar si hay una versión nueva, sin instalar.",
    ),
    force: bool = typer.Option(
        False, "--force", help="Reinstalar la última versión aunque ya la tengas.",
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="Actualizar sin pedir confirmación.",
    ),
):
    """
    Busca e instala la última versión de Kepler publicada en GitHub.
    """
    from cli.updater import (
        UpdateCheckError, fetch_latest_release, format_date,
        get_installed_release, is_up_to_date, launch_update, parse_version,
    )
    from config.config_impl import CONFIG_DIR

    check_only = check_only if isinstance(check_only, bool) else False
    force = force if isinstance(force, bool) else False
    yes = yes if isinstance(yes, bool) else False

    with Progress(
        SpinnerColumn(style="blue"),
        TextColumn("[bold blue]Buscando actualizaciones en GitHub...[/bold blue]"),
        transient=True,
        console=console,
    ) as progress:
        progress.add_task("update", total=None)
        try:
            remote = fetch_latest_release()
            error = None
        except UpdateCheckError as exc:
            error = exc
    installed = get_installed_release()

    if error:
        console.print(f"[bold red]❌ No se pudo comprobar la actualización:[/bold red] {error}")
        raise typer.Exit(code=1)

    installed_line = f"v{installed.version}"
    if installed.commit:
        installed_line += f" [dim]({installed.commit[:7]})[/dim]"
    installed_line += f", instalada el {format_date(installed.date)}"
    remote_line = (
        f"v{remote.version} [dim]({remote.commit[:7]})[/dim], "
        f"publicada el {format_date(remote.date)}"
    )

    if installed.editable:
        console.print(
            "[yellow]⚠️  Kepler está instalado en modo desarrollo[/yellow]"
            + (f" desde [cyan]{installed.source}[/cyan]" if installed.source else "")
            + ".\n[dim]Usa directamente el código de esa carpeta: para actualizarlo, "
            "haz 'git pull' allí.[/dim]"
        )
        console.print(f"  Última versión en GitHub: {remote_line}")
        if check_only:
            return
        if not typer.confirm(
            "¿Reemplazarlo por la versión publicada en GitHub?", default=False
        ):
            return
    elif is_up_to_date(installed, remote) and not force:
        console.print(
            f"[bold green]✅ Ya tienes la versión más reciente: v{installed.version}[/bold green]\n"
            f"  Publicada el {format_date(remote.date)} [dim]({remote.commit[:7]}: {escape(remote.message)})[/dim]\n"
            f"  Instalada el {format_date(installed.date)}"
        )
        return
    else:
        downgrade = parse_version(remote.version) < parse_version(installed.version)
        if is_up_to_date(installed, remote):
            title = "🔄 Reinstalando la versión actual"
        elif downgrade:
            title = "⚠️  La versión publicada en GitHub es ANTERIOR a la tuya"
        else:
            title = "🆕 Hay una actualización disponible"
        console.print(f"[bold cyan]{title}[/bold cyan]")
        console.print(f"  Tienes:     {installed_line}")
        console.print(f"  Disponible: {remote_line}")
        console.print(f"  [dim]Último cambio: {escape(remote.message)}[/dim]")
        if check_only:
            if not downgrade:
                console.print("[dim]Ejecuta 'kepler update' para instalarla.[/dim]")
            return
        if downgrade and not force:
            if not typer.confirm("¿Instalar igualmente la versión anterior?", default=False):
                return
        elif not yes and sys.stdin and sys.stdin.isatty():
            if not typer.confirm("¿Actualizar ahora?", default=True):
                return

    log_path = launch_update(remote, CONFIG_DIR)
    if sys.platform == "win32":
        console.print(
            "[yellow]⚡ Kepler se cerrará y la actualización continuará en una ventana nueva.[/yellow]\n"
            "[dim]Cuando termine, vuelve a abrir Kepler. "
            f"Si algo falla, el detalle queda en {log_path}[/dim]"
        )
        sys.exit(0)


@app.command("config")
def configure_cli(
    set_key: bool = typer.Option(
        False,
        "--set-key",
        help="Guardar la API key de Gemini en el almacenamiento seguro del sistema.",
    ),
    clear_key: bool = typer.Option(
        False,
        "--clear-key",
        help="Eliminar la API key guardada en el almacenamiento seguro del sistema.",
    ),
    model: Optional[str] = typer.Option(
        None,
        "--model",
        help="Actualizar el modelo de Gemini que usa Kepler.",
    ),
    output_path: Optional[Path] = typer.Option(
        None,
        "--output-path",
        help="Actualizar la carpeta donde se guardan los reportes.",
    ),
    company: Optional[str] = typer.Option(
        None,
        "--company",
        help="Nombre de la empresa que aparece en los reportes (\"\" para borrarlo).",
    ),
    employee: Optional[str] = typer.Option(
        None,
        "--employee",
        help="Tu nombre como colaborador en los reportes (\"\" para borrarlo).",
    ),
    reset_permissions: bool = typer.Option(
        False,
        "--reset-permissions",
        help="Revocar el permiso guardado para ejecutar comandos del sistema (dir, cd, tree...).",
    ),
    email_setup: bool = typer.Option(
        False,
        "--email-setup",
        help="Configurar el correo desde el que se envían los reportes.",
    ),
    email_clear: bool = typer.Option(
        False,
        "--email-clear",
        help="Eliminar el correo configurado y su contraseña.",
    ),
    email_template: bool = typer.Option(
        False,
        "--email-template",
        help="Crear/abrir tu plantilla de correo personalizada (~/.kepler/email_template.md).",
    ),
):
    """
    Muestra y actualiza la configuracion segura del CLI.
    """
    from config.config_impl import Config

    set_key = set_key if isinstance(set_key, bool) else False
    clear_key = clear_key if isinstance(clear_key, bool) else False
    model = model if isinstance(model, str) else None
    output_path = output_path if isinstance(output_path, Path) else None
    company = company if isinstance(company, str) else None
    employee = employee if isinstance(employee, str) else None
    reset_permissions = reset_permissions if isinstance(reset_permissions, bool) else False
    email_setup = email_setup if isinstance(email_setup, bool) else False
    email_clear = email_clear if isinstance(email_clear, bool) else False
    email_template = email_template if isinstance(email_template, bool) else False

    should_prompt_for_key = set_key

    if email_template:
        _open_email_template()

    if email_clear:
        Config.clear_email_settings()
        console.print("[bold yellow]Correo de envío eliminado.[/bold yellow]")

    if email_setup:
        _email_setup()

    if reset_permissions:
        Config.set_filesystem_permission(False)
        # Si se ejecuta desde el menu interactivo, revoca tambien el permiso en memoria
        welcome = sys.modules.get("cli.welcome")
        if welcome is not None:
            welcome.permissions_granted = False
        console.print(
            "[bold yellow]Permiso de comandos del sistema revocado. "
            "Se pedirá de nuevo la próxima vez.[/bold yellow]"
        )

    if company is not None:
        Config.set_report_value("company_name", company)
        console.print(
            f"[bold green]Empresa actualizada:[/bold green] "
            f"{Config.get_report_value('company_name') or '(sin configurar)'}"
        )

    if employee is not None:
        Config.set_report_value("employee_name", employee)
        console.print(
            f"[bold green]Colaborador actualizado:[/bold green] "
            f"{Config.get_report_value('employee_name') or '(sin configurar)'}"
        )

    if clear_key:
        Config.delete_api_key()
        console.print(
            "[bold yellow]API key eliminada del almacenamiento seguro del sistema.[/bold yellow]"
        )

    if model:
        Config.set_model(model.strip())
        console.print(
            f"[bold green]Modelo actualizado:[/bold green] {Config.get_model_name()}"
        )

    if output_path:
        Config.set_output_path(str(output_path))
        console.print(
            f"[bold green]Ruta de reportes actualizada:[/bold green] {Config.get_output_path()}"
        )

    changed = (
        any([
            set_key, clear_key, model, output_path, reset_permissions,
            email_setup, email_clear, email_template,
        ])
        or company is not None
        or employee is not None
    )
    if not changed and not Config.has_api_key():
        should_prompt_for_key = typer.confirm(
            "No hay API key configurada. Deseas guardarla ahora?",
            default=True,
        )

    if should_prompt_for_key:
        api_key = typer.prompt(
            "Pega tu API key de Gemini",
            # hide_input=True,
        ).strip()
        try:
            Config.set_api_key(api_key)
        except (RuntimeError, ValueError) as exc:
            console.print(f"[bold red]No se pudo guardar la API key:[/bold red] {exc}")
            raise typer.Exit(code=1)

        console.print(
            "[bold green]API key guardada de forma segura en el sistema.[/bold green]"
        )

    data = Config.all()
    source_labels = {
        "system": "almacenamiento seguro del sistema",
        "env": "variable de entorno (.env)",
        None: "sin configurar",
    }

    console.print("\n[bold cyan]Configuracion actual:[/bold cyan]")
    console.print(f"  API Key configurada: {'Si' if data['has_api_key'] else 'No'}")
    console.print(
        f"  Origen API Key: {source_labels.get(data.get('api_key_source'), 'desconocido')}"
    )
    console.print(f"  Modelo IA: {Config.get_model_name()}")
    console.print(f"  Ruta reportes: {Config.get_output_path()}")
    console.print(f"  Cache commits: {Config.get_commits_cache_path()}")
    console.print(
        f"  Empresa: {Config.get_report_value('company_name') or '[yellow]sin configurar[/yellow]'}"
    )
    console.print(
        f"  Colaborador: {Config.get_report_value('employee_name') or '[dim]autor de git[/dim]'}"
    )
    console.print(
        f"  Permiso comandos del sistema: "
        f"{'Concedido' if Config.has_filesystem_permission() else 'No concedido'}"
    )
    email_settings = Config.get_email_settings()
    if email_settings:
        sender = email_settings["address"]
        if email_settings.get("name"):
            sender = f"{email_settings['name']} <{sender}>"
        console.print(
            f"  Correo de envío: {sender} "
            f"[dim]({email_settings['host']}:{email_settings['port']})[/dim]"
        )
    else:
        console.print("  Correo de envío: [dim]sin configurar[/dim]")
    from service.email_service import active_template_path

    template_path = active_template_path()
    console.print(
        f"  Plantilla de correo: {template_path or '[dim]predeterminada[/dim]'}"
    )
    prompt_override = Config.get_prompt_override_path()
    if prompt_override.exists():
        console.print(f"  Prompt personalizado: {prompt_override}")
    console.print("  Tip: usa 'kepler config --set-key' para guardar tu token de Gemini.")
    console.print("  Tip: usa 'kepler config --company \"Mi Empresa\" --employee \"Tu Nombre\"' para el encabezado.")
    console.print("  Tip: usa 'kepler config --email-setup' para enviar reportes por correo con 'kepler send'.")
    console.print("  Tip: usa 'kepler config --output-path <ruta>' para cambiar la carpeta de reportes.\n")


@app.command("version")
def show_version():
    """
    Muestra la versión de la herramienta.
    """
    console.print(f"\n[bold cyan]{APP_NAME}[/bold cyan] v{VERSION}")
    console.print(f"{APP_DESCRIPTION}\n")


@app.command("help")
def show_help(
    command: Optional[str] = typer.Argument(
        None,
        help="Comando específico para mostrar su ayuda (ej: 'generate')",
    )
):
    """
    Muestra ayuda detallada de los comandos.
    """
    from cli.welcome import show_cli_help

    show_cli_help()


if __name__ == "__main__":
    app()
