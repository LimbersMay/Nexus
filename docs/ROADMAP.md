# Nexus: propuestas pendientes

Notas para retomar el trabajo. **Son propuestas, no está hecho nada de esto.**
Estado del repo cuando se escribió: 2026-11-10, rama `feat/main-deep-hunter-rule`, último commit `b399fd7`.

Orden recomendado: primero la **Parte 1** (correcciones y pruebas) y después la **Parte 2** (motor de reglas).
El motor nuevo añade acciones que mueven, renombran y descomprimen archivos, así que si se construye sobre los fallos de la Parte 1, los multiplica.

---

## Parte 1. Correcciones y mejoras del código actual

Ordenadas de más a menos importante. Esta herramienta mueve y borra archivos, por eso el orden va por riesgo.

### Riesgos al mover o borrar

1. **`process_contents` con `deleteEmptyAfterProcessing` puede mandar a la papelera una carpeta que no está vacía.**
   - Dónde: `FileSorter.__process_folder`.
   - Problema: si algún archivo no se movió (supera el tamaño máximo, no tiene regla, falló el movimiento), la carpeta se envía a la papelera igualmente, con lo que quedaba dentro. Va a la papelera, así que se recupera, pero no es lo que promete el nombre.
   - Además, a cada archivo se le aplica *su propia* regla, y el `destinationFolder` de la regla de la carpeta no se usa para nada.
   - Propuesta: comprobar que la carpeta quedó realmente vacía antes de borrarla, y decidir si los archivos sin regla usan el destino de la regla de la carpeta.

2. **Un archivo con nombre repetido en el destino no se mueve y nadie se entera.**
   - Dónde: `FileSorter.__process_file` y `__process_folder`.
   - Problema: en Windows `shutil.move` falla si ya existe el destino, y el error solo se imprime con `print`. El archivo se queda en Descargas.
   - Propuesta: añadir un sufijo (`archivo (1).pdf`), o dejarlo como política configurable por regla (`onConflict`: `rename` / `skip` / `overwrite`). En cualquier caso, avisar con una notificación.

3. **El registro de archivos se identifica por nombre, no por ruta.**
   - Dónde: `ConfigOrderedFilesRepository.find` y `delete`.
   - Problema: con dos archivos llamados igual en carpetas distintas, `delete` quita la entrada equivocada.
   - Propuesta: usar la ruta completa como identificador.

4. **`settings.json` guarda a la vez la configuración y el registro, y se reescribe entero sin protección.**
   - Dónde: `JsonConfigPersister.save`.
   - Problema: si el programa se corta justo mientras escribe, se pueden perder las reglas.
   - Propuesta: escribir en un archivo temporal y renombrarlo al terminar. Mejor aún, separar el registro (`orderedFiles`) en su propio archivo.

### Modelo y validación

5. **`searchScope` es obligatorio y es un `str` libre.**
   - Dónde: `SortingRule` en `models/models.py`.
   - Problema: cualquier `settings.json` anterior al commit `b399fd7` deja de cargar, y un error de tipeo (`"recursve"`) se trata en silencio como superficial.
   - Propuesta: `Literal['surface', 'recursive'] = 'surface'`. Con eso sobra el `getattr(rule, 'search_scope', 'surface')` de `FileSorter.sort`.

6. **El comentario de `__is_protected_path` dice lo contrario de lo que hace.**
   - Protege las carpetas que *contienen* al destino, no las que están *dentro*. Funciona, pero el docstring confunde.

### Rendimiento

7. **Una zona con reglas superficiales recorre igualmente todo el árbol** con `os.walk`.
   - Propuesta: no descender a las subcarpetas cuando ninguna regla activa en esa zona es recursiva.

### Lo que falta

- **Pruebas.** No hay ninguna. Lo más valioso para empezar, con `pytest` y carpetas temporales (`tmp_path`):
  - `is_zone_allowed_to_run`, incluido el caso de la ventana horaria que cruza la medianoche.
  - El emparejamiento de reglas (extensión, regex, glob).
  - Mover archivos, nombres repetidos, carpetas con `process_contents`.
  - El `Auditor`: expiración y limpieza del registro.
- **Modo `--dry-run`**: que diga qué movería o borraría sin tocar nada.
- **`logging` en lugar de `print`**, para no perder los errores cuando corre sin consola (`--windowed`).
- **`requirements.txt` está en UTF-16** (probablemente por generarlo desde PowerShell). Pasarlo a UTF-8.
- **`.gitignore`**: añadir `build/` y `dist/`. Decidir si `main.spec` se versiona.

---

## Parte 2. De "una regla, una acción" a un motor de reglas con pipeline

### Idea

Hoy cada regla hace una sola cosa (`move`, `process_contents` o `ignore`). La idea es que una regla pueda hacer **varios pasos en cadena** y que el resultado **vuelva a entrar al motor** para evaluarse como un ciclo nuevo.

