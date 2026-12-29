from dataclasses import replace

from src.dominio.ejecucion_experimental import Ediciones
from src.dominio.transcripción import Transcripción

INTERVALOS_ARMONICOS = {12, 19, 24}  # 8ª, 8ª+5ª, doble octava
UMBRAL_RELATIVO = 0.60  # descartar si intensidad < 60 % de la fundamental
SOLAPE_MINIMO = 0.05  # evita matar saltos de octava en legato


class ReglaSupresionArmonicos:
    """Elimina notas simultáneas con menor intensidad sospechosas de ser armónicos de la frecuencia fundamental."""

    nombre = "supresion_armonicos"

    def __init__(self, config: dict | None):
        self.min_solape = float(config.get("min_solape", SOLAPE_MINIMO))
        self.umbral_intensidad = int(
            config.get("rel_umbral_intensidad", UMBRAL_RELATIVO)
        )
        self.intervalos_armonicos = tuple[int, ...](
            config.get("inter_armonicos", INTERVALOS_ARMONICOS)
        )

    def aplicar(self, transcripción: Transcripción) -> tuple[Transcripción, Ediciones]:
        """Elimina notas que son armónicos de otra nota simultánea más intensa."""
        conservadas = []
        for candidata in transcripción.notas:
            es_armonico = False
            for fundamental in transcripción.notas:
                if fundamental.onset >= candidata.offset - SOLAPE_MINIMO:
                    break

                if fundamental is candidata:
                    continue
                solape = min(candidata.offset, fundamental.offset) - max(
                    candidata.onset, fundamental.onset
                )
                if (
                    candidata.pitch - fundamental.pitch
                    in INTERVALOS_ARMONICOS  # a intervalo armónico por encima
                    and solape > SOLAPE_MINIMO  # suenan realmente a la vez
                    and candidata.intensidad < UMBRAL_RELATIVO * fundamental.intensidad
                ):  # y es claramente más débil
                    es_armonico = True
                    break
            if not es_armonico:
                conservadas.append(candidata)

        borrados = transcripción.num_notas - len(conservadas)
        ediciones = Ediciones(borrados=borrados)

        return replace(transcripción, notas=conservadas), ediciones
