from config.config_impl import Config


class ReportConfig:
    """Valores por defecto del encabezado del reporte.

    El orden de prioridad para cada campo es:
    opcion del comando > ~/.kepler/config.json > variable de entorno (.env) > default.
    """

    DEFAULT_COMPANY_NAME = "Empresa"
    DEFAULT_EMPLOYEE_NAME = "Colaborador"
    DEFAULT_PROJECT_NAME = "Proyecto"

    @staticmethod
    def company_name() -> str | None:
        return Config.get_report_value("company_name")

    @staticmethod
    def employee_name() -> str | None:
        return Config.get_report_value("employee_name")

    @staticmethod
    def project_name() -> str | None:
        return Config.get_report_value("project_name")
