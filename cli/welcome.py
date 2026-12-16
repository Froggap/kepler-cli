from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.prompt import Prompt
from rich import box
import shlex
import subprocess
from pathlib import Path

import click
from prompt_toolkit import PromptSession
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from prompt_toolkit.history import FileHistory, History, InMemoryHistory
import sys
from cli.app_info import VERSION

console = Console()
permissions_granted = False
current_directory = Path.home()
ALLOWED_COMMANDS = {"dir", "ls", "cd", "tree", "type", "echo", "cls", "clear", "pwd"}


def _format_prompt_path(path: Path) -> str:
    """Formatea la ruta para mostrarla de forma compacta en el prompt."""
    try:
        home = Path.home().resolve()
        resolved = path.resolve()
        relative = resolved.relative_to(home)
        return "~" if str(relative) == "." else f"~\\{relative}"
    except ValueError:
        return str(path)


def _build_cli_prompt() -> str:
    """Construye el prompt interactivo del CLI."""
    return f"[Kepler] {_format_prompt_path(current_directory)} $ "


def show_banner():
    """Muestra el banner de bienvenida."""
    banner = f"""
    ╔═══════════════════════════════════════════════════════════╗
    ║                                                           ║
    ║   ██╗  ██╗███████╗██████╗ ██╗     ███████╗██████╗        ║
    ║   ██║ ██╔╝██╔════╝██╔══██╗██║     ██╔════╝██╔══██╗       ║
    ║   █████╔╝ █████╗  ██████╔╝██║     █████╗  ██████╔╝       ║
    ║   ██╔═██╗ ██╔══╝  ██╔═══╝ ██║     ██╔══╝  ██╔══██╗       ║
    ║   ██║  ██╗███████╗██║     ███████╗███████╗██║  ██║       ║
    ║   ╚═╝  ╚═╝╚══════╝╚═╝     ╚══════╝╚══════╝╚═╝  ╚═╝       ║
    ║                                                           ║
    ║          Generador de Reportes Mensuales con IA          ║
    ║                      v{VERSION}                               ║
    ╚═══════════════════════════════════════════════════════════╝
    """
    console.print(banner, style="bold cyan")
    console.print(
        "\n[dim]Transform your Git commits into professional monthly reports[/dim]\n"
    )


def show_commands_table():
    """Muestra tabla de comandos disponibles."""
    table = Table(
        title="📋 Comandos Disponibles",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold magenta",
        title_style="bold cyan",
    )

    table.add_column("Comando", style="green", width=15)
    table.add_column("Descripción", style="white", width=50)
    table.add_column("Ejemplo", style="yellow", width=35)

    table.add_row(
        "generate",
        "Genera un reporte mensual de actividades en Word",
        "generate",
    )
    table.add_row(
        "send",
        "Envía el último reporte por correo (Para, CC, CCO)",
        "send --to jefe@empresa.com",
    )
    table.add_row(
        "config",
        "Muestra y actualiza la configuración (empresa, API key...)",
        'config --company "Mi Empresa"',
    )
    table.add_row("version", "Muestra la versión de la herramienta", "version")
    table.add_row(
        "uninstall",
        "Desinstala completamente Kepler de tu sistema",
        "uninstall",
    )
    table.add_row("update", "Busca y descarga la última versión de Kepler", "update")
    table.add_row(
        "help", "Muestra ayuda detallada de un comando", "help"
    )

    console.print(table)


