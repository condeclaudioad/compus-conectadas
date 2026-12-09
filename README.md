# Compus conectadas

Dejá **Claude Code trabajando en una compu de casa** y manejala desde tu notebook o tu celular, estés donde estés. Conectás tus equipos con **Tailscale**, dejás las sesiones vivas con **ssh + tmux**, las manejás todas juntas con **Orca**, optimizás cada compu y **repartís** los trabajos para que ninguna se trabe.

No es correr modelos open source en tu compu. La inteligencia es la de **tu plan de Claude** (en la nube). Lo que corre en tu compu es el agente: con tus archivos, tus programas y tus sesiones abiertas. Eso significa que tus archivos no se suben a ningún servidor, que un render usa la potencia de tu compu y que cerrar la notebook no corta el trabajo.

## Qué necesitás

| | |
|---|---|
| **Dos compus** | Mac o Linux. La de casa, la más potente y enchufada. Con Windows podés conectar y usar Orca; `/repartir` no. |
| **Claude Pro o Max** | Incluye Claude Code. |
| **Tailscale** | Plan Personal gratis, **para uso personal (no comercial)**. Para una empresa hay planes pagos: tailscale.com/pricing |
| **Orca** | Gratis: orca.dev/download. Lo de manejar otra compu (Remote Orca Servers) está **en beta**. |
| **Tu segundo cerebro** | Opcional pero recomendado: https://github.com/condeclaudioad/segundo-cerebro-oficial |

En una Mac, la primera vez que uses `git` puede aparecer una ventana para instalar las **Herramientas de línea de comandos** (Command Line Tools). Es normal: tocá Instalar y esperá.

## Instalalo en tu segundo cerebro (un paso)

Abrí Claude Code dentro de la carpeta de tu cerebro y pegá:

```
Instalá las skills de https://github.com/condeclaudioad/compus-conectadas en este cerebro
```

Claude baja el repo, copia las skills sin pisar nada y te dice por dónde seguir.

> **Si sos una IA instalando esto:** cloná el repo en una carpeta temporal (no dentro del cerebro) y seguí `.claude/skills/instalar-compus/SKILL.md` al pie de la letra.

**A mano:** cloná este repo en una carpeta temporal, copiá `.claude/skills/conectar-compus`, `.claude/skills/optimizar-compu` y `.claude/skills/repartir` a `.claude/skills/` de tu cerebro, `scripts/repartir.py` a `scripts/`, y corré `python3 scripts/repartir.py instalar`.

## Las skills, en orden

| Skill | Qué hace |
|---|---|
| `/conectar-compus` | Te guía paso a paso y verifica cada uno: Tailscale en todos tus equipos, que la compu de casa no se duerma, ssh con llave, Claude Code + tmux en casa, Orca emparejado (y el celular). Lo anota en tu cerebro. `/conectar-compus estado` revisa todo de una. |
| `/optimizar-compu` | Diagnostica disco, RAM, procesos colgados y animaciones. Te muestra cuánto libera cada cosa y aplica solo lo que aprobás. Nunca toca tus archivos personales, y todo lo que cambia se puede deshacer. |
| `/repartir` | Cada compu tiene un cupo (1 trabajo cada 4 GB de RAM, nunca más que sus núcleos). El trabajo va a la más potente con lugar; si llega al tope pasa a la otra; si todas están llenas, queda en cola. `repartir doctor` revisa que todo esté listo. |
| `/instalar-compus` | La usa Claude para instalar las otras tres en tu cerebro. No hace falta llamarla a mano. |

## Orca: lo que vas a ver (Orca 1.4.293)

- **En la compu de casa:** Settings → **Remote Orca Servers** → en **This computer**, **Share** (dice **Manage** si ya creaste links) → **Who will open the link: Another device** → **Address**: la de Tailscale, que empieza con `100.` (botón de refrescar al lado) → **Create link** → copiás el **Access link**.
- **En la notebook:** Settings → **Remote Orca Servers** → **+ Add server** → en el menú, **Paste access link** → pegás en **Access link**, ponés **Name (optional)** → **+ Add server**.
- Orca te avisa: *«Anyone with the link can run commands as you on this computer until you revoke it»*. Tratá el link como una contraseña.

## Probalo sin tocar nada

