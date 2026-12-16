
from datetime import datetime, timedelta
from typing import Optional, Tuple


MONTHS_ES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"
]


def month_name(month: int) -> str:
    """Nombre del mes en español con mayúscula inicial (1 -> 'Enero')."""
    return MONTHS_ES[month - 1]


def _format_period(month: int, year: int) -> str:
    return f"{month_name(month)} del {year}"


def greeting_for(now: Optional[datetime] = None) -> str:
    """Saludo según la hora: buenos días / buenas tardes / buenas noches."""
    hour = (now or datetime.now()).hour
    if 5 <= hour < 12:
        return "buenos días"
    if 12 <= hour < 19:
        return "buenas tardes"
    return "buenas noches"

def parse_date(date_string):
    """Convierte una cadena de fecha en un objeto datetime."""
    try:
        return datetime.strptime(date_string, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Formato de fecha inválido. Usa YYYY-MM-DD.")

def resolve_period(
        since:Optional[str] = None,
        until:Optional[str] = None,
        days:Optional[int] = None
    )-> Tuple[int, int]:
    """Determina el período de tiempo a partir de las opciones proporcionadas."""
    if since:
        dt = datetime.strptime(since, "%Y-%m-%d")
        return dt.month, dt.year

    if until:
        dt = datetime.strptime(until, "%Y-%m-%d")
        return dt.month, dt.year
    
    dt = datetime.now() - timedelta(days=days)
    return dt.month, dt.year