def show_cli_help():
    """Muestra ayuda general desde el menu interactivo."""
    cli_table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    cli_table.add_column("Comando", style="bold green", width=12)
    cli_table.add_column("Descripción", style="white")

    cli_table.add_row(
        "generate",
        "Genera el reporte mensual en Word.\n"
        "[dim]Opciones:[/dim]\n"
        "  [yellow]--branch, -b[/yellow]   Rama específica a analizar\n"
        "  [yellow]--days, -d[/yellow]     Días hacia atrás a analizar [dim](default: 7)[/dim]\n"
        "  [yellow]--author, -a[/yellow]   Filtrar commits por autor\n"
        "  [yellow]--since, -s[/yellow]    Fecha inicio [dim](YYYY-MM-DD)[/dim]\n"
        "  [yellow]--until, -u[/yellow]    Fecha fin [dim](YYYY-MM-DD)[/dim]\n"
        "  [yellow]--company, -c[/yellow]  Empresa solo para este reporte\n"
        "  [yellow]--employee, -e[/yellow] Colaborador solo para este reporte\n"
        "  [yellow]--project, -p[/yellow]  Proyecto [dim](default: nombre del repo)[/dim]\n"
        "  [yellow]--detailed[/yellow]     Incluir análisis detallado con IA (Más adelante)\n"
        "  [yellow]--remote[/yellow]       Obtener commits desde remoto (Más adelante)"
    )
    cli_table.add_row(
        "send",
        "Envía un reporte por correo. Sin opciones, pregunta los destinatarios.\n"
        "[dim]Opciones:[/dim]\n"
        "  [yellow]--to, -t[/yellow]       Destinatario(s), separados por coma\n"
        "  [yellow]--cc[/yellow]           Con copia\n"
        "  [yellow]--bcc, --cco[/yellow]   Con copia oculta\n"
        "  [yellow]--file, -f[/yellow]     Reporte [dim](default: último reporte)[/dim]\n"
        "  [yellow]--attach, -a[/yellow]   Documento extra (ej. factura o recibo)\n"
        "  [yellow]--subject, -s[/yellow]  Asunto\n"
        "  [yellow]--message, -m[/yellow]  Texto del correo\n"
        "  [yellow]--yes, -y[/yellow]      Enviar sin confirmar"
    )
    cli_table.add_row(
        "config",
        "Muestra y actualiza la configuración.\n"
        "[dim]Opciones:[/dim]\n"
        "  [yellow]--company[/yellow]      Nombre de la empresa en el reporte\n"
        "  [yellow]--employee[/yellow]     Tu nombre en el reporte\n"
        "  [yellow]--output-path[/yellow]  Carpeta donde se guardan los reportes\n"
        "  [yellow]--model[/yellow]        Modelo de Gemini\n"
        "  [yellow]--set-key[/yellow]      Guardar la API key\n"
        "  [yellow]--clear-key[/yellow]    Eliminar la API key\n"
        "  [yellow]--email-setup[/yellow]  Configurar el correo de envío\n"
        "  [yellow]--email-clear[/yellow]  Eliminar el correo de envío\n"
        "  [yellow]--email-template[/yellow] Editar la plantilla del correo\n"
        "  [yellow]--reset-permissions[/yellow] Volver a pedir permiso para dir/cd/tree"
    )
    cli_table.add_row("version",  "Muestra la versión de la herramienta.")
    cli_table.add_row(
        "update",
        "Busca e instala la última versión publicada en GitHub.\n"
        "  [yellow]--check[/yellow]        Solo comprobar, sin instalar\n"
        "  [yellow]--force[/yellow]        Reinstalar aunque ya la tengas"
    )
    cli_table.add_row("uninstall", "Desinstala Kepler y borra su configuración.")
    cli_table.add_row(
        "config ej.",
        "Usa [yellow]config --company \"Mi Empresa\" --employee \"Tu Nombre\"[/yellow] para el encabezado, "
        "[yellow]config --set-key[/yellow] para guardar tu token y "
        "[yellow]config --output-path <ruta>[/yellow] para cambiar donde se guardan los reportes.\n"
        "[dim]Los commits siempre se guardan en el cache de Kepler y se reemplazan en cada ejecucion.[/dim]"
    )
    cli_table.add_row("help",     "Muestra esta ayuda.")
    cli_table.add_row("exit",     "Sale del CLI.")

    sys_table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    sys_table.add_column("Comando", style="bold yellow", width=12)
    sys_table.add_column("Descripción", style="white")

    sys_table.add_row("cd <ruta>", "Navega a una carpeta.")
    sys_table.add_row("dir / ls",  "Lista archivos del directorio actual.")
    sys_table.add_row("tree",      "Muestra árbol de carpetas.")
    sys_table.add_row("pwd",       "Muestra la ruta actual.")
    sys_table.add_row("cls / clear","Limpia la pantalla.")

    console.print()
    console.print(Panel(
        cli_table,
        title="[bold cyan]⚡ Comandos Kepler[/bold cyan]",
        border_style="cyan",
        padding=(1, 2),
    ))
    console.print(Panel(
        sys_table,
        title="[bold yellow]🖥️  Comandos del sistema[/bold yellow]",
        border_style="yellow",
        padding=(1, 2),
    ))
    console.print(
        "[dim]  💡 Tip: Usa ↑/↓ para recorrer el historial de comandos (escribe el inicio "
        "de un comando para filtrar) y → para aceptar la sugerencia en gris.[/dim]\n"
        "[dim]  💡 Tip: Usa Ctrl+C dos veces para salir en cualquier momento.[/dim]\n"
    )


