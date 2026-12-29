import logging
from dataclasses import replace

from src.dominio.ejecucion_experimental import Ediciones
from src.dominio.nota import Nota
from src.dominio.transcripción import Transcripción

# Crea logger para las reglas
logger = logging.getLogger(__name__)

MAX_GAP_REGLA_FUSION = 0.05  # segundos
MIN_DURACION_NOTA_RFUSION = 0.10


class ReglaFusiónPorProximidad:
    """Fusiona notas consecutivas del mismo pitch si la distancia entre ellas < umbral, respetando re-ataques."""

    nombre = "fusión_proximidad"

    def __init__(self, config: dict):
        self.max_gap = float(config.get("max_gap", MAX_GAP_REGLA_FUSION))

        val_delta = config.get("max_delta_intensidad")
        self.max_delta_intensidad = float(val_delta) if val_delta is not None else None

        val_dur = config.get("min_duracion", MIN_DURACION_NOTA_RFUSION)
        self.min_duracion = float(val_dur) if val_dur is not None else 0.0

    def _debe_fusionar(
        self, actual: Nota, siguiente: Nota, gap: float, intensidad_previa: float
    ) -> bool:
        if siguiente.pitch != actual.pitch or gap >= self.max_gap:
            return False

        if self.max_delta_intensidad is not None:
            dur_actual = actual.offset - actual.onset
            dur_siguiente = siguiente.offset - siguiente.onset

            ambas_son_notas_solidas = (
                dur_actual >= self.min_duracion and dur_siguiente >= self.min_duracion
            )
            if (
                ambas_son_notas_solidas
                and (siguiente.intensidad - intensidad_previa)
                > self.max_delta_intensidad
            ):
                return False

        return True

    def aplicar(self, transcripción: Transcripción) -> tuple[Transcripción, Ediciones]:
        """
        Aplica la regla de fusión de notas por proximidad:
        - Comprueba si la transcripción contiene notas:
            - si está vacía no hace nada y termina.
            - si tiene notas, recorre la lista para evaluar pares consecutivos.
        - Calcula el espacio temporal (`gap`) entre el final de la nota actual y el inicio de la siguiente.
        - Evalúa si ambas notas son candidatas a fusión:
            - deben compartir el mismo pitch y tener un `gap` menor que `max_gap`.
            - si `max_delta_intensidad` está configurado y ambas notas superan `min_duracion`,
              comprueba que no exista un repunte de intensidad respecto a la cola de la nota anterior
              para evitar unir notas repetidas articuladas (re-ataques).
        - Fusiona las notas que superan el criterio:
            - extiende el `offset` de la nota actual hasta el `offset` de la siguiente y actualiza
              su confianza, intensidad máxima e intensidad de cola.
            - contabiliza cada nota absorbida en `borrados` y cada nota de salida modificada en `sustituciones`.
        - Crea una nueva transcripción que contiene las notas resultantes.

        Args:
            transcripción: transcripción a corregir.

        Returns:
            transcripción_fusionada: Transcripción que contiene el mismo o menor número de notas que la original.
            ediciones: número de inserciones, borrados y sustituciones derivados de la corrección de la transcripción por esta regla..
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
        intensidad_previa = actual.intensidad

        for i in range(1, len(transcripción.notas)):
            siguiente = transcripción.notas[i]
            gap = round(
                siguiente.onset - actual.offset, 5
            )  # evitar errores de precisión del float
            # Criterio para la fusión
            if self._debe_fusionar(actual, siguiente, gap, intensidad_previa):
                nuevo_offset = siguiente.offset
                offset_antiguo = actual.offset
                nueva_confianza = max(actual.confianza, siguiente.confianza)
                nueva_intensidad = max(actual.intensidad, siguiente.intensidad)

                actual = Nota(
                    pitch=actual.pitch,
                    onset=actual.onset,
                    offset=nuevo_offset,
                    fuente=actual.fuente,
                    confianza=nueva_confianza,
                    intensidad=nueva_intensidad,
                    observaciones=actual.observaciones,
                    identificador=actual.identificador,
                    uid_original=uid_base,
                )

                intensidad_previa = siguiente.intensidad
                actual_modificada = True
                ediciones.borrados += 1

                logger.debug(
                    "[%s] Nota %d corregida (%s) -> nueva Nota (%s): offset %.3f -> %.3f (fusionada con nota %d)",
                    self.nombre,
                    actual.identificador,
                    actual.uid_original,
                    actual.uid,
                    offset_antiguo,
                    nuevo_offset,
                    siguiente.identificador,
                )
            else:
                nueva_transcripción_notas.append(actual)
                if actual_modificada:
                    ediciones.sustituciones += 1

                actual = siguiente
                uid_base = actual.uid
                intensidad_previa = actual.intensidad
                actual_modificada = False

        nueva_transcripción_notas.append(actual)
        if actual_modificada:
            ediciones.sustituciones += 1

        logger.info(
            "[%s] Total editadas: %d/%d (umbral=%.3f) -> inserciones=%d, borrados=%d, sustituciones=%d | notas_finales=%d/%d",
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
