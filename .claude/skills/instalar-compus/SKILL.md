---
name: instalar-compus
description: Instala las skills de compus-conectadas (conectar-compus, optimizar-compu, repartir) dentro del segundo cerebro de la persona, sin pisar nada. Usar cuando pegan "Instalá las skills de https://github.com/condeclaudioad/compus-conectadas en este cerebro", con /instalar-compus o "instalá compus conectadas".
---

# /instalar-compus — sumar las 3 skills a tu cerebro

Seguí estos pasos **al pie de la letra** y en orden. Cada uno se verifica antes de pasar al siguiente.

## 1 · Confirmá dónde estás

La carpeta actual tiene que ser el cerebro de la persona: tiene `CLAUDE.md`, o `WIKI/`, o la persona lo confirma. Si estás dentro del repo `compus-conectadas`, pedile la ruta de su cerebro. **Nunca** clones el repo dentro del cerebro.

## 2 · Bajá el repo a una carpeta temporal

```
D=$(mktemp -d) && git clone --depth 1 https://github.com/condeclaudioad/compus-conectadas "$D/cc" && echo "$D/cc"
```

- Si en una Mac aparece una ventana para instalar las **Herramientas de línea de comandos** (Command Line Tools), es normal: que la persona toque Instalar, espere y repetí el comando.
- Sin git, bajalo comprimido:
  ```
  D=$(mktemp -d) && curl -fsSL https://github.com/condeclaudioad/compus-conectadas/archive/refs/heads/main.tar.gz | tar xz -C "$D" && mv "$D/compus-conectadas-main" "$D/cc"
  ```

**Verificación:** existe `"$D/cc/scripts/repartir.py"`.

## 3 · Copiá sin pisar

```
mkdir -p .claude/skills scripts
```

Para cada una de estas rutas, mirá primero si ya existe en el cerebro:

| Del repo | Al cerebro |
|---|---|
| `.claude/skills/conectar-compus/` | `.claude/skills/conectar-compus/` |
| `.claude/skills/optimizar-compu/` | `.claude/skills/optimizar-compu/` |
| `.claude/skills/repartir/` | `.claude/skills/repartir/` |
| `scripts/repartir.py` | `scripts/repartir.py` (con `chmod +x`) |

Si **no existe**, copiala. Si **existe y es distinta**, mostrá la diferencia y preguntá (con opciones si tu herramienta tiene selector):
- **A) Reemplazar, guardando la anterior** en `.claude/skills-backup/<nombre>-AAAA-MM-DD/` (reco).
- **B) Dejar la que ya tiene.**
- **C) Guardar la nueva con otro nombre** (ej. `repartir-cc`), cambiando también el `name:` dentro de su `SKILL.md`.

## 4 · Dejá el comando `repartir` a mano

```
python3 scripts/repartir.py instalar
command -v repartir
```

- Si avisa que `~/.local/bin` no está en el PATH, corré la línea que muestra y decile a la persona que abra una Terminal nueva.
- Si avisa que ya hay **otro** `repartir`, no lo pises: las skills usan `python3 scripts/repartir.py` y funcionan igual.

## 5 · Anotalo en el cerebro (solo lo que ya existe)

- `SKILLS/README.md`, si existe: sumá 3 filas en la tabla de skills propias (sección "Las tuyas" o la equivalente): `/conectar-compus`, `/optimizar-compu`, `/repartir`, con una línea cada una.
- `WIKI/index.md`, si existe: una línea "Compus conectadas: skills /conectar-compus, /optimizar-compu y /repartir." **Si no hay `WIKI/`, no la crees.**
- Changelog: si existe `changelog/AAAA-MM.md` (o `changelog.md`), entrada nueva **al principio** con la fecha y qué se instaló.

## 6 · Guardá

Si el cerebro es un repo git, sumá **solo** lo que tocaste:

```
git add .claude/skills/conectar-compus .claude/skills/optimizar-compu .claude/skills/repartir scripts/repartir.py
# y SKILLS/README.md, WIKI/index.md y el changelog si los editaste
git commit -m "Compus conectadas: skills conectar, optimizar y repartir"
```

Push solo si la persona ya sincroniza su cerebro **y** el repo de destino es privado (`gh repo view --json visibility` dice `PRIVATE`), o si lo pide.

## 7 · Borrá lo temporal y cerrá

`rm -rf "$D"`. Después, en 4 líneas:

> Listo: instalé /conectar-compus, /optimizar-compu y /repartir.
> Si `/conectar-compus` no aparece al escribir `/`, cerrá y abrí Claude Code.
> Empezá por `/conectar-compus`: te guío paso a paso para conectar tus compus con Tailscale.
> Después `/optimizar-compu` en cada una y `/repartir` para que nunca se trabe ninguna.

## Qué funciona en Windows

- ✓ Tailscale y Orca (por la interfaz) y la guía de `/optimizar-compu`.
- ✕ `/repartir` (necesita Mac o Linux; en Windows solo dentro de WSL).
