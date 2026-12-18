"""
Tests para el módulo corrector (etapa 4).
Casos: TODO: identificador de los casos de prueba del documento TFG.
"""

import pytest

from src.dominio.ejecucion_experimental import Ediciones
from src.dominio.nota import Nota
from src.dominio.transcripción import Transcripción

# ─── Tests Unitarios ──────────────────────────────────────


class BaseTestReglas:
    def _crea_transcripción_y_aplica_regla(
        self, notas: list[Nota], regla, nombre_archivo_audio
    ) -> tuple[Transcripción, Transcripción, Ediciones]:
        """Crea una transcripción a partir de la lista de notas,
        aplica la regla y devuelve la transcripción original y la corregida."""
        original = Transcripción(
            nombre_archivo_audio=nombre_archivo_audio,
            notas=notas,
            ruta_origen="irrelevante",
        )
        corregida, ediciones = regla.aplicar(original)
        return original, corregida, ediciones

    def asserts_casos_especiales(self, regla_bajo_test, nombre_archivo_audio):
        """TODO: identificador del caso de prueba:
        Transcripción vacía (0 notas) y transcripción con 1 sola nota.
        Ambas permanecen intactas tras aplicar cualquier regla"""
        # ----- Vacía ----- #
        _original_vacía, corregida_vacía, ediciones_vacía = (
            self._crea_transcripción_y_aplica_regla(
                notas=[],
                regla=regla_bajo_test,
                nombre_archivo_audio=nombre_archivo_audio,
            )
        )
        assert corregida_vacía.notas == []
        assert ediciones_vacía == Ediciones()

        # ----- Transcripción de 1 nota ----- #
        _original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas=[Nota(64, 0.0, 1.0)],
            regla=regla_bajo_test,
            nombre_archivo_audio=nombre_archivo_audio,
        )
        assert corregida.notas[0].offset == 1.0
        assert corregida.notas[0].uid_original == None
        assert ediciones == Ediciones()


