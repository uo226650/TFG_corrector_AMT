"""
Tests para el conversor simbólico (etapa 3).
Casos: TODO: identificador de los casos de prueba del documento TFG.
"""

import copy
import csv
from unittest.mock import MagicMock

import pytest

from src.dominio.ejecucion_experimental import ArchivoProcesado
from src.dominio.nota import Nota
from src.dominio.transcripción import TranscripcionVacíaError
from src.etapas.conversor_simbólico import convertir_formato


class TestConvertirFormato:
    """Flujo de conversión a formato interno."""

    def test_convertir_formato_ordena_y_asigna_ids(
        self, ejecucion_experimental, tmp_path, notas_escala
    ):
        """TODO: identificador del caso de prueba:
        Convertir_formato ordena por onset y desempata por altura (pitch).
        Asegura que los identificadores quedan numerados."""

        ts_inicial_ruta = tmp_path / "escala.csv"

        notas_input = copy.deepcopy(notas_escala)
        # Nueva nota pitch 59 tiene que ir antes que pitch 64 en onset 1.0
        nota_desempate = Nota(
            pitch=59, onset=1.0, offset=1.5, fuente="BasicPitch", confianza=0.95
        )
        notas_input.append(nota_desempate)
        notas_input.reverse()  # Desordena

        mock_adaptador = MagicMock()
        mock_adaptador.nombre = "BasicPitch"
        mock_adaptador.csv_a_notas.return_value = notas_input

        ts_normalizada, ruta_ts_normalizada = convertir_formato(
            ts_inicial_ruta,
            mock_adaptador,
            ejecucion_experimental,
            ArchivoProcesado(ruta_audio=ts_inicial_ruta),
        )

        assert len(ts_normalizada.notas) == 8
        notas_esperadas_pitch = [60, 62, 59, 64, 65, 67, 69, 71]
        assert [nota.pitch for nota in ts_normalizada.notas] == notas_esperadas_pitch

        for idx, nota in enumerate(ts_normalizada.notas):
            assert nota.identificador == idx + 1

        assert ruta_ts_normalizada.exists()
        assert ruta_ts_normalizada.is_file()

        with open(ruta_ts_normalizada, mode="r", encoding="utf-8") as f:
            filas = list(csv.DictReader(f))

        assert len(filas) == 8

        ids_csv_esperados = [str(id) for id in range(1, 9)]
        assert [fila["identificador"] for fila in filas] == ids_csv_esperados

    def test_convertir_formato_transcripcion_vacia_lanza_excepcion(
        self, ejecucion_experimental, tmp_path, caplog
    ):
        """TODO: identificador del caso de prueba:
        Convertir_formato lanza excepción si la transcripción inicial está vacía:
        lista de Notas contiene 0 eventos de nota.
        Detiene la función antes de crear carpetas."""

        ts_inicial_ruta = tmp_path / "vacia.csv"

        mock_adaptador = MagicMock()
        mock_adaptador.nombre = "BasicPitch"
        mock_adaptador.csv_a_notas.return_value = []

        with pytest.raises(TranscripcionVacíaError, match="no tiene eventos de nota"):
            ts_normalizada, ruta_ts_normalizada = convertir_formato(
                ts_inicial_ruta,
                mock_adaptador,
                ejecucion_experimental,
                ArchivoProcesado(ts_inicial_ruta),
            )

            assert len(ts_normalizada.notas) == 0
            assert not ruta_ts_normalizada.exists()

        with caplog.at_level("ERROR"):
            assert "contiene 0 notas válidas" in caplog.text

    def test_convertir_formato_exporta_csv_y_registra_log(
        self, ejecucion_experimental, tmp_path, notas_escala, caplog
    ):
        """TODO: identificador del caso de prueba:
        Convertir_formato exporta el csv en la ruta de salida: el fichero es correcto (aparecen todas las filas esperadas).
        El log registra las métricas que resumen la etapa."""

        ts_inicial_ruta = tmp_path / "escala.csv"
        notas_input = copy.deepcopy(notas_escala)

        mock_adaptador = MagicMock()
        mock_adaptador.nombre = "BasicPitch"
        mock_adaptador.csv_a_notas.return_value = notas_input

        with caplog.at_level("INFO"):
            _ts_normalizada, ruta_ts_normalizada = convertir_formato(
                ts_inicial_ruta,
                mock_adaptador,
                ejecucion_experimental,
                ArchivoProcesado(ts_inicial_ruta),
            )

            assert ruta_ts_normalizada.exists()

            filas_exportadas = (
                ruta_ts_normalizada.read_text(encoding="utf-8").strip().splitlines()
            )
            assert len(filas_exportadas) == 8  # 1 cabecera + 7 notas

        assert "Exportación completada" in caplog.text
        assert "Notas totales: 7" in caplog.text
        assert "Rango temporal: 0.00s - 4.00s" in caplog.text
        assert "Rango de pitch: 60 - 71 MIDI" in caplog.text
