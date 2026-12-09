---
name: repartir
description: Reparte trabajos de Claude Code entre tus compus conectadas por Tailscale. Cada compu tiene un cupo según su RAM y núcleos; el trabajo va a la más potente con lugar, si llega al tope pasa a la otra y si todas están llenas queda en cola. Usar con /repartir, "mandá esto a la compu que esté libre", "repartí el trabajo", "configurá el repartidor".
argument-hint: "[configurar | estado | \"tarea\"]"
---

# /repartir — cada trabajo a la compu que conviene, sin trabar ninguna

La idea en una línea: **cada compu sabe cuántos trabajos aguanta a la vez y nunca se pasa; lo que sobra espera en cola.** Cuando una compu se pasa de su cupo es cuando todo se traba.

Cómo elige:
1. Descarta las compus apagadas, sin la carpeta, sin la capacidad pedida (ej. `render`) o sin memoria (necesita 1 GB por trabajo + 1,5 GB de reserva).
2. Descarta las que ya están en su **cupo**.
3. De las que quedan, gana **la más potente** (RAM × núcleos). Si llega al tope, el siguiente trabajo va a la otra.
4. Si ninguna puede, el trabajo queda en **cola** y sale solo cuando una se libera.

Requisitos: haber hecho `/conectar-compus` (alias ssh a cada compu, Claude Code y tmux instalados y logueados en cada una). Mac y Linux. Windows no.

## Instalación (una vez)

El script vive en `scripts/repartir.py` del cerebro. Dejalo a mano como comando:

```
mkdir -p ~/.local/bin
ln -sf "$(pwd)/scripts/repartir.py" ~/.local/bin/repartir
repartir configurar        # la primera vez crea ~/.repartir/compus.json con un ejemplo
```

Editá `~/.repartir/compus.json` con la persona:

```json
{"compus": [
  {"nombre": "casa", "ssh": "casa", "dir": "~/mi-cerebro", "capacidades": ["render"]},
  {"nombre": "notebook", "ssh": "local", "dir": "~/mi-cerebro", "capacidades": []}
]}
```

- `ssh`: el alias de `~/.ssh/config` (o `"local"` para la compu donde corrés el comando).
- `dir`: carpeta por defecto donde trabaja Claude en esa compu.
- `capacidades`: etiquetas libres. `render` = la que tiene potencia y programas para video.

Volvé a correr `repartir configurar`: mide cada compu y calcula **cupo = 1 trabajo cada 4 GB de RAM, nunca más que los núcleos, mínimo 1** (ej. 16 GB → 4; 8 GB → 2). Para fijarlo a mano: `"cupo": 3, "cupo_manual": true`.

## Uso

```
repartir "resumí los cambios de la semana en OUTPUTS/"
repartir "renderizá el video del lunes" --necesita render
repartir "revisá los tests" -d ~/proyecto -n tests
repartir "..." --en notebook          # forzar una compu
repartir estado                        # cupo, corriendo y memoria libre de cada compu + cola
repartir ver                           # trabajos vivos en cada compu
repartir ver tests                     # últimas líneas del log de ese trabajo
repartir cola                          # lo que espera
repartir despachar                     # intenta sacar lo que espera
repartir vigilar                       # despacha la cola cada 60 s (dejalo en un tmux)
```

Cada trabajo corre en la compu elegida dentro de una sesión tmux `rep-<nombre>` con `claude -p "<tarea>"`, y su log queda en `~/.repartir/logs/<nombre>.log` de esa compu. Para mirarlo en vivo: `ssh casa` y `tmux attach -t rep-<nombre>`.

## Permisos: lo decide la persona

`claude -p` corre **sin nadie mirando**. Por defecto usa `--permission-mode acceptEdits` (puede editar archivos de la carpeta; lo demás lo frena). Se cambia con `--modo`:
- `plan`: solo planifica, no toca nada.
- `acceptEdits` **(reco)**.
- `bypassPermissions`: hace todo sin preguntar. **Riesgoso**: usalo solo en carpetas sin nada que perder.

Antes de lanzar algo largo, confirmá con la persona la tarea, la carpeta y el modo.

## Cuando lo uses vos (Claude)

- Si la persona pide algo pesado o largo ("renderizá", "procesá estos 20 videos", "corré esto toda la noche"), proponé `repartir` en vez de hacerlo en la sesión actual.
- Antes de repartir, mirá `repartir estado`. Si todo está lleno, decí cuántos hay en cola.
- Después, `repartir ver <nombre>` para contar el resultado. Un trabajo sin terminar no es un trabajo hecho.
- Para probar sin ejecutar nada: `repartir --simular estado`.
