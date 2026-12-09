---
name: conectar-compus
description: Conecta dos o más computadoras con Tailscale para dejar Claude Code trabajando en una compu de casa y manejarla desde la notebook o el celular, con ssh + tmux y Orca. Guía paso a paso, ejecuta lo que puede y verifica cada paso. Usar con /conectar-compus, "conectá mis compus", "quiero manejar Claude Code desde otro lado" o "configurá Tailscale".
argument-hint: "[opcional: un paso para rehacer, ej. \"orca\"]"
---

# /conectar-compus — tu compu trabaja en casa, vos la manejás desde donde estés

Objetivo: que al terminar, la persona abra una sesión de Claude Code **que corre en la compu de casa** desde su notebook (y si quiere, desde el celular), y que eso quede anotado en su cerebro.

Lo importante, dicho una vez: **no se corre ningún modelo en la compu.** La inteligencia es la del plan de Claude de la persona (en la nube). Lo que corre en la compu es el agente, con sus archivos, sus sesiones y sus herramientas.

## Reglas de esta skill

- **Un paso por vez, y cada paso se verifica** antes de pasar al siguiente. Si un paso falla, se arregla ahí.
- Lo que pide **contraseña, permisos del sistema o iniciar sesión** lo hace la persona. Decile exactamente qué tocar y esperá que confirme. Nunca le pidas que te pegue una contraseña.
- Detectá el sistema con `uname` (Darwin = Mac, Linux). En Windows: guiá Tailscale y Orca por la interfaz; ssh + tmux se reemplazan por Orca (o WSL si la persona ya lo usa).
- No abras puertos a internet ni cambies el router. Todo pasa por la red privada de Tailscale.
- Si `$ARGUMENTS` nombra un paso, hacé solo ese.

## Paso 1 · Roles

Preguntá (con opciones si tu herramienta tiene selector):
1. ¿Cuál compu se queda en casa trabajando? **(reco: la más potente, enchufada)**
2. ¿Desde dónde la vas a manejar? A) otra compu · B) el celular · C) las dos **(reco)**
3. ¿Qué sistema tiene cada una? (Mac / Linux / Windows)

Si estás corriendo en la compu de casa, anotá RAM y núcleos: Mac `sysctl -n hw.memsize hw.ncpu`, Linux `free -g; nproc`.

## Paso 2 · Tailscale en todos los equipos

Tailscale arma una red privada entre tus equipos: se ven entre sí como si estuvieran en la misma casa, sin abrir nada a internet. El plan **Personal es gratis para uso personal (no comercial)**; para una empresa hay planes pagos (tailscale.com/pricing).

- **Mac:** https://tailscale.com/download (App Store o .pkg) o `brew install --cask tailscale-app`. Al abrirlo, macOS pide permitir una **configuración de VPN / extensión del sistema**: la persona toca Permitir. Después, ícono en la barra de menú → **Log in** → se abre el navegador.
- **Linux:** `curl -fsSL https://tailscale.com/install.sh | sh` y después `sudo tailscale up` (muestra un link para iniciar sesión).
- **Windows / iPhone / Android:** desde tailscale.com/download o la tienda de apps.
- **Regla de oro: la MISMA cuenta en todos los equipos.**

**Verificación:** `tailscale status` (en Mac con la app, el comando puede estar en `/Applications/Tailscale.app/Contents/MacOS/Tailscale status`) o la lista de https://login.tailscale.com/admin/machines. Tienen que aparecer todos los equipos como conectados. Anotá el **nombre** de la compu de casa (ej. `compu-casa`): es el que se usa para conectarse.

## Paso 3 · Que la compu de casa no se duerma

Si se duerme, se corta todo. La pantalla se puede apagar; la compu no.

- **Mac:** Ajustes del Sistema → Batería → Opciones… → activar la opción que **evita el reposo automático con el adaptador de corriente cuando la pantalla está apagada** (el texto exacto cambia según la versión). Alternativa por terminal (pide contraseña, la escribe la persona): `sudo pmset -c sleep 0`.
- **Linux:** `sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target`.

**Verificación:** Mac `pmset -g | grep -E " sleep"` muestra `sleep 0` con cargador.

Consejo para decir: si es notebook, su batería aguanta un corte de luz corto. Lo que se cae es el **router**: si en tu zona se corta seguido, una batería chica para el router te salva.

## Paso 4 · Abrir la puerta (ssh) con llave

- **En la compu de casa** — Mac: Ajustes del Sistema → General → Compartir → **Inicio de sesión remoto** (lo activa la persona). Linux: `sudo apt install openssh-server`.
- Usuario de la compu de casa: `whoami` (corrido en esa compu).
- **En la notebook:**
  ```
  ssh-keygen -t ed25519            # Enter a todo si no tenés una llave
  ssh-copy-id USUARIO@compu-casa   # pide la contraseña de la compu de casa una sola vez
  ```
