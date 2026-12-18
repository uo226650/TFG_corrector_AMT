"""
Etapa 4. Módulo corrector.
Motor que aplica reglas de corrección sobre la transcripción inicial.
"""
#########################_____CUMPLIR _____##################################################
#### 2.2.1. RTrazabilidad. Se almacenan: transcripción inicial, transcripción corregida
#### y las transcripciones resultantes tras aplicar cada una de las reglas de corrección

import logging
from pathlib import Path
from typing import Protocol

from src.dominio.ejecucion_experimental import (
    ArchivoProcesado,
    Ediciones,
    EjecucionExperimental,
)
from src.dominio.transcripción import Transcripción
from src.etapas.corrector.r_eliminacion_solapamientos import (
    ReglaEliminaciónSolapamientos,
)
from src.etapas.corrector.r_filtrado_micronotas import ReglaFiltradoDuraciónMinima
from src.etapas.corrector.r_fusion_proximidad import ReglaFusiónPorProximidad
from src.etapas.corrector.r_supresion_armonicos import ReglaSupresionArmonicos

# Crea logger para el módulo corrector
logger = logging.getLogger(__name__)


REGISTRO_REGLAS = {
    "eliminación_solapamientos": ReglaEliminaciónSolapamientos,
    "fusión_proximidad": ReglaFusiónPorProximidad,
    "filtrado_duracion_minima": ReglaFiltradoDuraciónMinima,
    "supresion_armonicos": ReglaSupresionArmonicos,
    # "otra_regla": ReglaOtra,
}


def corregir_transcripción(
    ts_normalizada: Transcripción,
    ejecucion: EjecucionExperimental,
    archivo: ArchivoProcesado,
) -> tuple[Transcripción, Path]:
    """
    Aplica reglas de corrección a una transcripción:
        - Aplica únicamente reglas activas.
        - Aplica reglas activas secuencialmente.
        - Exporta la transcripción intermedia resultante de aplicar cada regla activa.
        - Registra `ReglaNoEncontradaError` si el nombre no está registrado en REGISTRO_REGLAS.

    Args:
        ts_normalizada: transcripción en formato interno propuesta para corrección.
        config: configuración del sistema para esta ejecución.
        archivo:

    Returns:
        ts_actual: Transcripción corregida resultante de aplicar todas las reglas activas.
        ruta_ts_corregida: ruta del archivo csv que almacena la transcripción final corregida.

    """
    config_global = ejecucion.config
    config_corrector = config_global.corrector
    reglas_activas = config_corrector.reglas_activas
    umbrales = config_corrector.umbrales

    logger.info("[CORRECTOR] Corrigiendo transcripción inicial")
    logger.info("[CORRECTOR] Aplicando %d reglas", len(reglas_activas))

    ts_actual = ts_normalizada
    for nombre_regla in reglas_activas:
        try:
            if nombre_regla not in REGISTRO_REGLAS:
                raise ReglaNoEncontradaError(
                    f"La regla '{nombre_regla}' indicada en el YAML no está registrada en el sistema."
                )

            regla_clase = REGISTRO_REGLAS[nombre_regla]
            regla_config = umbrales.get(nombre_regla) or {}
            regla = regla_clase(regla_config)  # Instancia la clase con su cofiguración

            logger.info("[CORRECTOR] Aplicando regla '%s'", nombre_regla)

            ts_actual, ediciones = regla.aplicar(ts_actual)

            archivo.registrar_ediciones_regla(regla.nombre, ediciones)

            logger.info("[CORRECTOR] Regla '%s' aplicada", nombre_regla)

            # Directorio para guardar la salida
            ts_dirname = (
                config_global.ruta_base_experimentos
                / ejecucion.uuid
                # / archivo.nombre_archivo
                / config_global.ruta_ts_corregida
                #  / nombre_regla
            )
            ts_dirname.mkdir(parents=True, exist_ok=True)
            ts_regla_ruta = ts_dirname / ts_actual.ruta_origen.name
            ts_regla_ruta = (
                ts_dirname / f"{ts_actual.nombre_archivo_audio}_{nombre_regla}.csv"
            )
            # Exportar transcripción intermedia
            ts_actual.exportar_a_csv(
                ts_regla_ruta
            )  # TODO: controlar excepción si tras las correcciones la transcripción quedase vacía
            logger.info(
                "[CORRECTOR] Exportada transcripción (%s) resultante de aplicar la regla '%s' \n\n",
                ts_regla_ruta,
                nombre_regla,
            )
        except ReglaNoEncontradaError as e:
            logger.error(
                "[CORRECTOR] %s Se omitirá esta regla.\nReglas válidas disponibles: %s",
                e,
                list(REGISTRO_REGLAS.keys()),
            )

    # Exportar transcripción corregida final
    ts_dirname / f"{ts_actual.nombre_archivo_audio}.csv"
    ts_corregida_ruta = (
        config_global.ruta_base_experimentos
        / ejecucion.uuid
        / config_global.ruta_ts_corregida
        / f"{ts_actual.nombre_archivo_audio}_corregida.csv"  # TODO: variable global con el sufijo y extensión
    )
    ts_actual.exportar_a_csv(
        ts_corregida_ruta
    )  # TODO: controlar excepción si tras las correcciones la transcripción quedase vacía
    archivo.ts_corregida = ts_actual
    logger.info(
        "[CORRECTOR] Exportada transcripción final (%s) resultante de aplicar las reglas '%s' \n\n",
        ts_corregida_ruta,
        reglas_activas,
    )
    return ts_actual, ts_corregida_ruta


class ReglaCorreción(Protocol):
    """Define la interfaz que deben implementar las reglas de corrección.

    Attributes:
        nombre: Identifica cada regla por su nombre único.
    """

    nombre: str

    def aplicar(
        self, transcripción: Transcripción
    ) -> tuple[Transcripción, Ediciones]: ...


class ReglaNoEncontradaError(Exception):
    """Se lanza cuando el nombre de la regla no está registrado."""
