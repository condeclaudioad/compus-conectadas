---
name: instalar-compus
description: Instala las skills de compus-conectadas (conectar-compus, optimizar-compu, repartir) dentro del segundo cerebro de la persona, sin pisar nada. Usar cuando pegan "Instalá las skills de https://github.com/condeclaudioad/compus-conectadas en este cerebro", con /instalar-compus o "instalá compus conectadas".
---

# /instalar-compus — sumar las 3 skills a tu cerebro

1. **Confirmá dónde estás.** La carpeta actual tiene que ser el cerebro de la persona (tiene `CLAUDE.md`, o `WIKI/`, o la persona lo confirma). Si estás dentro del repo `compus-conectadas`, pedí la ruta del cerebro.
2. **Bajá el recurso a una carpeta temporal:**
   ```
   git clone --depth 1 https://github.com/condeclaudioad/compus-conectadas /tmp/compus-conectadas
   ```
3. **Copiá sin pisar:**
   - `.claude/skills/conectar-compus`, `.claude/skills/optimizar-compu`, `.claude/skills/repartir` → `.claude/skills/` del cerebro.
   - `scripts/repartir.py` → `scripts/repartir.py` del cerebro (dejalo ejecutable).
   - Si algo ya existe, mostrá la diferencia y preguntá: reemplazar, dejar el actual o guardar el nuevo con sufijo `-nuevo`.
4. **Anotalo en el cerebro** (solo si existen esos archivos):
   - `WIKI/index.md`: una línea "Compus conectadas: skills /conectar-compus, /optimizar-compu y /repartir."
   - Entrada nueva **al principio** del changelog del mes: qué se instaló.
5. **Si el cerebro es un repo git:** commit con un mensaje de una línea. Push solo si la persona ya sincroniza su cerebro o lo pide.
6. **Cerrá con el siguiente paso**, en 3 líneas:
   > Listo: instalé /conectar-compus, /optimizar-compu y /repartir.
   > Empezá por `/conectar-compus`: te guío paso a paso para conectar tus compus con Tailscale.
   > Después `/optimizar-compu` en cada una y `/repartir` para que nunca se trabe ninguna.

Borrá `/tmp/compus-conectadas` al terminar.
