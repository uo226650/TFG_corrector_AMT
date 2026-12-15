"""
Etapa 3. Conversor Simbólico
Transforma la salida de la herramienta AMT a un modelo común.
"""  # noqa: N999

import logging
from pathlib import Path

from src.dominio.ejecucion_experimental import ArchivoProcesado, EjecucionExperimental
from src.dominio.transcripción import TranscripcionVacíaError, Transcripción
from src.etapas.adaptador_amt import AdaptadorAMT

# Crea logger para el conversor simbólico
logger = logging.getLogger(__name__)


def convertir_formato(
    ts_inicial_ruta: Path,
    adaptador: AdaptadorAMT,
    ejecucion: EjecucionExperimental,
    audio: ArchivoProcesado,
) -> tuple[Transcripción, Path]:
    """
    Normaliza una transcripción bruta al formato interno:
        - Ordena eventos por onset, si dos eventos tienen el mismo onset ordena por pitch.
        - Reasigna identificadores secuenciales.
        - Exporta artefacto intermedio a csv para permitir el análisis y revisión manual.

    Args:
        ts_inicial: ruta de la transcripción (csv) bruta a procesar.
        adaptador: Nombre de la herramienta AMT que proporciona ts_inicial.
        ejecucion: configuración de entrada, ediciones y  métricas asociadas a esta ejecución.
        audio: ArchivoProcesado

    Returns:
        ts_normalizada: Transcripción normalizada al formato interno.
        ruta_ts_normalizada: ruta del archivo csv que almacena la transcripción inicial normalizada.

    Raises:
        TranscripcionVacíaError: si la transcripción bruta para normalizar es una secuencia vacía.
    """

    logger.info("[CONVERSOR] Conviertiendo tabla %s a formato interno", ts_inicial_ruta)
    # Normaliza a formato interno
    notas_inicial = adaptador.csv_a_notas(ts_inicial_ruta)

    if not notas_inicial:
        logger.error("[CONVERSOR] %s contiene 0 notas válidas", ts_inicial_ruta)
        raise TranscripcionVacíaError(
            f"La transcripción inicial `{ts_inicial_ruta.name}` no tiene eventos de nota."
        )

    # Ordena eventos
    notas_ordenadas = sorted(notas_inicial, key=lambda n: (n.onset, n.pitch))

    # Reasigna identificadores
    for idx, nota in enumerate(notas_ordenadas, start=1):
        nota.identificador = idx

    # Genera estructura interna
    ts_normalizada = Transcripción(
        notas=notas_ordenadas,
        ruta_origen=ts_inicial_ruta,
        nombre_archivo_audio=Path(audio.ruta_audio.name).stem,
    )
    audio.ts_inicial_norm = ts_normalizada

    # Directorio para guardar la salida
    ts_dirname = (
        ejecucion.config.ruta_base_experimentos
        / ejecucion.uuid
        / ejecucion.config.ruta_ts_normalizada
    )
    ts_dirname.mkdir(parents=True, exist_ok=True)
    ts_normalizada_ruta = (
        ts_dirname
        / f"{ts_normalizada.nombre_archivo_audio}_normalizada.csv"  # TODO: variable global extensión archivo
    )

    # Exporta a csv
    columnas = ts_normalizada.exportar_a_csv(ts_normalizada_ruta)

    # Registra datos de la etapa
    logger.info(
        "[CONVERSOR] Exportación completada -> %s\n"
        " - Notas totales: %s \n"
        " - Atributos por nota: %s\n"
        " - Rango temporal: %.2fs - %.2fs (longitud: %.2fs)| Duración sonora: %.2fs\n"
        " - Rango de pitch: %s - %s MIDI\n",
        ts_normalizada_ruta,
        ts_normalizada.num_notas,
        ", ".join(columnas),
        ts_normalizada.inicio,
        ts_normalizada.fin,
        ts_normalizada.duración_toma,
        ts_normalizada.duración_sonora,
        ts_normalizada.pitch_min,
        ts_normalizada.pitch_max,
    )
    return ts_normalizada, ts_normalizada_ruta
