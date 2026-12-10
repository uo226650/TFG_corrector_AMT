"""
Tests para el Adaptador AMT (etapa 2).
Casos: TODO: identificador de los casos de prueba del documento TFG.
"""

import csv
from unittest.mock import patch

import pytest

from src.config import GlobalConfig
from src.etapas.adaptador_amt import (
    DEFAULT_ADAPTADOR_AMT,
    REGISTRO_ADAPTADORES,
    AdaptadorBasicPitch,
    AdaptadorNoEncontradoError,
    _obtener_adaptador_amt,
    transcribir_audio,
)

# ─── Tests Unitarios ──────────────────────────────────────


class TestObtenerAdaptadorAmt:
    def test_nombre_válido_retorna_adaptador(self):
        """TODO: identificador del caso de prueba:
        'basic_pitch' retorna instancia de AdaptadorBasicPitch."""

        adaptador = _obtener_adaptador_amt("basic_pitch")
        assert isinstance(adaptador, AdaptadorBasicPitch)

    def test_nombre_mayúsculas_retorna_adaptador(self):
        """TODO: identificador del caso de prueba:
        El nombre se convierte a minúsculas."""

        adaptador = _obtener_adaptador_amt("Basic_Pitch")
        assert isinstance(adaptador, AdaptadorBasicPitch)
        assert adaptador.nombre == AdaptadorBasicPitch.nombre

    def test_nombre_inexistente_lanza_error(self):
        """TODO: identificador del caso de prueba:
        Nombre no registrado lanza AdaptadorNoEncontradoError."""

        with pytest.raises(AdaptadorNoEncontradoError) as exc_info:
            _obtener_adaptador_amt("adaptador_inexistente")
        assert "adaptador_inexistente" in str(exc_info.value)
        assert "basic_pitch" in str(exc_info.value)  # Adaptadores válidos


class TestRegistroAdaptadores:
    def test_registro_no_está_vacío(self):
        """TODO: identificador del caso de prueba:
        El registro tiene al menos un adaptador."""

        assert len(REGISTRO_ADAPTADORES) >= 1

    def test_registro_contiene_default(self):
        """TODO: identificador del caso de prueba:
        El adaptador por defecto está registrado."""

        assert DEFAULT_ADAPTADOR_AMT in REGISTRO_ADAPTADORES

    def test_default_es_basicpitch(self):
        """El default es 'basic_pitch'."""

        assert DEFAULT_ADAPTADOR_AMT == "basic_pitch"

    def test_adaptador_basicpitch_tiene_método_transcribir(self):
        """TODO: identificador del caso de prueba:
        AdaptadorBasicPitch tiene método transcribir."""

        assert hasattr(AdaptadorBasicPitch, "transcribir")
        assert callable(AdaptadorBasicPitch.transcribir)

    def test_adaptador_basicpitch_tiene_método_csv_a_ts(self):
        """TODO: identificador del caso de prueba:
        AdaptadorBasicPitch tiene método csv_a_ts."""

        assert hasattr(AdaptadorBasicPitch, "csv_a_notas")
        assert callable(AdaptadorBasicPitch.csv_a_notas)


# ─── Tests de Componente: transcribir_audio ───────────────────────────────────


