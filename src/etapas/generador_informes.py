"""
Produce archivos de salida.
"""

import logging

from src.dominio.ejecucion_experimental import EjecucionExperimental

# Crea logger para el generador de informes
logger = logging.getLogger(__name__)


def generar_informe(ejecucion: EjecucionExperimental):
    """Guarda archivo .json y muestra un resumen formateado por la terminal."""
    logger.info("Generando informe")
    resumen = resumen_correccion(ejecucion)  # TODO
    logger.info(resumen)


def resumen_correccion(ejecucion) -> str:
    texto = [
        generar_resumen_ediciones(ejecucion),
        generar_resumen_errores(ejecucion),
        generar_resumen_evaluación(ejecucion),
    ]
    return "\n\n".join(texto)


def generar_resumen_ediciones(ejecucion) -> str:
    # if not ejecucion.archivos_procesados:
    #     return (
    #         "[RESUMEN CORRECCIÓN] No se registraron ediciones durante esta ejecución."
    #     )
    resumen_corrector = []
    for item in ejecucion.archivos_procesados:
        totales_archivo = (
            item.sumar_ediciones()
        )  # TODO: Adaptar a procesamiento por lotes. Recorrer ejecucion.archivos
        resumen_corrector = [
            f"[RESUMEN CORRECCIÓN] Archivo: {item.nombre_archivo}, total_ediciones={totales_archivo.total} | inserciones={totales_archivo.inserciones}, borrados={totales_archivo.borrados}, sustituciones={totales_archivo.sustituciones}"
        ]

        for nombre_regla, r in item.ediciones_corrector.items():
            resumen_regla = (
                f"  - {nombre_regla}: inserciones={r.inserciones}, "
                f"borrados={r.borrados}, sustituciones={r.sustituciones} | total={r.total}"
            )
            resumen_corrector.append(resumen_regla)
    # TODO: implementar
    # total_agregado =
    # resumen_agregados =
    # resumen_corrector.append(resumen_agregados)
    return "\n".join(resumen_corrector)


def generar_resumen_errores(ejecucion) -> str:
    texto = [
        obtener_errores_audio(ejecucion),
        obtener_errores_referencia(ejecucion),
    ]
    return "\n\n".join(texto)


def obtener_errores_audio(ejecucion) -> str:

    if not ejecucion.errores_audio.tiene_errores:
        return (
            "[RESUMEN EJECUCIÓN] Ejecución completada sin errores ni archivos omitidos."
        )

    lineas = [
        f"[RESUMEN EJECUCIÓN] Se omitieron {ejecucion.errores_audio.total} archivos por errores:"
    ]
    for ruta, motivo in ejecucion.errores_audio.audios_omitidos:
        lineas.append(f"  - {ruta.name}: {motivo}")

    return "\n".join(lineas)


def obtener_errores_referencia(ejecucion) -> str:

    if not ejecucion.errores_referencia.tiene_errores:
        return "[RESUMEN EJECUCIÓN] Ejecución completada sin avisos por ausencia de referencia manual."

    lineas = [
        f"[RESUMEN EJECUCIÓN] Se omitieron {ejecucion.errores_referencia.total} archivos por errores:"
    ]
    for ruta, motivo in ejecucion.errores_referencia.ts_sin_referencia:
        lineas.append(f"  - {ruta.name}: {motivo}")

    return "\n".join(lineas)


def generar_resumen_evaluación(ejecucion) -> str:
    lineas = [
        f"[RESUMEN EVALUACIÓN] Se evaluaron un total de {len(ejecucion.archivos_procesados)} pares de archivos:"
    ]
    for item in ejecucion.archivos_procesados:
        lineas.append(f"\n {item.metricas_evaluacion}")  # TODO: cambiar por agregados

    return "\n".join(lineas)


# TODO: variación/mejora en porcentajes. Resumen: audio -> inicial vs corregida -> precision: 0.2%, recall: -0.03%, ...
