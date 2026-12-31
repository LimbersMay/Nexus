# Nexus: propuestas pendientes

Notas para retomar el trabajo. **Son propuestas; lo ya hecho está marcado como «Hecho».**
Estado del repo cuando se escribió: 2026-11-10, rama `feat/main-deep-hunter-rule`, último commit `b399fd7`.

Orden recomendado: primero la **Parte 1** (correcciones y pruebas) y después la **Parte 2** (motor de reglas).
El motor nuevo añade acciones que mueven, renombran y descomprimen archivos, así que si se construye sobre los fallos de la Parte 1, los multiplica.

---

## Parte 1. Correcciones y mejoras del código actual

Ordenadas de más a menos importante. Esta herramienta mueve y borra archivos, por eso el orden va por riesgo.

### Riesgos al mover o borrar

1. **Hecho (2026-12-30).** `deleteEmptyAfterProcessing` solo manda la carpeta a la papelera si no queda ningún archivo dentro.
   - Decidido: a cada archivo se le aplica *su propia* regla. El `destinationFolder` de la regla de la carpeta no se usa para los archivos, y se queda así.

2. **Hecho (2026-12-30).** Un nombre repetido en el destino recibe un sufijo (`archivo (1).pdf`).
   - Antes el archivo nuevo **sobrescribía** al existente sin avisar: `shutil.move` copia encima cuando el renombrado falla.
   - Pendiente, si hace falta: política configurable por regla (`onConflict`: `rename` / `skip` / `overwrite`).

3. **Hecho (2026-12-30).** El registro de archivos se identifica por ruta completa, no por nombre.

4. **Hecho (2026-12-30).** `settings.json` se escribe en un archivo temporal y se cambia por el real al terminar, así que un corte a mitad no pierde las reglas.
   - Pendiente, si hace falta: separar el registro (`orderedFiles`) en su propio archivo.

- **Hecho (2026-12-30).** Un archivo caducado que está en uso, o una zona que falla, ya no detiene el resto de la ejecución.

### Reglas que no se aplican como se espera

- **Hecho (2026-12-30).** Las carpetas movidas caducan según su regla, y van siempre a la papelera aunque la acción sea `delete`.
- **Hecho (2026-12-30).** Una regla `surface` ya no anula a una `recursive` posterior. Las `ignore` siguen protegiendo a cualquier profundidad.

### Modelo y validación

5. **Hecho (2026-12-30).** `searchScope` es opcional (`surface` por defecto) y solo acepta `surface` o `recursive`.

6. **Hecho (2026-12-30).** El comentario de `__is_protected_path` ya describe lo que hace: protege las carpetas que *contienen* al destino.

### Rendimiento

7. **Hecho (2026-12-30).** Una zona sin reglas recursivas ya no recorre las subcarpetas.

### Lo que falta

- **Hecho (2026-12-30).** Pruebas con `pytest` (`python -m pytest`, con `requirements-dev.txt`), incluida la coincidencia por extensión, regex y glob.
- **Hecho (2026-12-30).** Modo `--dry-run`: escribe en el log qué movería o borraría sin tocar nada. Todo lo que mueve o borra pasa por `services/file_operations.py`.
- **Hecho (2026-12-30).** Registro en `data/nexus.log` en lugar de `print`, con una notificación si hubo errores.
- **Hecho (2026-12-30).** `schedule` está documentado y validado: un día desconocido, o una hora de inicio sin la de fin, da error al arrancar.
- **Hecho (2026-12-30).** `requirements.txt` en UTF-8.
- **Hecho (2026-12-30).** `build/` y `dist/` en `.gitignore`. `main.spec` se versiona: es la receta con la que se compila el `.exe`.

### Trabajar junto a Headroom

Headroom (widget del espacio en disco) solo informa; Nexus mueve y borra. Siguen siendo programas separados y ninguno necesita al otro.

- **Hecho (2026-12-30).** Nexus publica `status.json` con la última ejecución, los errores y lo que caduca en 7 días. El formato está en el README.
- **Pendiente, en el repo de Headroom:** leerlo si existe y elegir dónde se muestra.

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

1. Lo que queda de la Parte 1.
2. Que el emparejamiento devuelva regla y capturas, y pasar a cola de elementos, **sin cambiar el comportamiento**.
3. Introducir `actions` con `move` e `ignore`, manteniendo la compatibilidad con `handlingStrategy`.
4. Añadir `rename`.
5. Añadir `extract` (solo zip) y después la lista de contraseñas.
6. Que las acciones nuevas usen `FileOperations`, para que `--dry-run` también las cubra.

Cada paso, en su propia rama y su propio PR.

### Decisiones abiertas

- **Contraseñas:** ¿lista global compartida, por regla, o ambas? Recomendación: lista global, con posibilidad de añadir más en una regla concreta.
- **Formatos de archivo comprimido** más allá de zip (7z, rar) y si se acepta depender de una herramienta externa.
- **Conflictos de nombre:** valor por defecto de `onConflict`.
- **Dónde va la zona temporal (staging)**: dentro del destino de cada zona o en una ruta común.
