import logging
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime

from logger_config import setup_logging
from src.config import GlobalConfig

logger = logging.getLogger(__name__)


@dataclass
class Ediciones:
    """Almacena las métricas comunes de edición de las reglas del corrector.

    Attributes:
        inserciones: Número de notas nuevas que han sido añadidas a la transcripción.
        borrados: Número de notas eliminadas por completo de la transcripción.
        sustituciones: Número de notas de la transcripción que han sido modificadas o reemplazadas por otra versión.
        total: Número de ediciones totales sumando inserciones, borrados y sustituciones.
    """

    inserciones: int = 0
    borrados: int = 0
    sustituciones: int = 0

    @property
    def total(self) -> int:
        return self.inserciones + self.borrados + self.sustituciones


@dataclass
class EjecucionExperimental:
    """
    Almacena la configuración de entrada, las ediciones y las métricas asociadas a una ejecución."""

    comando: str | None = None
    config: GlobalConfig = field(default_factory=GlobalConfig)
    uuid: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    # Etapa 4. Corrector
    ediciones_corrector: dict[str, Ediciones] = field(default_factory=dict)
    # Etapa 5. Evaluador
    metricas_evaluacion: dict = field(default_factory=dict)
    # TODO. sustituir diccionario metricas_evaluacion por objeto MetricasEvaluación (metricas inicial, corregida y mejora)

    def __post_init__(self):
        setup_logging(self.uuid)
        self.time = datetime.now().astimezone().strftime("%H:%M:%S_(%Y-%m-%d)")
        logger.info("Iniciando ejecución experimental: %s", self.uuid)

    def obtener_datos_ejecucion(self) -> dict:
        """Estructura para guardar en JSON."""
        return {
            "id": self.uuid,
            "configuracion_corrector": asdict(self.config.corrector),  # TODO: revisar
            "ediciones": self.ediciones_corrector,
            "metricas": self.metricas_evaluacion,
        }

    def registrar_ediciones_regla(
        self, nombre_regla: str, ediciones: Ediciones
    ) -> None:
        self.ediciones_corrector[nombre_regla] = ediciones

    def resumen_correccion(self) -> str:
        if not self.ediciones_corrector:
            return "[RESUMEN CORRECCIÓN] No se registraron ediciones durante esta ejecución."

        totales = self.sumar_ediciones()
        resumen_corrector = [
            f"[RESUMEN CORRECCIÓN] total_ediciones={totales.total} | inserciones={totales.inserciones}, borrados={totales.borrados}, sustituciones={totales.sustituciones}"
        ]

        for nombre_regla, r in self.ediciones_corrector.items():
            resumen_regla = (
                f"  - {nombre_regla}: inserciones={r.inserciones}, "
                f"borrados={r.borrados}, sustituciones={r.sustituciones} | total={r.total}"
            )
            resumen_corrector.append(resumen_regla)

        return "\n".join(resumen_corrector)

    def sumar_ediciones(self) -> Ediciones:
        totales = Ediciones()
        ediciones = self.ediciones_corrector.values()
        for edicion in ediciones:
            totales.inserciones += edicion.inserciones
            totales.borrados += edicion.borrados
            totales.sustituciones += edicion.sustituciones

        return totales
