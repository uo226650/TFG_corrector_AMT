import json
import logging
from pathlib import Path

import mir_eval
import pandas as pd

from src.dominio.ejecucion_experimental import EjecucionExperimental

"""
Etapa 5. Evaluador.
Calcula métricas.
Compara la transcripción inicial con una referencia manual.
Compara la transcripción corregida con una referencia manual.
"""

"""
Colin Raffel, Brian McFee, Eric J. Humphrey, Justin Salamon, Oriol Nieto, Dawen Liang, and Daniel P. W. Ellis, "mir_eval: A Transparent Implementation of Common MIR Metrics", Proceedings of the 15th International Conference on Music Information Retrieval, 2014.
"""

# Crea logger para el módulo evaluador
logger = logging.getLogger(__name__)


def evaluar_transcripciones(
    ruta_transcripcion: Path, ruta_refmanual: Path, ejecucion: EjecucionExperimental
):
    logger.info("[EVALUADOR] Cargando referencia manual (%s)", ruta_refmanual)

    refmanual = pd.read_csv(ruta_refmanual)
    # TODO: validar si es formato común interno

    ts_corregida = pd.read_csv(ruta_transcripcion)

    logger.info(
        "[EVALUADOR] Evaluando transcripción (%s) frente a referencia (%s)",
        ruta_transcripcion,
        ruta_refmanual,
    )
    calcular_métricas(refmanual, ts_corregida)


def calcular_métricas(
    datos_referencia: pd.DataFrame, datos_transcripción: pd.DataFrame
):
    """Llama a la función mir_eval.transcription.evaluate

    Devuelve:
    'Precision','Recall', 'F-measure', 'Average_Overlap_Ratio',
    'Precision_no_offset', 'Recall_no_offset', 'F-measure_no_offset','Average_Overlap_Ratio_no_offset',
    'Onset_Precision', 'Onset_Recall', 'Onset_F-measure',
    'Offset_Precision', 'Offset_Recall', 'Offset_F-measure'
    """

    # mir_eval espera arrays de numpy
    # necesita los tiempos (instante de inicio, instante de finalización) y los pitch (frecuencia o MIDI)
    est_intervals = datos_transcripción[["onset", "offset"]].to_numpy()
    est_pitches = datos_transcripción["pitch"].to_numpy()

    ref_intervals = datos_referencia[["onset", "offset"]].to_numpy()
    ref_pitches = datos_referencia["pitch"].to_numpy()

    # Calcula métricas a nivel de nota (note-level)
    # La función transcription.evaluate se encarga de calcular precision, recall y f-measure
    scores = mir_eval.transcription.evaluate(
        ref_intervals, ref_pitches, est_intervals, est_pitches
    )

    logger.info(
        "[EVALUADOR] Resultados: %s",
        json.dumps(scores),
    )
