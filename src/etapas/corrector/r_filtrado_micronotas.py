import logging
from dataclasses import replace

from src.dominio.ejecucion_experimental import Ediciones
from src.dominio.transcripción import Transcripción

# Crea logger para las reglas
logger = logging.getLogger(__name__)

DUR_MINIMA_REGLA_FILTRADO = 0.09  # segundos


class ReglaFiltradoDuraciónMinima:
    """Elimina notas (espuria) cuya duración es inferior a un umbral mínimo en segundos."""

    nombre = "filtrado_duracion_minima"

    def __init__(self, config: dict | None):
        self.duracion_minima = float(
            config.get("min_dur", DUR_MINIMA_REGLA_FILTRADO)
        )  # default

    def aplicar(self, transcripción: Transcripción) -> tuple[Transcripción, Ediciones]:
        """
        Aplica la regla de filtrado por duración mínima:
        - Comprueba si la transcripción contiene notas:
            - si está vacía no hace nada y termina.
            - si tiene notas, procede a recorrer la lista de notas para identificar los candidatos a eliminación.
        - Elimina notas que cumplen el criterio `nota.duración` < `duración_minima`
        - Contabiliza cada nota eliminada en `borrados`.
        - Crea una nueva transcripción que contiene las notas resultantes.

        Args:
            transcripción: transcripción a corregir.

        Returns:
            transcripción_filtrada: Transcripción que contiene el mismo o menor número de notas que la original, resultante de eliminar notas demasiado cortas.
            ediciones: número de inserciones, borrados y sustituciones derivados de la corrección de la transcripción por esta regla.
        """

        ediciones = Ediciones()
        if transcripción.num_notas == 0:
            return transcripción, ediciones

        notas_filtradas = []
        for nota in transcripción.notas:
            duracion = nota.offset - nota.onset
            if duracion < self.duracion_minima:
                ediciones.borrados += 1
                logger.info(
                    "[%s] Eliminada nota %d (%s) por duración %.3fs < %.3fs",
                    self.nombre,
                    nota.identificador,
                    nota.uid,
                    duracion,
                    self.duracion_minima,
                )
            else:
                notas_filtradas.append(nota)

        logger.info(
            "[%s] Total filtradas: %d/%d (umbral = %f) -> borrados=%d | notas_finales=%d/%d",
            self.nombre,
            ediciones.total,
            transcripción.num_notas,
            self.duracion_minima,
            ediciones.borrados,
            len(notas_filtradas),
            len(transcripción.notas),
        )
        return replace(transcripción, notas=notas_filtradas), ediciones