class TestEliminaciónSolapamientos(BaseTestReglas):
    """Tests para la regla ReglaEliminaciónSolapamientos."""

    def test_no_hay_solapamiento(self, regla_eliminación_solapamientos):
        """TODO: identificador del caso de prueba:
        Dos notas que no se solapan permanecen inalteradas tras aplicar la regla de eliminación de solapamientos."""
        notas = [Nota(64, onset=0.0, offset=1.0), Nota(64, onset=1.0, offset=2.0)]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas, regla_eliminación_solapamientos, "audio_test"
        )
        assert not corregida.tiene_solapamientos()
        assert original.notas[0].offset == 1.0
        assert ediciones == Ediciones()

    ###### version 1 del algoritmo de solapamiento #######
    def test_solapamiento_se_corrige_v1(self, regla_eliminación_solapamientos):
        """TODO: identificador del caso de prueba:
        Dos notas se solapan originalmente. Tras aplicar la regla de corrección de solapamientos
        la primera nota se recorta para igualar su offset al instante de inicio de la segunda."""
        notas = [
            Nota(64, onset=0.0, offset=1.5),
            Nota(64, onset=1.0, offset=2.0),
            Nota(60, onset=2.5, offset=3.0),
            Nota(62, onset=3.5, offset=4.0),
        ]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas, regla_eliminación_solapamientos, "audio_test"
        )
        assert original.tiene_solapamientos()
        assert not corregida.tiene_solapamientos()

        assert corregida.notas[0].offset == 1.0
        assert corregida.notas[1].offset == 2.0
        assert original.notas[0].offset == 1.5  # intacta
        assert corregida.notas[0].uid_original == notas[0].uid

        assert ediciones == Ediciones(sustituciones=1)

    def test_varios_solapes_se_corrigen_v1(self, regla_eliminación_solapamientos):
        """TODO: identificador del caso de prueba:
        Transcripción con más de un caso de solapamiento
        resuelve todos ellos tras aplicar la regla de eliminación de solapamientos."""
        notas = [
            Nota(64, onset=0.0, offset=1.2),
            Nota(64, onset=1.0, offset=2.2),
            Nota(64, onset=2.0, offset=3.0),
        ]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas, regla_eliminación_solapamientos, "audio_test"
        )

        assert original.tiene_solapamientos()
        assert not corregida.tiene_solapamientos()

        assert corregida.notas[0].offset == 1.0
        assert corregida.notas[1].offset == 2.0
        assert (
            original.notas[0].offset == 1.2
        )  # intacta (no se modifica la transcripción original)
        assert (
            corregida.notas[0].uid_original == notas[0].uid
        )  # corregida apunta a uid original
        assert corregida.notas[0].uid != notas[0].uid  # corregida tiene nuevo uid
        assert (
            corregida.notas[1].uid_original == notas[1].uid
        )  # corregida apunta a uid original
        assert corregida.notas[1].uid != notas[1].uid  # corregida tiene nuevo uid
        assert corregida.notas[2].uid == notas[2].uid  # es la misma, no corregida

        assert ediciones == Ediciones(sustituciones=2)

    ###### version 2 del algoritmo de solapamiento #######
    def test_solapamiento_de_siguiente_se_corrige(
        self, regla_eliminación_solapamientos
    ):
        """TODO: identificador del caso de prueba:
        Dos notas se solapan originalmente. La primera tiene mayor intensidad que la segunda.
        Tras aplicar la regla de corrección de solapamientos la segunda nota se desplaza para igualar su onset al instante de finalización de la primera."""
        notas = [
            Nota(64, onset=0.0, offset=1.5, intensidad=90),
            Nota(64, onset=1.0, offset=2.0, intensidad=55),
            Nota(60, onset=2.5, offset=3.0),
            Nota(62, onset=3.5, offset=4.0),
        ]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas, regla_eliminación_solapamientos, "audio_test"
        )
        assert original.tiene_solapamientos()
        assert not corregida.tiene_solapamientos()

        assert corregida.notas[0].offset == 1.5  # se mantiene (gana por intensidad)
        assert corregida.notas[1].offset == 2.0
        assert corregida.notas[0].onset == 0.0  # intacta
        assert (
            corregida.notas[1].onset == 1.5
        )  # se desplaza hasta igualar anterior.offset
        assert corregida.notas[1].uid_original == notas[1].uid  # se modifica la segunda

        assert ediciones == Ediciones(sustituciones=1)

    def test_solapamiento_de_anterior_se_corrige(self, regla_eliminación_solapamientos):
        """TODO: identificador del caso de prueba:
        Dos notas se solapan originalmente. La primera tiene menor intensidad que la segunda.
        Tras aplicar la regla de corrección de solapamientos la primera nota se recorta para igualar su offset al instante de inicio de la segunda."""
        notas = [
            Nota(64, onset=0.0, offset=1.5, intensidad=55),
            Nota(64, onset=1.0, offset=2.0, intensidad=90),
            Nota(60, onset=2.5, offset=3.0),
            Nota(62, onset=3.5, offset=4.0),
        ]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas, regla_eliminación_solapamientos, "audio_test"
        )
        assert original.tiene_solapamientos()
        assert not corregida.tiene_solapamientos()

        assert corregida.notas[0].offset == 1.0  # se recorta
        assert corregida.notas[1].onset == 1.0  # se mantiene (gana por intensidad)
        assert corregida.notas[0].onset == 0.0
        assert corregida.notas[1].offset == 2.0
        assert corregida.notas[0].uid_original == notas[0].uid  # se modifica la primera

        assert ediciones == Ediciones(sustituciones=1)

    def test_solapamiento_de_siguiente_se_absorbe(
        self, regla_eliminación_solapamientos
    ):
        """TODO: identificador del caso de prueba:
        Dos notas se solapan originalmente. La primera tiene mayor intensidad que la segunda.
        Tras aplicar la regla de corrección de solapamientos la segunda nota desaparece
        por no poder desplazar su onset para igualar el offset de la primera (tendría duración negativa).
        Violaría invariante de Nota onset < offset."""
        notas = [
            Nota(64, onset=0.0, offset=3.0, intensidad=90),
            Nota(64, onset=1.0, offset=2.0, intensidad=55),
        ]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas, regla_eliminación_solapamientos, "audio_test"
        )
        assert original.tiene_solapamientos()
        assert not corregida.tiene_solapamientos()

        assert corregida.notas[0].offset == 3.0  # se mantiene (gana por intensidad)
        assert corregida.notas[0].onset == 0.0  # intacta
        assert corregida.num_notas == 1  # se ha borrado la siguiente

        assert ediciones == Ediciones(borrados=1)

    def test_varios_solapes_se_corrigen(self, regla_eliminación_solapamientos):
        """TODO: identificador del caso de prueba:
        Transcripción con más de un caso de solapamiento
        resuelve todos ellos tras aplicar la regla de eliminación de solapamientos."""
        notas = [
            Nota(64, onset=0.0, offset=10.0),
            Nota(64, onset=1.0, offset=5.0),  # contenida en la primera
            Nota(64, onset=7.0, offset=11.0),  # solapa con la primera
        ]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas, regla_eliminación_solapamientos, "audio_test"
        )

        assert original.tiene_solapamientos()
        assert not corregida.tiene_solapamientos()

        assert corregida.num_notas == 2  # se ha borrado [1]
        assert corregida.notas[0].offset == 10.0  # no cambia
        assert corregida.notas[1].offset == 11.0  # no cambia (cambia el onset)
        assert corregida.notas[1].onset == 10.0  # se ha desplazado
        assert (
            corregida.notas[1].uid_original == notas[2].uid
        )  # corregida apunta a uid original
        assert corregida.notas[1].uid != notas[2].uid  # corregida tiene nuevo uid

        assert ediciones == Ediciones(borrados=1, sustituciones=1)

    def test_solapamiento_residual_informa(
        self, regla_eliminación_solapamientos, caplog
    ):
        """TODO: identificador del caso de prueba:
        Transcripción con más de un caso de solapamiento
        resuelve todos ellos tras aplicar la regla de eliminación de solapamientos."""
        notas = [
            Nota(64, onset=0.0, offset=2.0, intensidad=90),
            Nota(
                64, onset=1.0, offset=4.0, intensidad=80
            ),  # intentará desplazarse hasta el [0].offset (2.0) pero [2].onset (1.5) la frena
            Nota(
                64, onset=1.5, offset=5.0, intensidad=55
            ),  # hace de tope para el desplazamiento de la nota anterior
        ]

        with caplog.at_level("INFO"):
            original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
                notas, regla_eliminación_solapamientos, "audio_test"
            )

        assert original.tiene_solapamientos()
        assert corregida.tiene_solapamientos()  # verifica solapamiento residual

        assert corregida.num_notas == 3  # se ha borrado [1]
        assert corregida.notas[0].onset == 0.0  # no cambia
        assert corregida.notas[0].offset == 2.0  # no cambia

        assert corregida.notas[1].onset == 1.5  # se ha desplazado
        assert corregida.notas[1].offset == 4.0  # no cambia (cambia el onset)

        assert corregida.notas[2].onset == 4.0  # desplaza hasta [0].offset
        assert corregida.notas[2].offset == 5.0  # no cambia

        assert ediciones == Ediciones(sustituciones=2)

        assert "solapamiento residual" in caplog.text

    def test_casos_especiales(self, regla_eliminación_solapamientos):
        """TODO: identificador del caso de prueba:
        Transcripción vacía (0 notas) y transcripción con 1 sola nota.
        Ambas permanecen intactas tras aplicar regla de eliminación de solapamientos."""
        self.asserts_casos_especiales(regla_eliminación_solapamientos, "audio_test")


