
# Evaluación y corrección automática de transcripciones melódicas de canto monofónico
### Autor
Rocío Cenador Martínez

## Descripción
Evaluación y corrección automática de transcripciones melódicas de canto monofónico.

## Instalación
Este proyecto usa [uv] para dependencias

Requiere Python 3.10

```
git clone https://github.com/uo226650/TFG_corrector_AMT.git
cd vocal_amt_corrector
uv sync
```
## Uso

### Command Line Tool

Interfaz por línea de comandos. Para transcribir, corregir y evaluar una transcripción de un audio `<ruta-archivo-audio>` contra una referencia `<ruta-referencia-manual>`:

```
uv run python main.py  <ruta-archivo-audio> --ref <ruta-referencia-manual>
```

Ejemplo: 
```
uv run python main.py data/audio/melodía.mp3 --ref data/ref_manual/melodía.csv
```

#### Herramienta AMT
Opcionalmente se puede escoger el motor AMT a utilizar
-  `--amt` para especificar qué herramienta externa AMT utilizar de las soportadas (herramienta por defecto si no se incluye el argumento).

Ejemplo: 
```
uv run python main.py data/audio/melodía.mp3 --amt madmom --ref data/ref_manual/melodía.csv
```

#### Etapas a ejecutar

Opcionalmente se podrán incluir las siguientes flags para ejecutar etapas específicas de la pipeline por separado:

* **`--transcribir`** para ejecutar únicamente la transcripción de un audio. Requiere `audio`
* **`--evaluar`** para ejecutar únicamente el evaluador.  Requiere `--csv_ini`, `--csv_final` y `--ref`; no requiere `audio`
* **`--run`** para ejecutar la pipeline completa (comportamiento por defecto si no se incluye ningún comando). Requiere `--ref` y `audio`


Si no se indica un comando explícito (`--transcribir` o `--evaluar`) el sistema ejecuta el flujo completo por defecto.

Argumentos:

* **`--csv_ini`**: Ruta al CSV que contiene la transcripción inicial a evaluar (requerido en `--evaluar`).
* **`--csv_final`**: Ruta al CSV que contiene la transcripción final a evaluar (requerido en `--evaluar`).
* **`--ref`**: Ruta al CSV de referencia manual (requerido en el flujo completo/`--run` y en `--evaluar`).

Para más ayuda:

```bash
uv run python main.py --help
```

### Pruebas

```
uv run pytest <ruta-tests>
```

Ejemplo:

```bash
uv run pytest tests/test_gestor_entrada.py
```

### Configuración del Sistema (`config.yaml`)

El comportamiento de la canalización y sus diferentes etapas de procesamiento se controlan mediante un archivo de configuración en formato YAML (`config.yaml`).

Ejemplo:

```yaml
# Rutas donde el sistema almacenará los resultados
pipeline:
  dir_audios: "data/audio"
  dir_ts_inicial: "data/ts_inicial"
  dir_ts_normalizada: "data/ts_normalizada"
  dir_ts_corregida: "data/ts_corregida"

# Configuración específica para el módulo corrector
corrector:
  reglas_activas:
    - "eliminación_solapamientos"
    - "fusión_proximidad"
  
  umbrales:
    fusión_proximidad: 
      max_gap: 0.04