def request_permissions():
    """Solicita permisos al usuario para ejecutar comandos del sistema."""
    global permissions_granted
    from config.config_impl import Config

    if permissions_granted:
        return True
    if Config.has_filesystem_permission():
        permissions_granted = True
        return True
    console.print()
    console.print(
        Panel.fit(
            "[bold yellow]⚠️  Permiso de acceso al sistema[/bold yellow]\n\n"
            "Esta herramienta necesita ejecutar comandos en tu PC para:\n\n"
            "  [cyan]•[/cyan] Listar carpetas y archivos  ([green]dir[/green], [green]ls[/green], [green]tree[/green])\n"
            "  [cyan]•[/cyan] Navegar entre directorios   ([green]cd[/green])\n"
            "  [cyan]•[/cyan] Ver contenido de archivos   ([green]type[/green])\n\n"
            "[dim]Solo se ejecutarán comandos de lectura. No se modificará ningún archivo.[/dim]",
            border_style="yellow",
            title="🔒 Permisos requeridos",
        )
    )
    console.print()
    response = Prompt.ask(
        "[bold] ¿Deseas permitir el acceso a tu sistema de archivos? [/bold]",
        choices=["yes", "no"],
        default="no",
    )

    if response == "yes":
        permissions_granted = True
        console.print(
            "[bold green]✅ Permisos concedidos. Ya puedes navegar tu sistema.[/bold green]"
        )
        try:
            Config.set_filesystem_permission(True)
            console.print(
                "[dim]No se volverá a preguntar. Para revocarlo usa "
                "'kepler config --reset-permissions'.[/dim]"
            )
        except (OSError, ValueError):
            console.print(
                "[yellow]⚠️  No se pudo guardar el permiso; se pedirá de nuevo la próxima vez.[/yellow]"
            )
    else:
        console.print(
            "[bold red]❌ Permisos denegados. No podrás usar las funciones de navegación.[/bold red]"
        )
        sys.exit(0)
        
    console.print()
    return response


def is_safe_command(cmd: str) -> bool:
    """Verifica si un comando es seguro de ejecutar."""
    cmd = _normalize_user_command(cmd)
    if not cmd:
        return False
    base = cmd.strip().split()[0].lower().removesuffix(".exe")
    return base in ALLOWED_COMMANDS


def _normalize_user_command(cmd: str) -> str:
    """Elimina el prefijo del CLI cuando el usuario lo escribe dentro del prompt."""
    cmd = cmd.strip()
    if not cmd:
        return cmd

    parts = cmd.split(maxsplit=1)
    if parts[0].lower() == "kepler":
        return parts[1].strip() if len(parts) > 1 else ""

    return cmd