Caso de uso que lo motiva: las películas y series a veces llegan en `.zip`.
1. Se descomprime probando una lista de contraseñas conocidas de las fuentes habituales.
2. El resultado es una carpeta, que se evalúa otra vez y le aplica la regla actual de películas.
3. Se renombran los archivos usando partes capturadas del nombre original.

### Opciones consideradas

| Opción | Cómo sería | Problema |
| --- | --- | --- |
| **A. Más estrategias** | Añadir `extract` y `rename` a `handlingStrategy` | No se pueden combinar: cada combinación necesitaría una estrategia nueva |
| **B. Lista de acciones por regla** (recomendada) | `actions: [extract, rename, move]`, ejecutadas en orden | Hay que refactorizar `FileSorter`, pero queda flexible |
| **C. Lenguaje o scripts propios** | Condiciones y expresiones arbitrarias | Excesivo para el uso real |

La **B** es lo que hacen herramientas como Hazel o File Juggler: condiciones más una lista de acciones.

### Ejemplo de configuración (propuesta, no existe todavía)

```json
{
  "ruleName": "Peliculas comprimidas",
  "matchBy": "regex",
  "patterns": ["(?P<titulo>.+)\\.(zip|rar|7z)$"],
  "actions": [
    { "type": "extract", "passwords": ["clave1", "clave2"], "deleteArchiveAfter": true },
    { "type": "rename", "template": "{titulo}" }
  ]
}
```

### Flujo

1. El zip coincide con la regla y se descomprime en una zona temporal (staging).
2. El resultado (una carpeta) **vuelve a entrar al motor** y se evalúa otra vez; ahí le aplica la regla de películas (`process_contents`, mover, ciclo de vida…).
3. Si ninguna contraseña funciona, el zip se queda donde está y se envía una notificación. No se borra nada.
4. El zip original solo se borra cuando la extracción terminó bien.

Para que "vuelve a entrar" sea posible, el motor trabaja con una **cola de elementos pendientes** en lugar de un solo `os.walk`.

### Renombrar con lo capturado

- Con `regex` ya se pueden usar grupos con nombre: `(?P<titulo>...)`, `(?P<anio>\d{4})`.
- Hoy `FileSorter.__find_matching_rule` solo devuelve la regla y descarta las capturas. **El cambio clave es que devuelva la regla y lo que capturó.**
- Las plantillas de `rename` las usarían: `{titulo} ({anio})`.
- Variables fijas posibles: `{name}`, `{ext}`, `{date}`.

### Piezas del diseño

- **Elemento**: ruta, capturas del regex, de qué archivo comprimido salió y profundidad.
- **Acción**: una pieza pequeña por tipo (`move`, `extract`, `rename`, `trash`…). Recibe un elemento y devuelve cero o más elementos nuevos. Añadir una acción nueva no toca el resto.
- **Motor**: saca de la cola, busca la regla, ejecuta las acciones y encola lo que salga.
- **Compatibilidad**: `handlingStrategy: "move"` seguiría funcionando como atajo de `actions: [move]`, para no romper los `settings.json` actuales.

### Riesgos que hay que cubrir desde el principio

- **Bucles infinitos** (un zip dentro de un zip dentro de un zip): límite de profundidad, por ejemplo 3.
- **Zip bombs** (un archivo pequeño que se expande a decenas de GB): comprobar el tamaño descomprimido antes de extraer.
- **Rutas maliciosas dentro del zip** (`../../algo`) que escriben fuera de la carpeta de destino.
- **Formatos**: `zipfile` de Python solo abre el cifrado antiguo (ZipCrypto). Para zips con AES hace falta `pyzipper`, para 7z `py7zr`, y `.rar` necesita una herramienta externa. Empezar solo con **zip**.
- **Contraseñas en texto plano** en `settings.json`. Aceptable para uso personal, pero ese archivo no debe subirse a git.
- **Nombres repetidos** al renombrar: reutilizar la política `onConflict` de la Parte 1.

### Orden de implementación sugerido

1. Parte 1 completa, o al menos los puntos 1, 2 y 5 más unas pruebas básicas.
2. Que el emparejamiento devuelva regla y capturas, y pasar a cola de elementos, **sin cambiar el comportamiento**.
3. Introducir `actions` con `move` e `ignore`, manteniendo la compatibilidad con `handlingStrategy`.
4. Añadir `rename`.
5. Añadir `extract` (solo zip) y después la lista de contraseñas.
6. `--dry-run`: sale casi gratis si cada acción primero "planea" y después ejecuta.

Cada paso, en su propia rama y su propio PR.

### Decisiones abiertas

- **Contraseñas:** ¿lista global compartida, por regla, o ambas? Recomendación: lista global, con posibilidad de añadir más en una regla concreta.
- **Formatos de archivo comprimido** más allá de zip (7z, rar) y si se acepta depender de una herramienta externa.
- **Conflictos de nombre:** valor por defecto de `onConflict`.
- **Dónde va la zona temporal (staging)**: dentro del destino de cada zona o en una ruta común.