class TestTranscribirAudio:
    """Flujo de transcripción automática (con mocks)."""

    @patch("src.etapas.adaptador_amt.predict_and_save")
    def test_transcribir_invoca_predict_and_save_retorna_ruta_csv(
        self, mock_predict_and_save, tmp_path
    ):

        config_test = GlobalConfig(root_dir=tmp_path)

        audio = config_test.ruta_audios / "test.wav"
        audio.parent.mkdir(parents=True, exist_ok=True)
        audio.touch()
        adaptador = AdaptadorBasicPitch()

        # Simula la creación del csv
        def side_effect(*args, **kwargs):
            salida = kwargs["output_directory"]
            stem = kwargs["audio_path_list"][0].stem
            archivo_salida = salida / f"{stem}_{adaptador.nombre}.csv"
            archivo_salida.parent.mkdir(parents=True, exist_ok=True)
            archivo_salida.touch()

        mock_predict_and_save.side_effect = side_effect

        ruta_salida = config_test.ruta_ts_inicial
        ruta_salida.mkdir()

        ruta_csv = adaptador.transcribir(audio, ruta_salida)

        mock_predict_and_save.assert_called_once()
        kwargs = mock_predict_and_save.call_args.kwargs

        assert kwargs.get("save_notes") is True
        assert kwargs.get("output_directory") == config_test.ruta_ts_inicial

        assert ruta_csv.exists()
        assert ruta_csv.name == "test_basic_pitch.csv"
        assert ruta_csv == config_test.ruta_ts_inicial / "test_basic_pitch.csv"

    @patch("src.etapas.adaptador_amt.predict_and_save")
    def test_transcribir_error_externo_lanza_warning(
        self, mock_predict_and_save, tmp_path, caplog
    ):
        config_test = GlobalConfig(root_dir=tmp_path)

        audio = config_test.ruta_audios / "test.wav"
        audio.parent.mkdir(parents=True, exist_ok=True)
        audio.touch()

        adaptador = AdaptadorBasicPitch()
        mock_predict_and_save.side_effect = RuntimeError("BasicPitch ERROR")

        # Genera el csv para evitar FileNotFoundError
        ruta_salida = config_test.ruta_ts_inicial
        ruta_salida.mkdir()
        (ruta_salida / "test_basic_pitch.csv").touch()

        with caplog.at_level("WARNING"):
            adaptador.transcribir(audio, ruta_salida)

        assert any(record.levelname == "WARNING" for record in caplog.records)
        assert caplog.records[0].name == "src.etapas.adaptador_amt"

    @patch("src.etapas.adaptador_amt.predict_and_save")
    def test_transcribir_adaptador_no_encontrado_usa_default(
        self, mock_predict_and_save, tmp_path, caplog
    ):
        """TODO: identificador del caso de prueba:
        Adaptador inexistente loguea CRITICAL y usa default."""

        audio_path = tmp_path / "test.wav"
        audio_path.write_bytes(b"fake audio")

        mock_predict_and_save.return_value = None

        _ruta, adaptador_usado = transcribir_audio(
            audio_path, "motor_inexistente", GlobalConfig()
        )

        # Verifica que log CRITICAL se genera con el error del adaptador no encontrado
        assert "no encontrado" in caplog.text
        assert any(record.levelname == "CRITICAL" for record in caplog.records)

        assert caplog.records[0].name == "src.etapas.adaptador_amt"
        assert DEFAULT_ADAPTADOR_AMT in caplog.text
        assert (
            adaptador_usado.nombre == REGISTRO_ADAPTADORES[DEFAULT_ADAPTADOR_AMT].nombre
        )

    def test_transcribir_csv_no_generado_lanza_FileNotFoundError(
        self, audio_corrupto, caplog
    ):
        """TODO: identificador del caso de prueba:
        Si BasicPitch no genera CSV, se produce una excepción FileNotFoundError."""

        with pytest.raises(FileNotFoundError):
            transcribir_audio(audio_corrupto, "basicpitch", GlobalConfig())

        assert "CRITICAL" in caplog.text
        assert "no generó" in caplog.text
        assert caplog.records[0].name == "src.etapas.adaptador_amt"


