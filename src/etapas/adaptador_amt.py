"""
Etapa 2. Adaptador AMT
Encapsula la herramienta externa AMT.

Solicita y proporciona la transcripción inicial de un audio vocal monofónico.
"""

import csv
import logging
from pathlib import Path
from typing import Protocol

from basic_pitch import ICASSP_2022_MODEL_PATH
from basic_pitch.inference import predict_and_save

from logger_config import capturar_prints
from src.dominio.ejecucion_experimental import EjecucionExperimental
from src.dominio.nota import Nota, reiniciar_contador_nota

DEFAULT_ADAPTADOR_AMT = "basic_pitch"
COLUMNAS_OBLIGATORIAS_BP = {"start_time_s", "end_time_s", "pitch_midi", "velocity"}

# Crea logger para el adaptador AMT externo
logger = logging.getLogger(__name__)


class AdaptadorNoEncontradoError(Exception):
    """Se lanza cuando el nombre del adaptador no está registrado."""


class AdaptadorAMT(Protocol):
    """Protocolo para los diferentes modelos de Transcripción Musical Automática (AMT).

    Define la interfaz que debe implementar todo adaptador.

    Attributes:
        nombre: Identifica el adaptador por su nombre único"""

    nombre: str

    # Strategy
    def transcribir(self, ruta_audio: Path, ruta_salida: Path) -> Path:
        """Transcribe un archivo de audio a una representación simbólica.

        Args:
            ruta_audio: Ruta al archivo de audio de entrada.
            ruta_salida: Directorio donde se guarda la transcripción automática.

        Returns:
            ruta_csv: Ruta al archivo de la transcripción generada."""

    # Adapter
    def csv_a_notas(self, ruta_csv: Path) -> list[Nota]:
        """Convierte el CSV con la transcripción inicial a la estructura normalizada interna retornando una secuencia de notas.

        Args:
            ruta_csv: Ruta al archivo de la transcripción inicial.

        Returns:
            notas: lista de eventos de Nota."""


class AdaptadorBasicPitch:
    """Adaptador para el modelo Basic Pitch."""

    nombre = "basic_pitch"

    def transcribir(self, ruta_audio: Path, ruta_salida: Path) -> Path:

        try:
            with capturar_prints(logger, f"[{self.nombre}]"):
                predict_and_save(
                    audio_path_list=[ruta_audio],
                    output_directory=ruta_salida,
                    save_midi=False,  # Cambiar a True (Requisito sistema: RTranscripciónInicial)
                    sonify_midi=False,
                    save_model_outputs=False,  # Para guardar el .npz
                    save_notes=True,  # Para guardar el .csv
                    model_or_model_path=ICASSP_2022_MODEL_PATH,
                )
        except Exception as e:
            logger.warning("[ADAPTADOR_AMT] %s ha lanzado: %s", self.nombre, e)

        # Carga la ruta del csv generado
        stem = ruta_audio.stem
        ruta_csv = ruta_salida / f"{stem}_{self.nombre}.csv"

        # Verifica que existe
        if not ruta_csv.exists():
            raise FileNotFoundError(
                f"Basic Pitch no generó el csv: {ruta_csv}"
            )  # para test usar predict_save con save_notes=False

        return ruta_csv

    def csv_a_notas(self, ruta_csv: Path) -> list[Nota]:

        with open(ruta_csv, newline="", encoding="utf-8") as ts_inicial:
            notas = []
            reiniciar_contador_nota()
            reader = csv.DictReader(ts_inicial)

            # Validaciones
            if not reader.fieldnames:
                logger.warning("[CONVERSOR] El archivo CSV está vacío: %s", ruta_csv)
                return notas

            columnas_faltantes = COLUMNAS_OBLIGATORIAS_BP - set(reader.fieldnames)
            if columnas_faltantes:
                logger.error(
                    "[CONVERSOR] Cabecera inválida en CSV '%s'. Faltan columnas: %s ",
                    ruta_csv,
                    ", ".join(columnas_faltantes),
                )
                raise ValueError(
                    f"Cabecera CSV inválida. Columnas encontradas: {reader.fieldnames}"
                )

            # Procesamiento
            for num, row in enumerate(reader, start=2):
                try:
                    start_time = float(row["start_time_s"])
                    end_time = float(row["end_time_s"])
                    pitch_midi = int(row["pitch_midi"])
                    velocity = int(
                        row["velocity"]
                    )  # En BasicPith este valor se calcula como: velocity=int(np.round(127 * amplitude))

                    notas.append(
                        Nota(
                            pitch=pitch_midi,
                            onset=start_time,
                            offset=end_time,
                            fuente=self.nombre,
                            intensidad=velocity,
                        )
                    )
                except (ValueError, TypeError) as e:
                    logger.warning(
                        "[CONVERSOR] \nDescartada Fila[%d] raw=%s \nMotivo: %s",
                        num,
                        row,
                        e,
                    )
        return notas


