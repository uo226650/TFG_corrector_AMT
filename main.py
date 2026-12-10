import argparse
import logging
import sys
from pathlib import Path

from src.config import cargar_config_yaml
from src.dominio.ejecucion_experimental import EjecucionExperimental
from src.dominio.transcripción import TranscripcionVacíaError, Transcripción
from src.etapas.adaptador_amt import (
    DEFAULT_ADAPTADOR_AMT,
    REGISTRO_ADAPTADORES,
    transcribir_audio,
)
from src.etapas.conversor_simbólico import convertir_formato
from src.etapas.corrector.corrector import corregir_transcripción
from src.etapas.evaluador import evaluar_transcripciones
from src.etapas.generador_informes import generar_informe
from src.etapas.gestor_entrada.excepciones_entrada import AudioValidationError
from src.etapas.gestor_entrada.gestor_entrada import cargar_audio

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = Path("config.yaml")


def main(args: argparse.Namespace):

    # Configurar la ejecución

    config = cargar_config_yaml(DEFAULT_CONFIG, root_dir=Path("."))
    ejecucion = EjecucionExperimental(config=config)

    # Ejecución del comando seleccionado por CLI
    try:
        if args.evaluar:
            csv_transcripcion = _validar_csv(args.csv, "--csv")
            csv_referencia = _validar_csv(args.ref, "--ref")
            evaluar(csv_transcripcion, csv_referencia, ejecucion)
            return

        ruta_audio = _prep_ejecucion(args, ejecucion)

        if args.transcribir:
            transcribir(args.audio, args.amt, ejecucion)
            return

        # --run o nada
        csv_referencia = _validar_csv(args.ref, "--ref")
        flujo_completo(ruta_audio, args.amt, csv_referencia, ejecucion)

        logger.info("[PIPELINE] Canalización completada sin paradas")

    except (ValueError, FileNotFoundError) as e:
        parser.error(e)


def flujo_completo(
    ruta_audio: Path,
    adaptador_amt_nombre: str,
    ruta_refmanual: Path,
    ejecucion: EjecucionExperimental,
):
    ts_inicial_normalizada, ts_corregida = transcribir(
        ruta_audio, adaptador_amt_nombre, ejecucion
    )

    ruta_ts_corregida = Path(
        f"{ejecucion.config.dir_ts_corregida}/{ejecucion.nombre_archivo_audio}_{adaptador_amt_nombre}.csv"
    )

    ruta_ts_inicial_normalizada = Path(
        f"{ejecucion.config.dir_ts_normalizada}/{adaptador_amt_nombre}/{ejecucion.nombre_archivo_audio}_{adaptador_amt_nombre}.csv"
    )

    evaluar(ruta_ts_corregida, ruta_refmanual, ejecucion)


def transcribir(
    ruta_audio: Path,
    adaptador_amt_nombre: str,
    ejecucion: EjecucionExperimental,
) -> tuple[Path, Path]:
    """
    Returns:
        Tupla (ruta_ts_normalizada, ruta_ts_corregida)"""
    # Etapa 1: Carga y validación del archivo de audio
    try:
        cargar_audio(Path(ruta_audio))
    except AudioValidationError as e:
        logger.critical("[PIPELINE] %s", e)
        sys.exit(1)  # Salida controlada, no se puede continuar con la canalización

    # Etapa 2: Transcripción del audio con herramienta externa
    try:
        ts_inicial_ruta, adaptador_ts = transcribir_audio(
            Path(ruta_audio), adaptador_amt_nombre, ejecucion.config
        )
    except (FileNotFoundError, ValueError) as e:
        logger.critical("[PIPELINE] %s", e)
        sys.exit(1)  # Salida controlada, no se puede continuar con la canalización

    # Etapa 3: Conversión a formato interno
    try:
        ts_normalizada, ruta_ts_normalizada = convertir_formato(
            ts_inicial_ruta, adaptador_ts, ejecucion.config
        )
    except TranscripcionVacíaError as e:
        logger.critical("[PIPELINE] %s", e)
        sys.exit(1)  # Cambiar si se procesan lotes

    # Etapa 4: Corrección de la transcripción inicial
    ts_corregida, ruta_ts_corregida = corregir_transcripción(ts_normalizada, ejecucion)

    return ruta_ts_normalizada, ruta_ts_corregida


def evaluar(
    ruta_transcripcion: Path, ruta_refmanual: Path, ejecucion: EjecucionExperimental
):
    # Etapa 5: Generación de métricas
    evaluar_transcripciones(ruta_transcripcion, ruta_refmanual, ejecucion)

    # Etapa 6: Generación de informes
    generar_informe(ejecucion)


def _validar_csv(ruta: Path, comando: str) -> Path:
    """Comprueba que el archivo CSV existe."""
    if ruta is None:
        raise ValueError(f"Falta el archivo CSV requerido ({comando}).")
    if not ruta.is_file():
        raise FileNotFoundError(
            f"No se encontró el archivo CSV indicado ({comando}): {ruta}"
        )
    return ruta


def _prep_ejecucion(
    args: argparse.Namespace,
    ejecucion: EjecucionExperimental,
) -> Path:
    """Valida `audio`, registra el nombre para la ejecución y lo devuelve."""
    if args.audio is None:
        parser.error("se requiere el argumento 'audio'")

    ruta_audio = args.audio
    ejecucion.nombre_archivo_audio = ruta_audio.stem
    logger.info("[PIPELINE] Iniciando canalización para el archivo %s", ruta_audio)
    return ruta_audio


def _make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Canalización de transcripción de audio y su corrección. \nUsa --run (ejecución de principio a fin) --transcribir o --evaluar"
    )
    grupo = parser.add_mutually_exclusive_group()  # (required=True)

    # Comandos
    grupo.add_argument(
        "--transcribir", action="store_true", help="Solo transcribir audio"
    )
    grupo.add_argument(
        "--evaluar",
        action="store_true",
        help="Solo evaluar transcripción (--csv) frente a referencia (--ref)",
    )
    grupo.add_argument("--run", action="store_true", help="Pipeline completa")

    # Args
    parser.add_argument("audio", type=Path, nargs="?", help="Archivo de audio")
    parser.add_argument(
        "--amt",
        default=DEFAULT_ADAPTADOR_AMT,
        choices=REGISTRO_ADAPTADORES.keys(),
        help="Selección del motor AMT",
    )
    parser.add_argument(
        "--csv",
        type=Path,
        nargs="?",
        help="CSV de transcripción a evaluar (requerido en --evaluar)",
    )
    parser.add_argument(
        "--ref",
        type=Path,
        help="CSV de referencia manual para evaluación (requerido para el flujo completo y en --evaluar)",
    )

    return parser


if __name__ == "__main__":
    parser = _make_parser()
    args = parser.parse_args()
    main(args)
