import argparse
import logging
import shlex
import shutil
import sys
from pathlib import Path

from src.config import cargar_config_yaml
from src.dominio.ejecucion_experimental import ArchivoProcesado, EjecucionExperimental
from src.dominio.transcripción import TranscripcionVacíaError
from src.etapas.adaptador_amt import (
    DEFAULT_ADAPTADOR_AMT,
    REGISTRO_ADAPTADORES,
    transcribir_audio,
)
from src.etapas.conversor_simbólico import convertir_formato
from src.etapas.corrector.corrector import corregir_transcripción
from src.etapas.evaluador import EvaluadorError, evaluar_transcripciones
from src.etapas.generador_informes import generar_informe
from src.etapas.gestor_entrada.excepciones_entrada import AudioValidationError
from src.etapas.gestor_entrada.gestor_entrada import cargar_audio

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = Path("config.yaml")
EXTENSION_REFMANUAL = ".csv"


def main(args: argparse.Namespace):

    # Configurar la ejecución

    config = cargar_config_yaml(DEFAULT_CONFIG, root_dir=Path("."))
    ejecucion = EjecucionExperimental(config=config)

    # Ejecución del comando seleccionado por CLI
    try:
        if args.evaluar:  # TODO: que admita directorios
            csv_ts_inicial = _validar_csv_parser(args.csv_ini, "--csv_ini")
            csv_ts_final = _validar_csv_parser(args.csv_final, "--csv_final")
            csv_referencia = _validar_csv_parser(args.ref, "--ref")
            evaluar(
                csv_ts_inicial,
                csv_ts_final,
                csv_referencia,
                ejecucion,
                ArchivoProcesado(Path("sin audio / solo evaluar (--evaluar)")),
            )
            generar_informe(ejecucion)
            return

        ruta_audio = _prep_ejecucion(args, ejecucion)

        if args.transcribir:
            for ruta_audio in _obtener_lista_audios(args.audio):
                try:
                    archivo = ArchivoProcesado(ruta_audio)
                    transcribir(args.amt, ejecucion, archivo)
                    ejecucion.archivos_procesados.append(archivo)

                except (
                    AudioValidationError,
                    FileNotFoundError,
                    ValueError,
                    TranscripcionVacíaError,
                ) as e:
                    ejecucion.errores_audio.registrar_omision(ruta_audio, e)
                    logger.critical(
                        "[PIPELINE] No se ha procesado '%s', motivo: %s", ruta_audio, e
                    )
                    continue

            generar_informe(ejecucion)
            return

        # --run o nada
        # Admitir lotes o archivos únicos
        pares = _emparejar_audios_con_ref_manual(
            dir_audios=args.audio, dir_referencias=args.ref, ejecucion=ejecucion
        )
        flujo_completo_lote(args.amt, pares, ejecucion)

        logger.info(
            "[PIPELINE] Canalización para el directorio %s completada", ruta_audio
        )
        logger.info("[PIPELINE] Finalizada ejecución experimental: %s", ejecucion.uuid)

    except (ValueError, FileNotFoundError) as e:
        parser.error(e)


def flujo_completo_lote(
    adaptador_AMT_nombre: str,
    pares: list[tuple[Path, Path | None]],
    ejecucion: EjecucionExperimental,
) -> None:
    for ruta_audio, ruta_referencia in pares:
        archivo = ArchivoProcesado(ruta_audio)
        try:
            flujo_completo_archivo(
                adaptador_amt_nombre=adaptador_AMT_nombre,
                ruta_refmanual=ruta_referencia,
                ejecucion=ejecucion,
                archivo=archivo,
            )
            ejecucion.archivos_procesados.append(archivo)
        except (
            AudioValidationError,
            FileNotFoundError,
            ValueError,
            TranscripcionVacíaError,
        ) as e:
            ejecucion.errores_audio.registrar_omision(ruta_audio, e)
            logger.critical(
                "[PIPELINE] No se ha finalizado el procesamiento de '%s', motivo: %s",
                ruta_audio,
                e,
            )
            continue
        except EvaluadorError as e:
            ejecucion.archivos_procesados.append(archivo)
            ejecucion.errores_referencia.registrar_omision(ruta_audio, e)
            logger.critical(
                "[PIPELINE] No se han evaluado las transcripciones de '%s', motivo: %s",
                ruta_audio,
                e,
            )
            continue

    # Etapa 6: Generación de informes
    generar_informe(ejecucion)


def flujo_completo_archivo(
    adaptador_amt_nombre: str,
    ruta_refmanual: Path | None,
    ejecucion: EjecucionExperimental,
    archivo: ArchivoProcesado,
):

    # Etapas 1 - 4
    ruta_ts_normalizada, ruta_ts_corregida = transcribir(
        adaptador_amt_nombre, ejecucion, archivo
    )

    # Etapa 5 - Evaluación (si existe refmanual)
    if ruta_refmanual is None:
        logger.warning(
            "[PIPELINE] '%s' omitido en evaluación (sin referencia manual).",
            archivo.nombre_archivo,
        )
        ejecucion.errores_referencia.registrar_omision(
            archivo.ruta_audio, "No se encontró referencia manual."
        )
        return

    evaluar(
        ruta_ts_normalizada,
        ruta_ts_corregida,
        ruta_refmanual,
        ejecucion,
        archivo,
    )


