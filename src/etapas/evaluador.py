import json
import logging
from pathlib import Path

import mir_eval
import pandas as pd
from pandas.errors import EmptyDataError, ParserError

from src.dominio.ejecucion_experimental import (
    ArchivoProcesado,
    EjecucionExperimental,
    MetricasEvaluación,
)

"""
Etapa 5. Evaluador.
Calcula métricas.
Compara la transcripción inicial con una referencia manual.
Compara la transcripción corregida con una referencia manual.
Calcula la variación en las métricas de la transcripción inicial a la corregida.
"""

"""
Colin Raffel, Brian McFee, Eric J. Humphrey, Justin Salamon, Oriol Nieto, Dawen Liang, and Daniel P. W. Ellis, "mir_eval: A Transparent Implementation of Common MIR Metrics", Proceedings of the 15th International Conference on Music Information Retrieval, 2014.
"""

# Crea logger para el módulo evaluador
logger = logging.getLogger(__name__)

# Evaluación: Criterio por defecto adoptado por mir_eval excepto tolerancia de onset
ONSET_TOL_EVAL = 0.1  # (100ms) Relajación por la dificultad de etiquetar onsets vocales (mir_eval adopta 50ms de onset_tol)
PITCH_TOL_EVAL = 50.0
OFFSET_RATIO_EVAL = 0.2
OFFSET_MIN_TOL_EVAL = 0.05
STRICT_EVAL = False

# Formato común interno
COLUMNAS_FORMATO_COMUN = {"onset", "offset", "pitch"}


class EvaluadorError(Exception):
    """Excepción base para cualquier error ocurrido en el módulo evaluador."""


class ArchivoNoEncontradoError(EvaluadorError):
    """El archivo a evaluar no existe o no es un fichero válido."""


class FormatoNoSoportadoError(EvaluadorError):
    """El archivo no tiene extensión .csv , está vacío o está corrupto."""


class EsquemaInvalidoError(EvaluadorError):
    """El CSV no cumple con las columnas del formato común interno."""


def evaluar_transcripciones(
    ruta_ts_normalizada: Path,
    ruta_ts_corregida: Path,
    ruta_refmanual: Path,
    ejecucion: EjecucionExperimental,
    audio: ArchivoProcesado,
):
    """Compara transcripción inicial y corregida contra la referencia manual y guarda resultados."""

    logger.info("[EVALUADOR] Cargando referencia manual (%s)", ruta_refmanual)

    refmanual = cargar_y_validar_csv(ruta_refmanual)
    ts_inicial = cargar_y_validar_csv(ruta_ts_normalizada)
    ts_corregida = cargar_y_validar_csv(ruta_ts_corregida)

    resultado_inicial = calcular_métricas(
        refmanual, ts_inicial, ruta_refmanual, ruta_ts_normalizada
    )

    resultado_corregida = calcular_métricas(
        refmanual, ts_corregida, ruta_refmanual, ruta_ts_corregida
    )

    variación = _calcular_variación(resultado_inicial, resultado_corregida)
    logger.info(
        "[EVALUADOR] Comparativa (corregida vs inicial): %s \n\n",
        _formatear_dict_variación(variación),
    )

    nombre_archivo_audio = (
        audio.ruta_audio.stem if audio.ruta_audio else "sin audio"
    )  # TODO: Revisar

    _exportar_y_almacenar_resultados(
        resultado_inicial,
        resultado_corregida,
        variación,
        ejecucion,
        ruta_ts_normalizada,
        ruta_ts_corregida,
        ruta_refmanual,
        nombre_archivo_audio,
        audio,
    )

    return {"inicial": resultado_inicial, "corregida": resultado_corregida}


def calcular_métricas(
    datos_referencia: pd.DataFrame,
    datos_transcripción: pd.DataFrame,
    ruta_refmanual: Path,
    ruta_transcripción: Path,
) -> dict[str, float]:
    """Llama a la función mir_eval.transcription.evaluate

    Devuelve:
    'Precision','Recall', 'F-measure', 'Average_Overlap_Ratio',
    'Precision_no_offset', 'Recall_no_offset', 'F-measure_no_offset','Average_Overlap_Ratio_no_offset',
    'Onset_Precision', 'Onset_Recall', 'Onset_F-measure',
    'Offset_Precision', 'Offset_Recall', 'Offset_F-measure'
    """

    logger.info(
        "[EVALUADOR] Evaluando transcripción (%s) frente a referencia (%s)",
        ruta_transcripción,
        ruta_refmanual,
    )

    # mir_eval espera arrays de numpy
    # necesita los tiempos (instante de inicio, instante de finalización) y los pitch (frecuencia Hz)
    """
    Notes should be provided in the form of an interval array and a pitch array.
    The interval array contains two columns, one for note onsets and the second
    for note offsets (each row represents a single note). The pitch array contains
    one column with the corresponding note pitch values (one value per note),
    represented by their fundamental frequency (f0) in Hertz."""

    est_intervals = datos_transcripción[["onset", "offset"]].to_numpy(dtype=float)
    est_pitches_MIDI = datos_transcripción["pitch"].to_numpy(dtype=float)

    ref_intervals = datos_referencia[["onset", "offset"]].to_numpy(dtype=float)
    ref_pitches_MIDI = datos_referencia["pitch"].to_numpy(dtype=float)

    ref_pitches_hz = mir_eval.util.midi_to_hz(ref_pitches_MIDI)
    est_pitches_hz = mir_eval.util.midi_to_hz(est_pitches_MIDI)

    kwargs = {
        "onset_tolerance": ONSET_TOL_EVAL,
        "pitch_tolerance": PITCH_TOL_EVAL,
        "offset_ratio": OFFSET_RATIO_EVAL,
        "offset_min_tolerance": OFFSET_MIN_TOL_EVAL,
        "strict": STRICT_EVAL,
    }

    # Calcula métricas a nivel de nota (note-level)
    # La función transcription.evaluate se encarga de calcular precision, recall y f-measure
    scores = mir_eval.transcription.evaluate(
        ref_intervals, ref_pitches_hz, est_intervals, est_pitches_hz, **kwargs
    )

    logger.info(
        "[EVALUADOR] Resultados: %s",
        json.dumps(scores),
    )
    return scores


