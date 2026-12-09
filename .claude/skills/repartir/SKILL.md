---
name: repartir
description: Reparte trabajos de Claude Code entre tus compus conectadas por Tailscale. Cada compu tiene un cupo según su RAM y núcleos; el trabajo va a la más potente con lugar, si llega al tope pasa a la otra y si todas están llenas queda en cola. Usar con /repartir, "mandá esto a la compu que esté libre", "repartí el trabajo", "dejá esto corriendo en la otra compu", "corré esto toda la noche", "configurá el repartidor".
argument-hint: "[configurar | estado | doctor | ver | \"tarea\"]"
---

# /repartir — cada trabajo a la compu que conviene, sin trabar ninguna

La idea en una línea: **cada compu sabe cuántos trabajos aguanta a la vez y nunca se pasa; lo que sobra espera en cola.** Cuando una compu se pasa de su cupo es cuando todo se traba.

Cómo elige:
1. Descarta las compus apagadas, sin la carpeta, sin la capacidad pedida (ej. `render`) o sin memoria (necesita 1 GB por trabajo + 1,5 GB de reserva, medido como lo mide la Mac).
2. Descarta las que ya están en su **cupo**.
3. De las que quedan, gana **la más potente** (RAM × núcleos). Si llega al tope, el siguiente trabajo va a la otra.
4. Si al lanzar falla (por ejemplo, falta `claude` en esa compu), prueba la siguiente.
5. Si ninguna puede, el trabajo queda en **cola** y sale solo cuando una se libera. Si falla 3 veces al lanzar, sale de la cola y queda anotado en `~/.repartir/fallidos.jsonl` con el motivo.

Requisitos: haber hecho `/conectar-compus` (alias ssh a cada compu, Claude Code y tmux instalados y con sesión en cada una). Mac y Linux. Windows no (solo dentro de WSL).

## Instalación (una vez)

El script vive en `scripts/repartir.py` del cerebro.

```
python3 scripts/repartir.py instalar   # deja el comando `repartir` en ~/.local/bin
repartir configurar                     # la primera vez crea ~/.repartir/compus.json con un ejemplo
```

Si `instalar` avisa que `~/.local/bin` no está en el PATH, corré la línea que muestra y abrí una Terminal nueva. Si avisa que ya hay **otro** `repartir`, usá `python3 scripts/repartir.py` en lugar de `repartir` en todo lo que sigue.

Editá `~/.repartir/compus.json` con la persona:

```json
{"compus": [
  {"nombre": "casa", "ssh": "casa", "dir": "~/mi-cerebro", "capacidades": ["render"]},
  {"nombre": "notebook", "ssh": "local", "dir": "~/mi-cerebro", "capacidades": []}
]}
```

- `ssh`: el alias de `~/.ssh/config` (o `"local"` para la compu donde corrés el comando). `configurar` guarda el nombre real de cada compu: si copiás el mismo archivo a la otra compu, se da cuenta sola de cuál es "esta" y no usa ssh contra sí misma.
- `dir`: carpeta por defecto donde trabaja Claude en esa compu.
- `capacidades`: etiquetas libres. `render` = la que tiene potencia y programas para video.

Volvé a correr `repartir configurar`: mide cada compu y calcula **cupo = 1 trabajo cada 4 GB de RAM, nunca más que los núcleos, mínimo 1** (ej. 16 GB → 4; 8 GB → 2). Para fijarlo a mano: `"cupo": 3, "cupo_manual": true`.

Al final: `repartir doctor`. Revisa en cada compu la conexión, Claude Code y su sesión, tmux, la carpeta y (en Mac) el acceso al Escritorio, y te dice cómo arreglar cada ✕.

## Uso

```
repartir "resumí los cambios de la semana en OUTPUTS/"
repartir "renderizá el video del lunes" --necesita render
repartir "revisá los tests" -d ~/proyecto -n tests
repartir "..." --en notebook                      # forzar una compu
repartir "..." --necesita render,gpu              # varias capacidades: todas obligatorias
repartir -- "-arreglá el login"                   # tarea que empieza con guion
repartir --archivo tarea.txt                      # tarea larga desde un archivo ("-" = pegada por stdin)
repartir estado      # cupo, corriendo y memoria libre de cada compu + cola
repartir ver         # tablero: cada trabajo con ⏳ corriendo / ✓ terminó bien / ✕ falló
repartir ver tests   # últimas líneas del log de ese trabajo
repartir cola        # lo que espera (y por qué falló, si falló)
repartir parar tests # corta un trabajo que está corriendo
repartir quitar 2    # saca de la cola (por número o nombre)
repartir despachar   # intenta sacar lo que espera
repartir vigilar     # despacha la cola cada 60 s (dejalo en un tmux; Ctrl+C para cortar)
repartir limpiar     # borra logs de más de 30 días en todas las compus
```

Cada trabajo corre en la compu elegida dentro de una sesión tmux `rep-<nombre>`. La tarea viaja aparte (no dentro del comando), así que comillas, `$` o textos largos no rompen nada. El log queda en `~/.repartir/logs/<nombre>.log` de esa compu y termina con una línea `__FIN__ <código>` que `repartir ver` traduce. Para mirarlo en vivo: `ssh casa` y `tmux attach -t rep-<nombre>`. Si el nombre se repite, se le suma `-2`, `-3`…

## Permisos: lo decide la persona

`claude -p` corre **sin nadie mirando**, y nadie puede responder si pide permiso: lo que no está permitido, **simplemente no lo hace**. Por defecto usa `--modo acceptEdits`: puede leer y editar archivos de la carpeta, pero **no corre comandos** (ni `ffmpeg`, ni `npm`, ni `git`).

- Para dejarle comandos puntuales: `--permitir "Bash(ffmpeg *)"` (se repite: `--permitir "Bash(npm test)" --permitir "Bash(git status)"`). Va a `--allowedTools` de Claude Code.
- `--modo plan`: solo planifica, no toca nada.
- `--modo acceptEdits` **(reco)**.
- `--modo auto`: Claude decide qué es seguro y frena lo riesgoso. Útil para trabajos largos si tu plan lo permite.
- `--modo bypassPermissions`: hace **todo** sin preguntar. **Riesgoso**: pide confirmación y usalo solo en carpetas sin nada que perder.

Ejemplo de render: `repartir "renderizá el video del lunes con ffmpeg" --necesita render --permitir "Bash(ffmpeg *)"`.

Antes de lanzar algo largo, confirmá con la persona la tarea, la carpeta y el modo.

## Cuando lo uses vos (Claude)

- Si la persona pide algo pesado o largo ("renderizá", "procesá estos 20 videos", "dejá esto corriendo en la otra compu", "corré esto toda la noche"), proponé `repartir` en vez de hacerlo en la sesión actual.
- Si `repartir` no existe como comando, usá `python3 scripts/repartir.py` con los mismos argumentos.
- Antes de repartir, mirá `repartir estado`. Si todo está lleno, decí cuántos hay en cola.
- Si algo falla, primero `repartir doctor`: dice qué falta y cómo arreglarlo.
- Después, `repartir ver` y `repartir ver <nombre>` para contar el resultado. Un trabajo sin `✓ terminó bien` no es un trabajo hecho.
- Para probar sin ejecutar nada: `repartir --simular estado`.