def execute_terminal_command(cmd: str):
    """Ejecuta un comando del sistema de forma segura."""
    global current_directory
    cmd = _normalize_user_command(cmd)
    if not cmd:
        return

    parts = cmd.split(maxsplit=1)
    base_cmd = parts[0].lower()
    if base_cmd in ["config", "version", "help", "generate", "send", "uninstall", "update"]:
        handle_menu_choice(base_cmd, _split_args(cmd)[1:])
        return

    if not request_permissions():
        console.print("[yellow]Comando cancelado. Sin permisos del sistema.[/yellow]")
        return
    if not is_safe_command(cmd):
        console.print(
            f"[bold red]⛔ Comando no permitido:[/bold red] [yellow]{base_cmd}[/yellow]\n"
            f"[dim]Comandos disponibles: {', '.join(sorted(ALLOWED_COMMANDS))}[/dim]"
        )
        return

    if base_cmd == "cd":
        if len(parts) < 2 or parts[1].strip() in ("~", ""):
            current_directory = Path.home()
            console.print(f"[cyan]📂 {current_directory}[/cyan]")
            return

        destino = parts[1].strip().strip('"')

        if destino == "..":
            new = current_directory.parent
        elif Path(destino).is_absolute():
            new = Path(destino)
        else:
            new = current_directory / destino

        new = new.resolve()

        if not new.exists():
            console.print(f"[bold red]❌ La ruta no existe:[/bold red] {new}")
        elif not new.is_dir():
            console.print(f"[bold red]❌ No es una carpeta:[/bold red] {new}")
        else:
            current_directory = new
            console.print(f"[cyan]📂 {current_directory}[/cyan]")
            result = subprocess.run(
                "dir",
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=str(current_directory),
            )
            output = result.stdout.decode("latin-1", errors="replace")
            console.print(f"[dim]{output}[/dim]")
        return

    if base_cmd == "pwd":
        console.print(f"[cyan]📂 {current_directory}[/cyan]")
        return
    if base_cmd in ("cls", "clear"):
        console.clear()
        return

    command = cmd
    if base_cmd == "ls" and sys.platform == "win32":
        command = "dir " + (parts[1] if len(parts) > 1 else "")
    try:
        result = subprocess.run(
            command,
            shell=True,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(current_directory),
        )
        salida = result.stdout.decode("latin-1", errors="replace")
        console.print(f"[dim]{salida}[/dim]")

    except subprocess.CalledProcessError as e:
        error = e.stderr.decode("latin-1", errors="replace")
        console.print(f"[bold red]❌ Error:[/bold red]\n{error}")


def _split_args(cmd: str) -> list[str]:
    """Separa argumentos respetando comillas ("Mi Empresa") y rutas de Windows."""
    try:
        tokens = shlex.split(cmd, posix=False)
    except ValueError:
        tokens = cmd.split()
    return [
        t[1:-1] if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'" else t
        for t in tokens
    ]


def handle_menu_choice(choice: str, extra_args: list | None = None):
    """Maneja la elección del usuario sin cerrar el menú interactivo ante errores."""
    extra_args = extra_args or []
    console.print(f"\n[bold cyan]Ejecutando comando: {choice}[/bold cyan]\n")
    try:
        _run_menu_choice(choice, extra_args)
    except click.exceptions.Abort:
        console.print("[dim]Operación cancelada.[/dim]")
    except click.exceptions.Exit:
        pass
    except click.exceptions.ClickException as exc:
        exc.show()
        console.print(f"[dim]Escribe 'help' para ver las opciones de '{choice}'.[/dim]")


