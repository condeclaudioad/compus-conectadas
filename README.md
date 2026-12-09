# Compus conectadas

Dejá **Claude Code trabajando en una compu de casa** y manejala desde tu notebook o tu celular, estés donde estés. Conectás tus equipos con **Tailscale**, dejás las sesiones vivas con **ssh + tmux**, las manejás todas juntas con **Orca**, optimizás cada compu y **repartís** los trabajos para que ninguna se trabe.

No es correr modelos open source en tu compu. La inteligencia es la de **tu plan de Claude** (en la nube). Lo que corre en tu compu es el agente: con tus archivos, tus sesiones y tus herramientas. Por eso rinde más.

## Qué necesitás

| | |
|---|---|
| **Dos compus** | Mac o Linux. La de casa, la más potente y enchufada. Con Windows podés conectar y usar Orca; `/repartir` no. |
| **Claude Pro o Max** | Incluye Claude Code. |
| **Tailscale** | Plan Personal gratis, **para uso personal (no comercial)**. Para una empresa hay planes pagos: tailscale.com/pricing |
| **Orca** | Gratis: orca.dev/download |
| **Tu segundo cerebro** | Opcional pero recomendado: https://github.com/condeclaudioad/segundo-cerebro-oficial |

## Instalalo en tu segundo cerebro (un paso)

Abrí Claude Code dentro de la carpeta de tu cerebro y pegá:

```
Instalá las skills de https://github.com/condeclaudioad/compus-conectadas en este cerebro
```

Claude baja el repo, copia las skills sin pisar nada y te dice por dónde seguir.

**A mano:** cloná este repo y copiá `.claude/skills/conectar-compus`, `.claude/skills/optimizar-compu`, `.claude/skills/repartir` a `.claude/skills/` de tu cerebro, y `scripts/repartir.py` a `scripts/`.

## Las skills, en orden

| Skill | Qué hace |
|---|---|
| `/conectar-compus` | Te guía paso a paso y verifica cada uno: Tailscale en todos tus equipos, que la compu de casa no se duerma, ssh con llave, Claude Code + tmux en casa, Orca emparejado (y el celular). Lo anota en tu cerebro. |
| `/optimizar-compu` | Diagnostica disco, RAM, procesos colgados y animaciones. Te muestra cuánto libera cada cosa y aplica solo lo que aprobás. Nunca toca tus archivos personales. |
| `/repartir` | Cada compu tiene un cupo (1 trabajo cada 4 GB de RAM, nunca más que sus núcleos). El trabajo va a la más potente con lugar; si llega al tope pasa a la otra; si todas están llenas, queda en cola. |

## Seguridad

- Todo pasa por la red privada de Tailscale. **No abras puertos de tu router.**
- El **Access link** de Orca es como una contraseña. Si lo compartiste por error: Settings → Remote Orca Servers → Share this computer → Revoke.
- Lo que prendés para probar, lo apagás: queda visible para todos tus equipos.
- Claves y logins viven en **una** compu. La otra es una ventana.
- `/repartir` corre Claude sin supervisión con `--permission-mode acceptEdits` por defecto. Vos decidís el modo.

## Probar el repartidor sin tocar nada

```
python3 -m unittest discover tests
REPARTIR_HOME=/tmp/rep-prueba python3 scripts/repartir.py --simular configurar
```

Licencia MIT.