def _calcular_variación(
    metricas_inicial: dict[str, float], metricas_corregida: dict[str, float]
) -> dict[str, float]:
    """Calcula la diferencia para cada métrica."""

    variación = {}

    for k in metricas_inicial:
        if k in metricas_corregida:
            valor_inicial = metricas_inicial[k]
            valor_corregido = metricas_corregida[k]
            variación[k] = float(valor_corregido - valor_inicial)
    return variación


def _formatear_dict_variación(
    variación: dict[str, float],
) -> str:
    """Formatea diccionario de variaciones para el log."""
    if not variación:
        return "(sin variaciones)"

    return ", ".join(f"{k}={v:+.4}" for k, v in variación.items())


# TODO: refactorizar
def _exportar_y_almacenar_resultados(
    resultado_ts_inicial: dict[str, float],
    resultado_ts_corregida: dict[str, float],
    variación: dict[str, float],
    ejecucion: EjecucionExperimental,
    ruta_ts_normalizada: Path,
    ruta_ts_corregida: Path,
    ruta_refmanual: Path,
    nombre_archivo_audio: str,
    audio: ArchivoProcesado,
):
    """Guarda métricas comparativas en formato JSON."""
    # Directorio para guardar la salida
    result_dirname = ejecucion.config.ruta_resultados / nombre_archivo_audio

    result_dirname.mkdir(parents=True, exist_ok=True)
    resultados_ruta = result_dirname / f"{ejecucion.time}_{ejecucion.uuid}"

    ##### MOVER AL GENERADOR DE INFORMES ###############
    payload: dict = {
        "ejecucion": {
            "audio": nombre_archivo_audio,
            "id_ejecución": ejecucion.uuid,
            "hora": ejecucion.time,
            "ts_inicial": {
                "ruta_transcripcion": str(ruta_ts_normalizada),
                "ruta_refmanual": str(ruta_refmanual),
                "metricas": resultado_ts_inicial,
            },
            "ts_corregida": {
                "ruta_transcripcion": str(ruta_ts_corregida),
                "ruta_refmanual": str(ruta_refmanual),
                "metricas": resultado_ts_corregida,
            },
            "variación": variación,
        }
    }

    resultados_ruta.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    ##### --------------------------------------###############

    métricas = MetricasEvaluación(
        resultado_ts_inicial, resultado_ts_corregida, variación
    )
    audio.registrar_métricas_audio(métricas)


def cargar_y_validar_csv(ruta: Path) -> pd.DataFrame:
    """Valida que el archivo sea un CSV legible por pandas y que contenga las columnas esperadas."""

    columnas_requeridas = COLUMNAS_FORMATO_COMUN

    # Valida archivo
    if not ruta.exists() or not ruta.is_file():
        raise ArchivoNoEncontradoError(f"No se encontró el archivo: {ruta}")

    if ruta.suffix.lower() != ".csv":
        raise FormatoNoSoportadoError(
            f"Formato no soportado ({ruta.suffix}). Se esperaba un archivo .csv: {ruta}"
        )

    # Valida esquema/contenido
    try:
        df = pd.read_csv(ruta)
    except EmptyDataError as e:
        raise FormatoNoSoportadoError(f"El archivo CSV está vacío: {ruta}") from e
    except ParserError as e:
        raise FormatoNoSoportadoError(
            f"El archivo no tiene una estructura válida: {ruta}"
        ) from e

    if df.empty:
        raise FormatoNoSoportadoError(
            f"El CSV tiene cabeceras pero no contiene filas de datos: {ruta}"
        )

    columnas_faltantes = columnas_requeridas - set(df.columns)
    if columnas_faltantes:
        raise EsquemaInvalidoError(
            f"El archivo {ruta.name} no cumple con el formato común interno. "
            f"Faltan las columnas: {sorted(columnas_faltantes)}"
        )

    # Valida tipos de datos
    for col in columnas_requeridas:
        if not pd.api.types.is_numeric_dtype(df[col]):
            raise EsquemaInvalidoError(
                f"La columna '{col}' en {ruta.name} debe ser numérica (se detectó tipo '{df[col].dtype}')."
            )

    return df