# class AdaptadorOtroAMT:
#     nombre = "otroAMT"

#     def transcribir(self, ruta_audio: Path, ruta_salida: Path) -> Transcripción:
#         { lógica del nuevo AMT }


REGISTRO_ADAPTADORES = {
    "basic_pitch": AdaptadorBasicPitch()
    # "nuevoAMT": AdaptadorOtroAMT(),
}


def _obtener_adaptador_amt(nombre: str) -> AdaptadorAMT:
    """
    Factoría que obtiene un adaptador AMT registrado por su nombre.

    Args:
        nombre: Nombre del adaptador.

    Raises:
        AdaptadorNoEncontradoError: Si el nombre no está registrado en REGISTRO_ADAPTADORES.
    """
    try:
        adaptador = REGISTRO_ADAPTADORES[nombre.lower()]
    except KeyError:
        adaptadores_validos = ",".join(REGISTRO_ADAPTADORES.keys())
        raise AdaptadorNoEncontradoError(
            f"[ADAPTADOR_AMT] Adaptador '{nombre}' no encontrado. Válidos: {adaptadores_validos}"
        )

    return adaptador


def transcribir_audio(
    ruta_archivo: Path, adaptador: str, ejecucion: EjecucionExperimental
):
    """
    Transcribe el archivo de entrada:

        - Verifica la existencia del adaptador AMT. En caso de no encontrar el adaptador solicitado utiliza el adaptador por defecto.
        - Solicita la transcripción automática.

    Args:
        ruta: Ruta al archivo de audio.
        adaptador: Nombre de la herramienta AMT a utilizar.
        ejecucion: configuración de entrada, ediciones y  métricas asociadas a esta ejecución.

    Returns:
        ts_inicial_ruta: Directorio del archivo que contiene la transcripción automática inicial cruda.
        adaptador_amt: Nombre de la herramienta AMT que ha proporcionado esa transcripción ts_incial.
    """

    logger.info("[ADAPTADOR_AMT] Transcribiendo con AMT externa")

    try:
        adaptador_amt = _obtener_adaptador_amt(adaptador)
    except AdaptadorNoEncontradoError as e:
        logger.critical(e)
        adaptador_amt = REGISTRO_ADAPTADORES[DEFAULT_ADAPTADOR_AMT]  # default
        logger.info(
            "[ADAPTADOR_AMT] Ejecutando adaptador por defecto: %s",
            adaptador_amt.nombre,
        )

    # Directorio para guardar la salida
    ts_dirname = (
        ejecucion.config.ruta_base_experimentos
        / ejecucion.uuid
        / ejecucion.config.ruta_ts_inicial
    )
    ts_dirname.mkdir(parents=True, exist_ok=True)

    try:
        ts_inicial_ruta = adaptador_amt.transcribir(ruta_archivo, ts_dirname)
        return ts_inicial_ruta, adaptador_amt
    except FileNotFoundError as e:
        logger.critical("[ADAPTADOR_AMT] %s.", e)
        logger.critical("Detenido el proceso de transcripción")
        raise FileNotFoundError(e)
