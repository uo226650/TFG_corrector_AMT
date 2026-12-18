"""
Fixtures globales para todos los tests del proyecto.
Genera archivos de audio de forma programática, garantizando reproducibilidad.
"""

from enum import Enum
from unittest.mock import MagicMock

import numpy as np
import pytest
import soundfile as sf

from src.config import GlobalConfig
from src.dominio.nota import Nota, reiniciar_contador_nota
from src.dominio.transcripción import Transcripción
from src.etapas.corrector.corrector import (
    ReglaFiltradoDuraciónMinima,
    ReglaSupresionArmonicos,
)
from src.etapas.corrector.r_eliminacion_solapamientos import (
    ReglaEliminaciónSolapamientos,
)
from src.etapas.corrector.r_fusion_proximidad import ReglaFusiónPorProximidad
from src.etapas.gestor_entrada.validadores_entrada import (
    FORMATOS_SOPORTADOS,
    MAX_DURACION,
    MIN_DURACION,
    SR,
)

FORMATOS_GENERABLES = [f for f in FORMATOS_SOPORTADOS if f != "M4A"]


class TipoAudio(Enum):
    VALIDO = "valido"
    CORTO = "corto"
    LARGO = "largo"
    SILENCIOSO = "silencioso"


def _factory_audio_duración(tipo: TipoAudio):
    """Genera audio con tono 440Hz, frecuencia de muestreo 22050Hz
    y duración variable (determinada por argumento)."""
    duraciones = {
        TipoAudio.VALIDO: (MIN_DURACION + MAX_DURACION) / 2,
        TipoAudio.CORTO: MIN_DURACION / 2,
        TipoAudio.LARGO: MAX_DURACION * 2,
        TipoAudio.SILENCIOSO: (MIN_DURACION + MAX_DURACION) / 2,
    }

    audio_duración = duraciones[tipo]
    num_muestras = int(SR * audio_duración)

    if tipo == TipoAudio.VALIDO:
        t = np.linspace(0, audio_duración, num_muestras, endpoint=False)
        audio = 0.5 * np.sin(2 * np.pi * 440 * t)
    elif tipo == TipoAudio.CORTO or tipo == TipoAudio.SILENCIOSO:
        audio = np.zeros(num_muestras)
    elif tipo == TipoAudio.LARGO:
        audio = np.random.randn(num_muestras) * 0.1

    return audio.astype(np.float32)


def _factory_audio_formato(tmp_path, audio, formato: str, nombre: str):
    """Escribe archivos de audio en distintos formatos"""
    path = tmp_path / f"{nombre}.{formato}"
    try:
        sf.write(path, audio, SR, format=formato.upper())
    except RuntimeError as e:
        pytest.skip(f"Formato {formato} no soportado: {e}")
    return path


######### ────────── Fixtures de Audio ────────── #############

#############################################
###     Fixtures de Audio VALIDO         ####
#############################################


# ── Audio en distintos FORMATOS, duración VÁLIDA ──#
@pytest.fixture(scope="session", params=FORMATOS_GENERABLES)
def audio_formatos_soportados(request, tmp_path_factory):
    """Audio con tono 440Hz, frecuencia de muestreo 22050Hz
    y duración 2 seg y formato soportado"""
    tmp = tmp_path_factory.mktemp("formatos")
    audio = _factory_audio_duración(TipoAudio.VALIDO)
    return _factory_audio_formato(tmp, audio, request.param, "valido")


@pytest.fixture
def audio_m4a_renombrado(tmp_path):
    """El sistema soporta m4a pero soundfile no puede crearlo (solo lee, no escribe).
    Para test se crea un wav renombrado a m4a con el fin de no añadir nuevas dependencias"""

    path = tmp_path / "testRenombrado.m4a"
    audio = _factory_audio_duración(TipoAudio.VALIDO)
    try:
        sf.write(path, audio, SR, format="WAV")
    except RuntimeError as e:
        pytest.skip(f"Formato no soportado: {e}")
    return path


#############################################
###     Fixtures de Audio ERROR          ####
#############################################