class TestFusiónPorProximidad(BaseTestReglas):
    """Tests para la regla ReglaFusiónPorProximidad."""

    def test_notas_consecutivas_mismo_pitch_no_se_fusionan(
        self, regla_fusión_proximidad
    ):
        """TODO: identificador del caso de prueba:
        Dos notas consecutivas del mismo pitch no se fusionan por no cumplir criterio de umbral temporal tras aplicar la regla de fusión por proximidad."""
        notas_incumplen_criterio_umbral = [
            Nota(64, onset=0.0, offset=1.0),
            Nota(64, onset=1.06, offset=2.0),
        ]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas_incumplen_criterio_umbral, regla_fusión_proximidad, "audio_test"
        )
        assert original.notas[0].offset == 1.0
        assert corregida.notas[0].offset == 1.0
        assert original.notas[0].onset == 0.0
        assert corregida.notas[0].onset == 0.0
        assert original.notas[1].offset == 2.0
        assert corregida.notas[1].offset == 2.0
        assert original.notas[1].onset == 1.06
        assert corregida.notas[1].onset == 1.06
        assert ediciones == Ediciones()

    def test_notas_consecutivas_distinto_pitch_no_se_fusionan(
        self, regla_fusión_proximidad
    ):
        """TODO: identificador del caso de prueba:
        Dos notas consecutivas de distinto pitch que cumplen el criterio de umbral temporal no se fusionan tras aplicar la regla de fusión por proximidad."""
        notas_incumplen_criterio_pitch = [
            Nota(64, onset=0.0, offset=1.0),
            Nota(65, onset=1.01, offset=2.0),
        ]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas_incumplen_criterio_pitch, regla_fusión_proximidad, "audio_test"
        )
        assert original.notas[0].offset == 1.0
        assert corregida.notas[0].offset == 1.0
        assert original.notas[0].onset == 0.0
        assert corregida.notas[0].onset == 0.0
        assert original.notas[1].offset == 2.0
        assert corregida.notas[1].offset == 2.0
        assert original.notas[1].onset == 1.01
        assert corregida.notas[1].onset == 1.01
        assert ediciones == Ediciones()

    def test_notas_consecutivas_se_fusionan(self, regla_fusión_proximidad):
        """TODO: identificador del caso de prueba:
        Dos notas consecutivas del mismo pitch se fusionan por cumplir criterio de umbral tras aplicar la regla de fusión por proximidad."""
        notas_cumplen_criterio = [
            Nota(64, onset=0.0, offset=1.0),
            Nota(64, onset=1.03, offset=2.0),
        ]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas_cumplen_criterio, regla_fusión_proximidad, "audio_test"
        )

        assert len(corregida.notas) == 1
        # Fusión
        assert corregida.notas[0].onset == 0.0
        assert corregida.notas[0].offset == 2.0  # fusionada
        assert corregida.notas[0].uid_original == original.notas[0].uid

        # Original no cambia
        assert original.notas[0].onset == 0.0
        assert original.notas[0].offset == 1.0
        assert original.notas[1].onset == 1.03
        assert original.notas[1].offset == 2.0

        # Ediciones
        assert ediciones == Ediciones(borrados=1, sustituciones=1)

    def test_varias_fusiones_no_consecutivas_se_resuelven(
        self, regla_fusión_proximidad
    ):
        """TODO: identificador del caso de prueba:
        Transcripción con más de un caso de fusión de notas resuelve todos ellos tras aplicar la regla."""
        notas = [
            Nota(64, onset=0.0, offset=1.0),
            Nota(64, onset=1.03, offset=2.0),
            Nota(60, onset=2.0, offset=3.0),
            Nota(64, onset=3.0, offset=4.0),
            Nota(64, onset=4.01, offset=5.0),
        ]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas, regla_fusión_proximidad, "audio_test"
        )

        # Comprobar que han ocurrido dos fusiones
        assert len(original.notas) == 5
        assert len(corregida.notas) == 3
        assert ediciones == Ediciones(borrados=2, sustituciones=2)

        # Primera fusión
        assert corregida.notas[0].offset == 2.0  # fusionada
        assert corregida.notas[1].offset == 3.0

        # Corregida tiene nuevo uid y apunta a uid original
        assert corregida.notas[0].uid_original == original.notas[0].uid
        assert corregida.notas[0].uid != original.notas[0].uid

        # No corregida mantiene su uid y no apunta a un uid_original
        assert corregida.notas[1].uid == original.notas[2].uid
        assert corregida.notas[1].uid_original == None

        # Segunda fusión
        assert corregida.notas[2].offset == 5.0  # fusionada
        assert corregida.notas[2].uid_original == original.notas[3].uid

        # Originales intactas
        assert original.notas[0].offset == 1.0
        assert original.notas[1].offset == 2.0
        assert original.notas[2].offset == 3.0
        assert original.notas[3].offset == 4.0
        assert original.notas[4].offset == 5.0

    def test_varias_fusiones_consecutivas_se_resuelven(self, regla_fusión_proximidad):
        """TODO: identificador del caso de prueba:
        Transcripción con fusión múltiple de notas la resuelve tras aplicar la regla."""
        notas = [
            Nota(64, onset=0.0, offset=1.0),
            Nota(64, onset=1.02, offset=2.0),
            Nota(64, onset=2.03, offset=3.0),
            Nota(64, onset=3.04, offset=4.0),
            Nota(60, onset=4.0, offset=5.0),
        ]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas, regla_fusión_proximidad, "audio_test"
        )

        # Comprobar que han ocurrido tres fusiones
        assert len(original.notas) == 5
        assert len(corregida.notas) == 2
        assert ediciones == Ediciones(borrados=3, sustituciones=1)

        # Fusión múltiple: fusionadas notas con índices 0,1,2 y 3
        assert corregida.notas[0].offset == 4.0
        assert corregida.notas[1].offset == 5.0

        # Corregida tiene nuevo uid y apunta al uid original
        assert corregida.notas[0].uid != original.notas[0].uid
        assert corregida.notas[0].uid_original == original.notas[0].uid

        # No corregida mantiene su uid y no apunta a un uid_original
        assert corregida.notas[1].uid == original.notas[4].uid
        assert corregida.notas[1].uid_original == None

        # Originales intactas
        assert original.notas[0].offset == 1.0
        assert original.notas[1].offset == 2.0
        assert original.notas[2].offset == 3.0
        assert original.notas[3].offset == 4.0
        assert original.notas[4].offset == 5.0

    def test_fusion_al_final_de_la_lista_se_resuelve(self, regla_fusión_proximidad):
        """TODO: identificador del caso de prueba:
        Transcripción con fusión de notas al final de la lista la resuelve tras aplicar la regla."""
        notas = [
            Nota(64, onset=0.0, offset=1.0),
            Nota(64, onset=1.5, offset=2.0),
            Nota(64, onset=2.5, offset=3.0),
            Nota(64, onset=3.04, offset=4.0),
        ]
        original, corregida, ediciones = self._crea_transcripción_y_aplica_regla(
            notas, regla_fusión_proximidad, "audio_test"
        )

        # Comprobar que ha ocurrido la fusión
        assert len(original.notas) == 4
        assert len(corregida.notas) == 3
        assert ediciones == Ediciones(borrados=1, sustituciones=1)

        # Fusionadas notas con índices 3 y 4
        assert corregida.notas[0].offset == 1.0
        assert corregida.notas[1].offset == 2.0
        assert corregida.notas[2].offset == 4.0

        # Corregida tiene nuevo uid y apunta al uid original
        assert corregida.notas[2].uid != original.notas[2].uid
        assert corregida.notas[2].uid_original == original.notas[2].uid

        # No corregida mantiene su uid y no apunta a un uid_original
        assert corregida.notas[0].uid == original.notas[0].uid
        assert corregida.notas[1].uid == original.notas[1].uid
        assert corregida.notas[0].uid_original == None
        assert corregida.notas[1].uid_original == None

        # Originales intactas
        assert original.notas[0].offset == 1.0
        assert original.notas[1].offset == 2.0

    def test_casos_especiales(self, regla_fusión_proximidad):
        """TODO: identificador del caso de prueba:
        Transcripción vacía (0 notas) y transcripción con 1 sola nota.
        Ambas permanecen intactas tras aplicar regla de fusión por proximidad."""
        self.asserts_casos_especiales(regla_fusión_proximidad, "audio_test")
