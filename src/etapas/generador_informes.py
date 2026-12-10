"""
Produce archivos de salida.
"""

import logging

from src.dominio.ejecucion_experimental import EjecucionExperimental

# Crea logger para el generador de informes
logger = logging.getLogger(__name__)


def generar_informe(ejecucion: EjecucionExperimental):
    logger.info("Generando informe")
    resumen = ejecucion.resumen_correccion()  # TODO
    logger.info(resumen)
