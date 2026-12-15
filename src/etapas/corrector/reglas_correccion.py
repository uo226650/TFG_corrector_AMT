import logging
from dataclasses import replace
from typing import Protocol

from src.dominio.ejecucion_experimental import Ediciones
from src.dominio.nota import Nota, NotaValidationError
from src.dominio.transcripción import Transcripción

# Crea logger para las reglas
logger = logging.getLogger(__name__)

MAX_GAP_REGLA_FUSION = 0.05  # segundos
DUR_MINIMA_REGLA_FILTRADO = 0.06  # segundos
TOL_INTENSIDAD_REGLA_ELIMINA_SOLAP = 5


class ReglaCorreción(Protocol):
    """Define la interfaz que deben implementar las reglas de corrección.

    Attributes:
        nombre: Identifica cada regla por su nombre único.
    """

    nombre: str

    def aplicar(
        self, transcripción: Transcripción
    ) -> tuple[Transcripción, Ediciones]: ...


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

            # Caso comienzo simultáneo -> decidir por intensidad y borrar la perdedora
            if siguiente.onset == actual.onset:  # asume ordenación temporal
                ganadora, eliminada = _desempatar_por_intensidad(actual, siguiente)
                ediciones.borrados += 1

                logger.info(
                    "[%s] Conflicto de inicio (onset actual=%.3f, sig=%.3f): "
                    "se conserva nota %d (%s, intensidad=%d) y se elimina nota %d (%s, intensidad=%d)",
                    self.nombre,
                    actual.onset,
                    siguiente.onset,
                    ganadora.identificador,
                    ganadora.uid,
                    ganadora.intensidad,
                    eliminada.identificador,
                    eliminada.uid,
                    eliminada.intensidad,
                )

                notas_copia[i] = ganadora
                notas_copia.pop(i + 1)
                continue  # no se ejecuta el caso de invasión secuencial

            # Caso habitual de invasión secuencial -> siguiente empieza antes de que termine actual
            if siguiente.onset < actual.offset:
                if _gana_actual_en_solapamiento(actual, siguiente):
                    # Caso gana `actual`: se intenta retrasar el onset de `siguiente`

                    # Calcula el nuevo onset para `siguiente` acotado por la nota posterior si existe."""
                    indice_tras_siguiente = i + 2
                    if indice_tras_siguiente < len(notas_copia):
                        nuevo_onset_siguiente = min(
                            actual.offset, notas_copia[indice_tras_siguiente].onset
                        )  # para no sobrepasar notas siguientes ni romper el orden por onset
                    nuevo_onset_siguiente = actual.offset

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


def _desempatar_por_intensidad(nota_a: Nota, nota_b: Nota) -> tuple[Nota, Nota]:
    """Compara el atributo intensidad entre dos notas y declara ganadora aquella cuya intensidad es mayor.
    En caso de empate, se desempata por duración y en última instancia por confianza.

    Args:
        nota_a, nota_b: notas con inicio simultáneo para priorizar.

    Returns:
        ganadora: nota que permanece en la secuencia.
        eliminada: nota candidata a eliminación de la secuencia.
    """
    # BasicPitch no trae valores para confianza
    confianza_a = nota_a.confianza if nota_a.confianza is not None else -1.0
    confianza_b = nota_b.confianza if nota_b.confianza is not None else -1.0

    # Orden según criterios
    valores_a = (nota_a.intensidad, nota_a.duración, confianza_a)
    valores_b = (nota_b.intensidad, nota_b.duración, confianza_b)

    if valores_a >= valores_b:
        return nota_a, nota_b
    return nota_b, nota_a
