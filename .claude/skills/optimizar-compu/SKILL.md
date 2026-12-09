---
name: optimizar-compu
description: Optimiza una computadora para correr agentes de IA: libera disco, revisa la RAM y los procesos colgados, saca animaciones y deja la compu lista para trabajar sin trabarse. Primero diagnostica, después propone y ejecuta solo lo aprobado, midiendo antes y después. Usar con /optimizar-compu, "optimizá mi compu", "liberá espacio", "mi compu anda lenta".
argument-hint: "[opcional: casa | local | disco | ram | animaciones]"
---

# /optimizar-compu — que la compu rinda al máximo

Orden: **diagnóstico → propuesta con números → la persona aprueba → ejecutar → medir de nuevo.**

## Reglas que no se negocian

- **Nunca borrar archivos personales** (Documentos, Escritorio, Descargas, Fotos, proyectos). De Descargas solo se LISTA lo grande; la persona decide.
- **Nunca matar un proceso sin OK**, y nunca procesos del sistema.
- Todo lo que pide contraseña o permisos del sistema lo hace la persona.
- Si `$ARGUMENTS` es `casa` y existe el alias `ssh casa`, el diagnóstico corre en esa compu por ssh. Por defecto, en la compu actual. Al terminar, ofrecé repetirlo en la otra.
- Por ssh, empezá cada comando con `export PATH=/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH;` (si no, `brew`, `npm` o `docker` "no existen").
- Todo lo que cambia una preferencia se anota con su forma de **deshacerlo**, y se le dice a la persona.

## 1 · Diagnóstico (solo lectura)

Detectá el sistema con `uname`.

**Mac**
- Disco: `df -h /`
- Lo que más ocupa y se puede limpiar sin riesgo (cada uno con `du -sh`, ignorando errores):
  `~/Library/Caches`, `~/Library/Developer/Xcode/DerivedData`, `"$(brew --cache)"`, `~/.npm`, `~/Library/Caches/pnpm`, `~/Library/Caches/pip`, `~/.Trash`.
- Qué apps llenan las cachés: `du -sh ~/Library/Caches/* 2>/dev/null | sort -hr | head`
- Docker, si está: `docker system df`.
- Descargas grandes (solo listar): `find ~/Downloads -type f -size +500M -exec du -h {} + | sort -hr | head -20`
- RAM: `memory_pressure | tail -1`, `vm_stat`, y los que más consumen: `ps -Ao pid,rss,comm -m | head -15` (rss en KB → mostralo en MB/GB).
- Procesos colgados: `ps -Ao pid,stat,etime,comm | awk '$2 ~ /Z/'` (zombies) y procesos de desarrollo viejos que siguen vivos (servidores `node`, `python`, `docker` de hace días: `ps -Ao pid,etime,comm | grep -E "node|python|docker"`).
- Ítems de inicio: mencioná Ajustes del Sistema → General → Ítems de inicio y extensiones.

**Linux**
- `df -h`, `du -sh ~/.cache`, `journalctl --disk-usage`, `docker system df`, `free -h`, `ps aux --sort=-rss | head -15`.

**Windows (solo guía, por la interfaz):** Liberador de espacio en disco; Administrador de tareas → Inicio; Ajustes → Accesibilidad → Efectos visuales.

## 2 · Propuesta

Una tabla corta: **qué**, **cuánto libera o mejora**, **riesgo** (ninguno / bajo / decidís vos). Marcá tu recomendación. Preguntá qué aplicar (con opciones si hay selector).

## 3 · Ejecutar solo lo aprobado

**Disco (Mac)**
- `brew cleanup -s`
- `npm cache clean --force` (y `pnpm store prune` si usa pnpm)
- `rm -rf ~/Library/Developer/Xcode/DerivedData` (Xcode la vuelve a crear; sin `*`, que en zsh falla si la carpeta está vacía)
- Cachés de apps en `~/Library/Caches`: borrar solo carpetas de apps cerradas, nunca la carpeta entera de golpe sin mostrar qué hay.
- `docker system prune` **solo con confirmación explícita**: borra contenedores parados e imágenes sin usar.
- Papelera: que la vacíe la persona.

**RAM**
- Proponé cerrar las apps que más consumen y no se usan, y terminar procesos de desarrollo viejos (`kill <pid>`) con OK uno por uno.
- Antes de matar algo que diga `claude`, mirá si es un trabajo vivo: `pgrep -fl claude` y `tmux ls`. Los `rep-…` son trabajos de `/repartir`: se paran con `repartir parar <nombre>`.
- Una compu que trabaja 24/7 rinde mejor con un reinicio por semana.

**Animaciones (Mac)**
- Ajustes del Sistema → Accesibilidad → Pantalla → **Reducir movimiento** y **Reducir transparencia** (las activa la persona; macOS suele no dejar cambiarlas por terminal).
- Dock instantáneo:
  ```
  defaults write com.apple.dock autohide-delay -float 0
  defaults write com.apple.dock autohide-time-modifier -float 0.15
  killall Dock
  ```
- Ventanas sin animación al abrir: `defaults write NSGlobalDomain NSAutomaticWindowAnimationsEnabled -bool false`
- **Para deshacerlo** (decíselo a la persona):
  ```
  defaults delete com.apple.dock autohide-delay; defaults delete com.apple.dock autohide-time-modifier; killall Dock
  defaults delete NSGlobalDomain NSAutomaticWindowAnimationsEnabled
  ```

**Animaciones (Windows):** Ajustes → Accesibilidad → Efectos visuales → **Efectos de animación** desactivado y **Efectos de transparencia** desactivado.

**Linux:** `sudo apt autoremove`, `sudo journalctl --vacuum-time=7d`.

## 4 · Medir de nuevo y anotar

- Repetí `df -h /` y la presión de memoria. Mostrá antes → después.
- Si el cerebro tiene `WIKI/compus.md`, actualizá la fila de esa compu (espacio libre y fecha de la última optimización). Entrada al principio del changelog si existe.

Siguiente paso sugerido: `/repartir` para que cada compu tenga su cupo y nunca se pase.
