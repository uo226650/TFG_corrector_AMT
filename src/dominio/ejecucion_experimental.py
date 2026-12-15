import logging
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from logger_config import setup_logging
from src.config import GlobalConfig
from src.dominio.transcripción import Transcripción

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
class MetricasEvaluación:
    """Almacena las métricas de la evaluación de las transcripciones.

    Attributes:
        métricas_ts_inicial:
        métricas_ts_corregida:
        mejora:
    """

    métricas_ts_inicial: dict[str, float] = field(default_factory=dict)
    métricas_ts_corregida: dict[str, float] = field(default_factory=dict)
    mejora: dict[str, float] = field(default_factory=dict)


@dataclass
class ErroresAudioOmitido:
    audios_omitidos: list[tuple[Path, str]] = field(default_factory=list)

    def registrar_omision(self, ruta: Path, motivo: str) -> None:
        self.audios_omitidos.append([ruta, motivo])

    @property
    def total(self) -> int:
        return len(self.audios_omitidos)

    @property
    def tiene_errores(self) -> bool:
        return bool(self.audios_omitidos)


@dataclass
class ErroresNoReferencia:
    ts_sin_referencia: list[tuple[Path, str]] = field(default_factory=list)

    def registrar_omision(self, ruta: Path, motivo: str) -> None:
        self.ts_sin_referencia.append([ruta, motivo])

    @property
    def total(self) -> int:
        return len(self.ts_sin_referencia)

    @property
    def tiene_errores(self) -> bool:
        return bool(self.ts_sin_referencia)


@dataclass
class ArchivoProcesado:
    ruta_audio: Path  # TODO: generalizar
    ts_inicial_norm: Transcripción | None = None
    ts_corregida: Transcripción | None = None

    procesado: bool = False  # TODO: borrar

    # Etapa 4. Corrector
    ediciones_corrector: dict[str, Ediciones] = field(default_factory=dict)
    # Etapa 5. Evaluador
    metricas_evaluacion: dict[str, MetricasEvaluación] = field(
        default_factory=MetricasEvaluación
    )

    def __post_init__(self):
        self.nombre_archivo = self.ruta_audio.name

    def registrar_ediciones_regla(
        self, nombre_regla: str, ediciones: Ediciones
    ) -> None:
        self.ediciones_corrector[nombre_regla] = ediciones

    def sumar_ediciones(self) -> Ediciones:
        totales = Ediciones()
        ediciones = self.ediciones_corrector.values()
        for edicion in ediciones:
            totales.inserciones += edicion.inserciones
            totales.borrados += edicion.borrados
            totales.sustituciones += edicion.sustituciones

        return totales

    def registrar_métricas_audio(self, métricas: MetricasEvaluación) -> None:

        self.metricas_evaluacion = métricas


@dataclass
class EjecucionExperimental:
    """
    Almacena la configuración de entrada y las estadísticas asociadas a una ejecución."""

    comando: str | None = None
    config: GlobalConfig = field(default_factory=GlobalConfig)
    uuid: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    errores_audio: ErroresAudioOmitido = field(default_factory=ErroresAudioOmitido)
    errores_referencia: ErroresNoReferencia = field(default_factory=ErroresNoReferencia)
    archivos_procesados: list[ArchivoProcesado] = field(default_factory=list)

    def __post_init__(self):
        setup_logging(self.uuid)
        self.time = datetime.now().astimezone().strftime("%Y-%m-%d_%H:%M:%S")
        logger.info("Iniciando ejecución experimental: %s \n\n", self.uuid)

    # TODO: adaptar a ejecución por lotes. SIN USAR
    def obtener_datos_ejecucion(self) -> dict:
        """Estructura para guardar en JSON."""
        return {
            "id": self.uuid,
            "configuracion_corrector": asdict(self.config.corrector),  # TODO: revisar
            "ediciones": self.ediciones_corrector,
            "metricas": self.metricas_evaluacion,
        }

    def total_procesados(self) -> int:
        return len(self.archivos_procesados)