class TestCSVaNotas:
    """Conversión de archivos CSV a objetos Nota."""

    def test_csv_a_notas_mapea_todas_las_filas(self, config_test):
        """TODO: identificador del caso de prueba:
        Una transcripción inicial válida mapea cada fila de datos a un objeto Nota del dominio."""

        ts_inicial_ruta = config_test.ruta_ts_inicial / "transcripcion.csv"

        cabecera = ["start_time_s", "end_time_s", "pitch_midi", "velocity"]
        eventos = [
            ["0.0", "1.0", "60", "71"],
            ["0.5", "1.5", "62", "72"],
            ["1.0", "2.0", "64", "73"],
        ]

        with open(ts_inicial_ruta, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(cabecera)
            writer.writerows(eventos)

        adaptador = AdaptadorBasicPitch()

        notas = adaptador.csv_a_notas(ts_inicial_ruta)

        assert len(notas) == 3  # BUG CORREGIDO

        # Valida primera nota
        primera_nota = notas[0]
        assert primera_nota.pitch == 60
        assert primera_nota.onset == pytest.approx(0.0)
        assert primera_nota.offset == pytest.approx(1.0)
        assert primera_nota.intensidad == 71
        assert primera_nota.fuente == "basic_pitch"

        # Valida segunda nota
        segunda_nota = notas[1]
        assert segunda_nota.pitch == 62
        assert segunda_nota.onset == pytest.approx(0.5)
        assert segunda_nota.offset == pytest.approx(1.5)
        assert segunda_nota.intensidad == 72
        assert segunda_nota.fuente == "basic_pitch"

        # Valida tercera nota
        tercera_nota = notas[2]
        assert tercera_nota.pitch == 64
        assert tercera_nota.onset == pytest.approx(1.0)
        assert tercera_nota.offset == pytest.approx(2.0)
        assert tercera_nota.intensidad == 73
        assert tercera_nota.fuente == "basic_pitch"

    def test_csv_a_notas_descarta_fila_invalida_por_ValueError(
        self, config_test, caplog
    ):
        """TODO: identificador del caso de prueba:
        Si la transcripción inicial contiene filas inválidas
        por ValueError se descarta esa fila y se loguea un warning."""

        ts_inicial_ruta = config_test.ruta_ts_inicial / "transcripcion_con_errores.csv"

        cabecera = ["start_time_s", "end_time_s", "pitch_midi", "velocity"]
        eventos = [
            ["0.0", "1.0", "60", "73"],  # Nota válida
            [
                "0.5",
                "1.5",
                "invalido",
            ],  # ValueError en el pitch
            ["1.0", "2.0", "64", "73"],  # Nota válida
        ]

        with open(ts_inicial_ruta, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(cabecera)
            writer.writerows(eventos)

        adaptador = AdaptadorBasicPitch()

        with caplog.at_level("WARNING"):
            notas = adaptador.csv_a_notas(ts_inicial_ruta)

        # Se procesan 2 de las 3 notas del csv
        assert len(notas) == 2
        assert notas[0].pitch == 60
        assert notas[1].pitch == 64

        assert "Descartada Fila[3]" in caplog.text
        assert caplog.records[0].levelname == "WARNING"

    def test_csv_descarta_filas_invalidas_por_TypeError_y_NotaValidationError(
        self, config_test, caplog
    ):
        """TODO: identificador del caso de prueba:
        Si la transcripción inicial contiene filas inválidas
        por ausencia de campos (TypeError) o valores incorrectos (NotaValidationError)
        se descarta esa fila y se loguea un warning."""

        ts_inicial_ruta = config_test.ruta_ts_inicial / "transcripción_con_errores.csv"

        cabecera = ["start_time_s", "end_time_s", "pitch_midi", "velocity"]
        eventos = [
            ["0.0", "1.0", "60", "80"],  # Válida
            ["2.0", "3.0", "62"],  # velocity=None (TypeError)
            ["4.0", "3.5", "64", "90"],  # offset <= onset (NotaValidationError)
            ["5.0", "6.0", "65", "100"],  # Válida
        ]

        with open(ts_inicial_ruta, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(cabecera)
            writer.writerows(eventos)

        adaptador = AdaptadorBasicPitch()
        with caplog.at_level("WARNING"):
            notas = adaptador.csv_a_notas(ts_inicial_ruta)

        # Se procesan 2 de las 4 notas del csv
        assert len(notas) == 2
        assert notas[0].pitch == 60
        assert notas[1].pitch == 65

        # Se registran los descartes
        assert len(caplog.records) == 2
        assert "Descartada Fila[3]" in caplog.records[0].message
        assert "Descartada Fila[4]" in caplog.records[1].message

    def test_csv_a_notas_vacio_registra_advertencia_y_devuelve_lista_vacia(
        self, config_test, caplog
    ):
        ts_inicial_ruta = config_test.ruta_ts_inicial / "vacio.csv"
        ts_inicial_ruta.touch()

        adaptador = AdaptadorBasicPitch()

        with caplog.at_level("WARNING"):
            notas = adaptador.csv_a_notas(ts_inicial_ruta)

        assert notas == []
        assert "El archivo CSV está vacío" in caplog.text

    def test_csv_cabecera_incompleta_lanza_excepcion_y_devuelve_lista_vacia(
        self, config_test, caplog
    ):
        ts_inicial_ruta = config_test.ruta_ts_inicial / "cabecera_invalida.csv"
        # Falta la columna 'velocity'
        ts_inicial_ruta.write_text(
            "start_time_s,end_time_s,pitch_midi\n0.0,1.0,60\n", encoding="utf-8"
        )
        adaptador = AdaptadorBasicPitch()

        with pytest.raises(ValueError):
            notas = adaptador.csv_a_notas(ts_inicial_ruta)
            assert notas == []

        with caplog.at_level("ERROR"):
            assert "Cabecera inválida" in caplog.text
            assert "velocity" in caplog.text