- Alias para no escribir todo: agregá a `~/.ssh/config` de la notebook:
  ```
  Host casa
    HostName compu-casa
    User USUARIO
    ServerAliveInterval 30
  ```

**Verificación:** `ssh casa 'echo ok'` responde `ok` sin pedir contraseña.

## Paso 5 · Claude Code y tmux en la compu de casa

Claude Code se instala y se loguea **en la compu que trabaja**, no solo en la notebook.

```
curl -fsSL https://claude.ai/install.sh | bash
claude            # la primera vez pide iniciar sesión con tu plan de Claude
```

tmux es una terminal que **sigue viva aunque te desconectes**: cerrás la notebook y el agente sigue.

- Mac: `brew install tmux` (Homebrew se instala desde https://brew.sh). Linux: `sudo apt install tmux`.
- Uso diario:
  ```
  ssh casa
  tmux new -s claude     # abrís una sesión con nombre
  claude                 # le das la tarea
  # salir SIN cortar: Ctrl+B, soltás, y después D
  tmux attach -t claude  # volver más tarde
  ```
- Opcional: `mosh` aguanta cambios de wifi mejor que ssh (`brew install mosh` en las dos compus).

**Verificación:** `ssh casa 'tmux -V && claude --version'` responde las dos versiones.

## Paso 6 · Orca: todas las sesiones en un solo lugar

Orca es una app gratuita para ver y manejar varias sesiones de agentes (Claude Code, Codex…) y puede manejar las de otra compu. Docs: https://orca.dev/docs/remote-servers (la función de servidores remotos está en beta).

- **Descarga (en las dos compus):** https://orca.dev/download, o `brew install --cask stablyai/orca/orca`. Ojo: usá el nombre completo; `orca` a secas es otro programa.
- **En la compu de casa** (Orca abierto):
  1. Settings → **Remote Orca Servers**.
  2. En **This computer**, click **Share** al lado de **Share this computer** (si ya hay links, dice **Manage**).
  3. En **Who will open the link**, elegí **Another device**.
  4. En **Address**, elegí la dirección de Tailscale (empieza con `100.`; si no aparece, tocá el botón de refrescar).
  5. **Create link** y copiá el **Access link**.
- **En la notebook:** Settings → **Remote Orca Servers** → **Add server** → pegá en **Access link** → **Name** (ej. `casa`) → **Add server**. Si dice **Disconnected**, tocá **Connect**.
- **Celular (opcional):** Orca Mobile (App Store: "Orca IDE"; Android: Google Play), con Tailscale conectado a la misma cuenta → **Pair**.

**Seguridad que hay que decir:** el Access link es **como una contraseña**: mandalo solo a tu propio equipo. Para cortar el acceso: Settings → Remote Orca Servers → Share this computer → **Revoke**. Claude Code, Codex y sus logins tienen que estar instalados **en la compu de casa**.

**Verificación:** en la notebook el servidor dice **Connected** y una sesión nueva abierta desde ahí aparece corriendo en la compu de casa (`ssh casa 'ps -ax | grep -c [c]laude'`).

## Paso 7 · Prueba de punta a punta y registro en el cerebro

1. Desde la notebook: abrí una sesión en la compu de casa, pedile algo chico ("listá los archivos de esta carpeta"), cerrá la notebook 1 minuto, volvé y confirmá que terminó.
2. Escribí `WIKI/compus.md` (si no existe, crealo y sumalo a `WIKI/index.md`): una fila por equipo con nombre, rol, sistema, RAM, núcleos, nombre en Tailscale y usuario ssh. **Sin IPs, sin links de Orca, sin contraseñas.**
3. Si existe `MEMORIA/`, una memoria corta: "La compu de casa es X; se entra con `ssh casa` y tmux; Orca la tiene como `casa`."
4. Entrada nueva **al principio** del changelog del mes, si existe.
5. Si el cerebro es un repo git: commit. Push solo si la persona ya lo hace habitualmente o lo pide.

## Cuidados (decilos al terminar)

- **Necesitás internet en las dos puntas.** Sin internet en casa, se corta.
- **Lo que prendés para probar, lo apagás.** Cualquier servicio que dejes corriendo en la compu de casa queda visible para todos tus equipos de Tailscale.
- **Claves y logins en una sola compu.** La notebook es una ventana: si la perdés, no perdiste nada.

Siguiente paso sugerido: `/optimizar-compu` en cada equipo y después `/repartir`.
