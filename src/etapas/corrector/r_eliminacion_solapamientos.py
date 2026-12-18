import logging
from dataclasses import replace

from src.dominio.ejecucion_experimental import Ediciones
from src.dominio.nota import Nota, NotaValidationError
from src.dominio.transcripción import Transcripción

# Crea logger para las reglas
logger = logging.getLogger(__name__)

TOL_INTENSIDAD_REGLA_ELIMINA_SOLAP = 5


class ReglaEliminaciónSolapamientos:
    """Elimina solapamiento entre notas."""

    nombre = "eliminación_solapamientos"

    def __init__(self, config: dict | None):
        pass

    def aplicar(self, transcripción: Transcripción) -> tuple[Transcripción, Ediciones]:
        """
        Aplica la regla de eliminación de solapamientos.
            - Comprueba si la transcripción contiene solapamientos:
                - si no tiene, devuelve la transcripción sin alterarla.
                - si tiene, procede a recorrer la lista de notas para resolver los solapamientos.
        - Ajusta los onset u offset bajo los siguientes criterios:
            - Caso de inicio simultáneo (`siguiente.onset == actual.onset`): desempata por
                intensidad y elimina la nota perdedora (registrando `+1 borrado`).
            - Caso de solapamiento secuencial (`siguiente.onset < actual.offset`): decide la nota
                predominante en base a la `intensidad` (con un margen de tolerancia) y en caso de similitud
                desempata la `duración`:
                    - Si gana `actual`:
                        Si `siguiente.offset <= actual.offset`,
                        `siguiente` queda absorbida y se elimina (`borrados += 1`).
                        Si `siguiente.offset > actual.offset`,
                        se ajusta el `onset` de `siguiente` sin sobrepasar a notas posteriores (`sustituciones += 1`),
                        y registra un log si queda solapamiento residual con `actual`.
                    - Si gana `siguiente`:
                        Recorta el `offset` de `actual` hasta `siguiente.onset` (`sustituciones += 1`).
        - Anota el número de notas que han sido corregidas.
        - Crea una nueva transcripción que contiene la lista con las notas corregidas.

        Args:
            transcripción: transcripción a corregir.

        Returns:
            Una tupla `(transcripción_corregida, ediciones)` con una nueva transcripción
            y el número de inserciones, borrados y sustituciones realizados.
        """
        ediciones = Ediciones()

        if not transcripción.tiene_solapamientos():
            logger.info(
                "[%s] Sin cambios (inserciones=0, borrados=0, sustituciones=0) sobre %d notas",
                self.nombre,
                len(transcripción.notas),
            )
            return transcripción, ediciones

        notas_copia = list(transcripción.notas)
        nueva_transcripción_notas = []

        i = 0
        while i < len(notas_copia) - 1:
            actual = notas_copia[i]
            siguiente = notas_copia[i + 1]

            # Caso habitual de invasión secuencial -> siguiente empieza antes de que termine actual
            if siguiente.onset <= actual.offset:
                if _gana_actual_en_solapamiento(actual, siguiente):
                    # Caso gana `actual`: se intenta retrasar el onset de `siguiente`

                    # Calcula el nuevo onset para `siguiente` acotado por la nota posterior si existe."""
                    indice_tras_siguiente = i + 2
                    nuevo_onset_siguiente = actual.offset
                    if indice_tras_siguiente < len(notas_copia):
                        nuevo_onset_siguiente = min(
                            actual.offset, notas_copia[indice_tras_siguiente].onset
                        )  # para no sobrepasar notas siguientes ni romper el orden por onset

                    if nuevo_onset_siguiente >= siguiente.offset:
                        # `siguiente` está contenida en la duración de `actual` (se elimina)
                        notas_copia.pop(i + 1)
                        ediciones.borrados += 1

                        logger.info(
                            "[%s] Gana actual (nota %d); se elimina nota siguiente %d (%s) porque su nuevo onset (%.3f) sería >= su offset actual (%.3f)",
                            self.nombre,
                            actual.identificador,
                            siguiente.identificador,
                            siguiente.uid,
                            nuevo_onset_siguiente,
                            siguiente.offset,
                        )
                        continue
                    # Retrasar el onset de `siguiente``
                    try:
                        siguiente_ajustada = Nota(
                            pitch=siguiente.pitch,
                            onset=nuevo_onset_siguiente,
                            offset=siguiente.offset,
                            fuente=siguiente.fuente,
                            confianza=siguiente.confianza,
                            intensidad=siguiente.intensidad,
                            observaciones=siguiente.observaciones,
                            identificador=siguiente.identificador,
                            uid_original=siguiente.uid,
                        )
                        notas_copia[i + 1] = siguiente_ajustada
                        ediciones.sustituciones += 1

                        # si queda solapamiento residual con `actual` se registra
                        if siguiente_ajustada.onset < actual.offset:
                            logger.info(
                                "[%s] Gana actual (nota %d); nota %d ajustada (%s -> %s): "
                                "onset %.3f -> %.3f (solapamiento residual con actual; se avanza para mantener orden y terminación)",
                                self.nombre,
                                actual.identificador,
                                siguiente.identificador,
                                siguiente.uid,
                                siguiente_ajustada.uid,
                                siguiente.onset,
                                nuevo_onset_siguiente,
                            )
                        else:
                            logger.info(
                                "[%s] Gana actual (nota %d); nota %d ajustada (%s -> %s): "
                                "onset %.3f -> %.3f",
                                self.nombre,
                                actual.identificador,
                                siguiente.identificador,
                                siguiente.uid,
                                siguiente_ajustada.uid,
                                siguiente.onset,
                                nuevo_onset_siguiente,
                            )

                        nueva_transcripción_notas.append(actual)
                        i += 1
                    except NotaValidationError as e:
                        nueva_transcripción_notas.append(actual)
                        logger.warning(
                            "[%s] Nota %d no pudo ser corregida (%s) -> se conserva original: \n"
                            "Corrección propuesta: - onset %.3f -> %.3f (solapaba con nota %d offset %.3f) \n"
                            "Error: %s",
                            self.nombre,
                            siguiente.identificador,
                            siguiente.uid,
                            siguiente.onset,
                            nuevo_onset_siguiente,
                            actual.identificador,
                            actual.offset,
                            e,
                        )
                else:
                    # Caso gana `siguiente` -> recortar offset de `actual` al onset de `siguiente`
                    nuevo_offset = min(actual.offset, siguiente.onset)
                    if actual.offset != nuevo_offset:
                        try:
                            nueva = Nota(
                                pitch=actual.pitch,
                                onset=actual.onset,
                                offset=nuevo_offset,  # <= ##
                                fuente=actual.fuente,
                                confianza=actual.confianza,
                                intensidad=actual.intensidad,
                                observaciones=actual.observaciones,
                                identificador=actual.identificador,
                                uid_original=actual.uid,
                            )
                            nueva_transcripción_notas.append(nueva)
                            ediciones.sustituciones += 1

                            logger.info(
                                "[%s] Gana siguiente (nota %d); nota %d corregida (%s -> %s): "
                                "offset %.3f -> %.3f",
                                self.nombre,
                                siguiente.identificador,
                                actual.identificador,
                                actual.uid,
                                nueva.uid,
                                actual.offset,
                                nuevo_offset,
                            )
                        except NotaValidationError as e:
                            nueva_transcripción_notas.append(actual)
                            logger.warning(
                                "[%s] Nota %d no pudo ser corregida (%s) -> se conserva original: \n"
                                "Corrección propuesta: - offset %.3f -> %.3f (solapaba con nota %d onset %.3f) \n"
                                "Error: %s",
                                self.nombre,
                                actual.identificador,
                                actual.uid,
                                actual.offset,
                                nuevo_offset,
                                siguiente.identificador,
                                siguiente.onset,
                                e,
                            )
                    else:
                        nueva_transcripción_notas.append(actual)
                    i += 1
            else:
                # No hay solapamiento
                nueva_transcripción_notas.append(actual)
                i += 1

        nueva_transcripción_notas.append(notas_copia[-1])

        logger.info(
            "[%s] Total editadas: %d/%d -> inserciones=%d, borrados=%d, sustituciones=%d | notas_finales=%d/%d",
            self.nombre,
            ediciones.total,
            transcripción.num_notas,
            ediciones.inserciones,
            ediciones.borrados,
            ediciones.sustituciones,
            len(nueva_transcripción_notas),
            transcripción.num_notas,
        )
        return replace(transcripción, notas=nueva_transcripción_notas), ediciones


def _gana_actual_en_solapamiento(
    actual: Nota,
    siguiente: Nota,
    tolerancia: int = TOL_INTENSIDAD_REGLA_ELIMINA_SOLAP,
) -> bool:
    """Devuelve True si gana `actual`, o False si gana `siguiente`."""
    if (
        abs(actual.intensidad - siguiente.intensidad) <= tolerancia
        and actual.duración != siguiente.duración
    ):
        return actual.duración > siguiente.duración
    return actual.intensidad > siguiente.intensidad