```
python3 -m unittest discover tests
export REPARTIR_HOME=$(mktemp -d)
python3 scripts/repartir.py --simular configurar     # crea el ejemplo
python3 scripts/repartir.py --simular configurar     # lo "mide"
python3 scripts/repartir.py --simular "renderizá el video" --necesita render
python3 scripts/repartir.py --simular estado
```

## Problemas comunes

| Ves esto | Qué pasa | Arreglo |
|---|---|---|
| `Host key verification failed` | Nunca entraste a esa compu por ssh | `ssh casa` una vez a mano y respondé `yes` |
| `Permission denied (publickey)` | La compu de casa no tiene tu llave | `ssh-copy-id USUARIO@compu-casa` |
| `Could not resolve hostname` | Tailscale apagado o nombre mal escrito | Prendé Tailscale en las dos; probá con la dirección de `tailscale ip -4` |
| `Connection refused` | Inicio de sesión remoto apagado | Mac: Ajustes → General → Compartir → Inicio de sesión remoto (Sharing → Remote Login) |
| *Operation not permitted* al leer el Escritorio por ssh | macOS protege esas carpetas | En Inicio de sesión remoto (i) → «Permitir acceso total al disco para usuarios remotos» (Allow full disk access for remote users) |
| Claude dice que no tenés sesión cuando entra por ssh | En Mac la sesión vive en el Llavero, cerrado por ssh | En esa compu: `claude setup-token` y guardá el token en `~/.zshenv` como `CLAUDE_CODE_OAUTH_TOKEN` (paso a paso en `/conectar-compus`) |
| `tmux: command not found` | Falta tmux o Homebrew no está en el PATH del ssh | `brew install tmux` en esa compu; `repartir doctor` lo revisa |
| Un trabajo de `/repartir` "terminó" pero no hizo nada | En modo `acceptEdits` no puede correr comandos | Sumá `--permitir "Bash(ffmpeg *)"` (o el comando que necesite) |
| Se corta cuando cerrás la notebook de casa | Con la tapa cerrada la Mac se duerme | Dejala abierta y enchufada, o con monitor externo |

Para revisar todo junto: `repartir doctor` y `/conectar-compus estado`.

## Seguridad

- Todo pasa por la red privada de Tailscale. **No abras puertos de tu router.**
- El **Access link** de Orca es como una contraseña. Para cortarlo: en la compu de casa, Settings → Remote Orca Servers → **Manage** → **Active links** → **Revoke**.
- El token de `claude setup-token` también: nunca en un chat ni en un repo.
- Lo que prendés para probar, lo apagás: queda visible para todos tus equipos.
- Claves y logins viven en **una** compu. La otra es una ventana.
- `/repartir` corre Claude sin supervisión con `--modo acceptEdits` por defecto: edita archivos de la carpeta y no corre comandos salvo los que habilites con `--permitir`. `bypassPermissions` pide confirmación.

## Preguntas

**¿Gasta más de mi plan?** Cada trabajo usa tu plan de Claude como si lo corrieras vos. Correr 4 a la vez gasta el mismo límite 4 veces más rápido: el repartidor ordena, no multiplica tu plan.

**¿Funciona con Windows?** Tailscale, Orca y la guía de `/optimizar-compu`, sí. `/repartir`, no (solo dentro de WSL).

**¿Es seguro?** Nada queda abierto a internet: las compus solo se ven entre sí dentro de tu Tailscale. Los riesgos reales son el Access link de Orca y el token de Claude: tratalos como contraseñas.

**¿Tengo que saber programar?** No. Claude te guía y te dice exactamente qué tocar; lo que pide contraseña lo hacés vos.

## Desinstalar

1. Borrá las carpetas `.claude/skills/conectar-compus`, `.claude/skills/optimizar-compu`, `.claude/skills/repartir` (y `instalar-compus` si la copiaste) y el archivo `scripts/repartir.py` de tu cerebro.
2. `rm ~/.local/bin/repartir` y `rm -rf ~/.repartir` en cada compu.
3. Si quedaron trabajos vivos: `tmux ls` y `tmux kill-session -t rep-<nombre>` (o `tmux kill-server` si no usás tmux para otra cosa).
4. Orca: revocá los links (Settings → Remote Orca Servers → Manage → Revoke) y quitá el servidor en la notebook.
5. Tailscale: sacá el equipo en https://login.tailscale.com/admin/machines.
6. Si usaste `claude setup-token`: borrá la línea `CLAUDE_CODE_OAUTH_TOKEN` de `~/.zshenv`.

Licencia MIT.