def transcribir(
    adaptador_amt_nombre: str,
    ejecucion: EjecucionExperimental,
    archivo: ArchivoProcesado,
) -> tuple[Path, Path]:
    """
    Returns:
        Tupla (ruta_ts_normalizada, ruta_ts_corregida)"""
    # Etapa 1: Carga y validación del archivo de audio

    cargar_audio(archivo.ruta_audio)

    # Etapa 2: Transcripción del audio con herramienta externa

    ts_inicial_ruta, adaptador_ts = transcribir_audio(
        archivo.ruta_audio, adaptador_amt_nombre, ejecucion
    )

    # Etapa 3: Conversión a formato interno

    ts_normalizada, ruta_ts_normalizada = convertir_formato(
        ts_inicial_ruta, adaptador_ts, ejecucion, archivo
    )

    # Etapa 4: Corrección de la transcripción inicial
    _ts_corregida, ruta_ts_corregida = corregir_transcripción(
        ts_normalizada, ejecucion, archivo
    )

    return ruta_ts_normalizada, ruta_ts_corregida


def evaluar(
    ruta_ts_inicial: Path,
    ruta_ts_corregida: Path,
    ruta_refmanual: Path,
    ejecucion: EjecucionExperimental,
    archivo: ArchivoProcesado,
):
    # Etapa 5: Generación de métricas
    evaluar_transcripciones(
        ruta_ts_inicial, ruta_ts_corregida, ruta_refmanual, ejecucion, archivo
    )


def _obtener_lista_audios(ruta: Path) -> list[Path]:
    """Devuelve una lista con los archivos (descarta directorios) ordenados por nombre."""
    if ruta.is_dir():
        return sorted(
            (audio for audio in ruta.iterdir() if not audio.is_dir()),
            key=lambda audio: audio.name,
        )
    return [ruta]


def _emparejar_audios_con_ref_manual(
    dir_audios: Path, dir_referencias: Path | None, ejecucion: EjecucionExperimental
) -> list[tuple[Path, Path | None]]:
    """Devuelve pares (ruta_audio, ruta_referencia | None) para un archivo o directorio."""

    archivos_audio = _obtener_lista_audios(dir_audios)
    pares: list[tuple[Path, Path | None]] = []

    # Si es lote de audios requiere directorio de referencias
    if dir_audios.is_dir() and dir_referencias and not dir_referencias.is_dir():
        parser.error("se requiere un directorio (--ref) para procesamiento en lote")

    for audio in archivos_audio:
        # Caso --ref es un único archivo
        if dir_referencias and dir_referencias.is_file():
            referencia = dir_referencias
        else:
            # Caso --ref es un directorio o es None (usa ruta base por defecto)
            dir_base = (
                dir_referencias if dir_referencias else ejecucion.config.dir_ref_manual
            )
            referencia = dir_base / Path(f"{audio.stem}{EXTENSION_REFMANUAL}")

        pares.append((audio, referencia if referencia.exists() else None))

    return pares


def _validar_csv_parser(ruta: Path, comando: str) -> Path:
    """Comprueba que el archivo CSV existe."""
    if ruta is None:
        parser.error(f"se requiere el archivo CSV ({comando}) ")
    if not ruta.is_file():
        raise FileNotFoundError(
            f"No se encontró el archivo CSV indicado ({comando}): {ruta}"
        )
    return ruta


def _prep_ejecucion(
    args: argparse.Namespace,
    ejecucion: EjecucionExperimental,
) -> Path:
    """Valida `audio`, registra el comando para la ejecución y devuelve el directorio de entrada."""
    if args.audio is None:
        parser.error("se requiere el argumento 'audio'")

    dir_audios = args.audio
    ejecucion.comando = shlex.join(sys.argv)

    _copiar_config_a_directorio_ejecucion(ejecucion)

    logger.info("[PIPELINE] Iniciando canalización para el directorio %s", dir_audios)
    return dir_audios


def _copiar_config_a_directorio_ejecucion(ejecucion: EjecucionExperimental):
    """Guardar copia exacta del `config.yaml` dentro del directorio de la ejecución.
    Facilita trazabilidad de experimentos."""

    ruta_ejecucion = Path(ejecucion.config.dir_base_experimentos, ejecucion.uuid)
    ruta_ejecucion.mkdir(parents=True, exist_ok=True)

    ruta_config = ejecucion.config.root_dir / DEFAULT_CONFIG
    # Copia archivo .yaml
    shutil.copy2(ruta_config, ruta_ejecucion)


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
        help="No transcribe. Compara transcripciones (--csv_ini) y (--csv_final) frente a referencia (--ref)",
    )
    grupo.add_argument("--run", action="store_true", help="Pipeline completa.")

    # Args
    parser.add_argument(
        "audio", type=Path, nargs="?", help="Archivo de audio o directorio de audios"
    )
    parser.add_argument(
        "--amt",
        default=DEFAULT_ADAPTADOR_AMT,
        choices=REGISTRO_ADAPTADORES.keys(),
        help="Selección del motor AMT",
    )
    parser.add_argument(
        "--csv_ini",
        type=Path,
        nargs="?",
        help="CSV de transcripción incial a evaluar (requerido en --evaluar)",
    )
    parser.add_argument(
        "--csv_final",
        type=Path,
        nargs="?",
        help="CSV de transcripción corregida a evaluar (requerido en --evaluar)",
    )
    parser.add_argument(
        "--ref",
        type=Path,
        nargs="?",
        help="CSV de referencia manual para evaluación (requerido en --evaluar)",
    )

    return parser


if __name__ == "__main__":
    parser = _make_parser()
    args = parser.parse_args()
    main(args)
