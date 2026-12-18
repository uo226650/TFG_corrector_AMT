import logging
from dataclasses import replace

from src.dominio.ejecucion_experimental import Ediciones
from src.dominio.nota import Nota
from src.dominio.transcripción import Transcripción

# Crea logger para las reglas
logger = logging.getLogger(__name__)

MAX_GAP_REGLA_FUSION = 0.05  # segundos


class ReglaFusiónPorProximidad:
    """Fusiona notas consecutivas del mismo pitch si la distancia entre ellas < umbral."""

    nombre = "fusión_proximidad"

    def __init__(self, config: dict):
        self.max_gap = float(config.get("max_gap", MAX_GAP_REGLA_FUSION))  # default

    def aplicar(self, transcripción: Transcripción) -> tuple[Transcripción, Ediciones]:
        """
        Aplica la regla de fusión de notas por proximidad:
        - Comprueba si la transcripción contiene notas:
            - si está vacía no hace nada y termina.
            - si tiene notas, procede a recorrer la lista de notas para identificar los candidatos a la fusión.
        - Calcula el espacio temporal entre cada par de notas consecutivas (entre el final de la nota actual y el inicio de la siguiente).
        - Comprueba si ambas notas tienen el mismo pitch y si el espacio entre ellas es menor que el umbral configurado.
        - Fusiona las notas que cumplen el criterio comprobado en el paso anterior:
            - modifica el final de la nota actual (offset) para que abarque hasta el final (offset) de la siguiente.
            - contabiliza cada nota absorbida en `borrados` y cada nota de salida modificada en `sustituciones`.
        - Crea una nueva transcripción que contiene las notas resultantes.

        Args:
            transcripción: transcripción a corregir.

        Returns:
            transcripción_fusionada: Transcripción que contiene el mismo o menor número de notas que la original, resultante de fusionar notas con el mismo pitch y espacio < umbral.
            ediciones: número de inserciones, borrados y sustituciones derivados de la corrección de la transcripción por esta regla.
        """
        ediciones = Ediciones()
        if transcripción.num_notas == 0:
            return transcripción, ediciones

        nueva_transcripción_notas = []

        actual = transcripción.notas[0]
        uid_base = actual.uid  # para trazabilidad en fusiones múltiples
        actual_modificada = (
            False  # controla el conteo de sustituciones en fusiones múltiples
        )

        for i in range(1, len(transcripción.notas)):
            siguiente = transcripción.notas[i]

            gap = round(
                siguiente.onset - actual.offset, 5
            )  # evitar errores de precisión del float

            # Criterio para la fusión
            if siguiente.pitch == actual.pitch and gap < self.max_gap:
                nuevo_offset = siguiente.offset  # se asume que no hay solapamientos (ya se ha aplicado la regla eliminación de solapamientos)

                offset_antiguo = actual.offset
                nueva_confianza = max(actual.confianza, siguiente.confianza)
                nueva_intesidad = max(actual.intensidad, siguiente.intensidad)
                actual = Nota(
                    pitch=actual.pitch,
                    onset=actual.onset,
                    offset=nuevo_offset,  # <= ##
                    fuente=actual.fuente,
                    confianza=nueva_confianza,  # <= ##
                    intensidad=nueva_intesidad,  # <= ##
                    observaciones=actual.observaciones,
                    identificador=actual.identificador,
                    uid_original=uid_base,
                )

                actual_modificada = True
                ediciones.borrados += 1

                logger.info(
                    "[%s] Nota %d corregida (%s) -> nueva Nota (%s): \n- offset %.3f -> %.3f (se ha fusionado con nota %d onset %.3f)",
                    self.nombre,
                    actual.identificador,
                    actual.uid_original,
                    actual.uid,
                    offset_antiguo,
                    nuevo_offset,
                    siguiente.identificador,
                    siguiente.onset,
                )

            else:
                nueva_transcripción_notas.append(actual)
                if actual_modificada:
                    ediciones.sustituciones += 1

                actual = siguiente
                uid_base = actual.uid
                actual_modificada = False

        nueva_transcripción_notas.append(actual)
        if actual_modificada:
            ediciones.sustituciones += 1

        logger.info(
            "[%s] Total editadas: %d/%d (umbral = %f) -> inserciones=%d, borrados=%d, sustituciones=%d | notas_finales=%d/%d",
            self.nombre,
            ediciones.total,
            transcripción.num_notas,
            self.max_gap,
            ediciones.inserciones,
            ediciones.borrados,
            ediciones.sustituciones,
            len(nueva_transcripción_notas),
            transcripción.num_notas,
        )
        return replace(transcripción, notas=nueva_transcripción_notas), ediciones