# ── ERROR de Audio en distintos FORMATOS, duración VÁLIDA ──#
@pytest.fixture(scope="session", params=["aiff", "voc", "avr"])
def audio_formatos_no_soportados(request, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("formatos")
    audio = _factory_audio_duración(TipoAudio.VALIDO)
    return _factory_audio_formato(tmp, audio, request.param, "valido")


# ── ERROR de DURACIÓN del Audio, formato VÁLIDO ──#
@pytest.fixture
def audio_corto(tmp_path_factory):
    """WAV de 0.1s (por debajo del mínimo de 0.5s)."""
    tmp = tmp_path_factory.mktemp("audio")
    audio = _factory_audio_duración(TipoAudio.CORTO)
    return _factory_audio_formato(tmp, audio, "wav", "corto")


@pytest.fixture
def audio_largo(tmp_path_factory):
    """WAV de 180s (supera límite por defecto de 120s)."""
    tmp = tmp_path_factory.mktemp("audio")
    audio = _factory_audio_duración(TipoAudio.LARGO)
    return _factory_audio_formato(tmp, audio, "wav", "largo")


# ── ERROR de CONTENIDO del Audio, formato y duración VÁLIDOS ──#
@pytest.fixture
def audio_silencioso(tmp_path_factory):
    """WAV de 2s completamente silencioso (amplitud 0)."""
    tmp = tmp_path_factory.mktemp("audio")
    audio = _factory_audio_duración(TipoAudio.SILENCIOSO)
    return _factory_audio_formato(tmp, audio, "wav", "silencioso")


@pytest.fixture
def audio_corrupto(tmp_path):
    """Archivo con extensión .wav pero contenido de texto."""
    ruta = tmp_path / "test_corrupto.wav"
    ruta.write_text("esto no es un audio wav")
    return ruta


@pytest.fixture
def archivo_no_audio(tmp_path):
    """Archivo de texto plano."""
    ruta = tmp_path / "texto.txt"
    ruta.write_text("contenido de texto")
    return ruta


######### ────────── Fixtures de Dominio ────────── #############


@pytest.fixture
def nota_válida():
    """Nota Do4 (MIDI 60) de 0.5s de duración."""
    return Nota(
        pitch=60,
        onset=0.0,
        offset=0.5,
        fuente="BasicPitch",
        confianza=0.9,
        observaciones="test",
    )


@pytest.fixture
def notas_escala():
    """7 notas representando escala Do-Re-Mi-Fa-Sol-La-Si."""
    return [
        Nota(60, 0.0, 0.5, "BasicPitch", 0.90),
        Nota(62, 0.5, 1.0, "BasicPitch", 0.88),
        Nota(64, 1.0, 1.5, "BasicPitch", 0.92),
        Nota(65, 1.5, 2.0, "BasicPitch", 0.87),
        Nota(67, 2.0, 2.5, "BasicPitch", 0.91),
        Nota(69, 2.5, 3.0, "BasicPitch", 0.92),
        Nota(71, 3.5, 4.0, "BasicPitch", 0.87),
    ]


@pytest.fixture
def transcripción_escala_válida(notas_escala):
    """Transcripción con 7 notas de escala."""
    return Transcripción(notas=notas_escala)


######### ────────── Fixtures de Reglas ────────── #############


@pytest.fixture(scope="session")
def regla_eliminación_solapamientos():
    return ReglaEliminaciónSolapamientos({})


@pytest.fixture(scope="session")
def regla_fusión_proximidad():
    return ReglaFusiónPorProximidad({})


@pytest.fixture(scope="session")
def regla_supresion_armonicos():
    return ReglaSupresionArmonicos({})


@pytest.fixture(scope="session")
def regla_filtrado_espurias():
    return ReglaFiltradoDuraciónMinima({})


######### ────────── Fixtures de Configuración ────────── #############


@pytest.fixture
def ejecucion_experimental(config_test):
    mock = MagicMock()
    mock.config = config_test
    return mock


@pytest.fixture
def config_test(tmp_path):
    config = GlobalConfig(root_dir=tmp_path)
    config.ruta_ts_inicial.mkdir(parents=True, exist_ok=True)
    return config