def _run_menu_choice(choice: str, extra_args: list):
    from cli.commands import app

    if choice == "config":
        app(
            prog_name="kepler",
            args=["config"] + extra_args,
            standalone_mode=False,
        )
    elif choice == "version":
        app(prog_name="kepler", args=["version"], standalone_mode=False)
    elif choice == "help":
        show_cli_help()
    elif choice == "uninstall":
        app(prog_name="kepler", args=["uninstall"], standalone_mode=False)    
    elif choice == "update":
        app(prog_name="kepler", args=["update"] + extra_args, standalone_mode=False)
    elif choice == "send":
        app(prog_name="kepler", args=["send"] + extra_args, standalone_mode=False)
    elif choice == "generate":
        app(
            prog_name="kepler",
            args=["generate", "--working-dir", str(current_directory)] + extra_args,
            standalone_mode=False,
        )


HISTORY_MAX_ENTRIES = 500


class _CommandHistory(FileHistory):
    """Historial persistente que ignora líneas vacías y repeticiones seguidas."""

    def append_string(self, string: str) -> None:
        string = string.strip()
        if not string:
            return
        previous = self.get_strings()
        if previous and previous[-1] == string:
            return
        super().append_string(string)


def _trim_history_file(path: Path, max_entries: int = HISTORY_MAX_ENTRIES) -> None:
    """Mantiene solo las últimas entradas para que el archivo no crezca sin límite."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    except (OSError, UnicodeDecodeError):
        return
    # Cada entrada de FileHistory empieza con una línea "# <fecha>"
    starts = [i for i, line in enumerate(lines) if line.startswith("# ")]
    if len(starts) <= max_entries:
        return
    try:
        path.write_text("".join(lines[starts[-max_entries]:]), encoding="utf-8")
    except OSError:
        pass


def _build_prompt_session() -> PromptSession:
    """Sesión interactiva con historial (flechas ↑/↓) que se conserva entre ejecuciones."""
    from config.config_impl import CONFIG_DIR

    history: History
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        history_file = CONFIG_DIR / "history"
        _trim_history_file(history_file)
        history = _CommandHistory(str(history_file))
    except OSError:
        history = InMemoryHistory()

    return PromptSession(
        history=history,
        # Con texto escrito, ↑/↓ solo recorren comandos que empiezan igual
        enable_history_search=True,
        # Sugerencia en gris desde el historial; se acepta con → o End
        auto_suggest=AutoSuggestFromHistory(),
    )


def show_welcome_menu():
    """Muestra el menú de bienvenida completo."""
    console.clear()

    # Banner
    show_banner()

    # Tabla de comandos
    show_commands_table()
    console.print()

    console.print()

    session = _build_prompt_session()
    _ctrl_c_count = 0
    while True:
        console.print()

        from config.config_impl import Config

        if not Config.has_api_key():
            console.print(
                "[bold red]⚠️  API Key no configurada. Por favor, configura tu API Key para usar la herramienta.[/bold red]"
            )
            try:
                command = Prompt.ask(
                "¿Quieres configurar tu API Key ahora?",
                choices=["config", "version", "help", "generate"],
                default="config",)
            except KeyboardInterrupt:
                console.print("\n[dim]Usa 'exit' o cierra la terminal para salir.[/dim]")
                continue

        else:
            try:
                command = session.prompt(_build_cli_prompt())
                _ctrl_c_count = 0
            except KeyboardInterrupt:
                _ctrl_c_count += 1
                if _ctrl_c_count >= 2:
                    console.print("\n[bold cyan]👋 ¡Hasta luego![/bold cyan]")
                    break
                console.print("\n[dim]Presiona Ctrl+C de nuevo para salir.[/dim]")
                continue
            except EOFError:
                console.print("\n[bold cyan]👋 ¡Hasta luego![/bold cyan]")
                break
        if command.strip().lower() in ("exit", "quit", "q"):
            console.print("\n[bold cyan]👋 ¡Hasta luego![/bold cyan]")
            break
        execute_terminal_command(command)
        console.print()


if __name__ == "__main__":
    show_welcome_menu()
