---
name: conectar-compus
description: Conecta dos o más computadoras con Tailscale para dejar Claude Code trabajando en una compu de casa y manejarla desde la notebook o el celular, con ssh + tmux y Orca. Guía paso a paso, ejecuta lo que puede y verifica cada paso. Usar con /conectar-compus, "conectá mis compus", "quiero manejar Claude Code desde otro lado", "configurá Tailscale" o "/conectar-compus estado" para revisar todo.
argument-hint: "[opcional: un paso para rehacer, ej. \"orca\", o \"estado\"]"
---

# /conectar-compus — tu compu trabaja en casa, vos la manejás desde donde estés

Objetivo: que al terminar, la persona abra una sesión de Claude Code **que corre en la compu de casa** desde su notebook (y si quiere, desde el celular), y que eso quede anotado en su cerebro.

Lo importante, dicho una vez: **no se corre ningún modelo en la compu.** La inteligencia es la del plan de Claude de la persona (en la nube). Lo que corre en la compu es el agente, con sus archivos, sus sesiones y sus herramientas.

## Reglas de esta skill

- **Un paso por vez, y cada paso se verifica** antes de pasar al siguiente. Si un paso falla, se arregla ahí.
- Lo que pide **contraseña, permisos del sistema o iniciar sesión** lo hace la persona. Marcalo así: **👉 lo corrés vos:** escribí `!` y el comando en Claude Code, o pegalo en la Terminal. Esperá que confirme. Nunca le pidas que te pegue una contraseña.
- Los nombres de menús van **en español y en inglés**, porque cada uno tiene la compu en su idioma.
- Detectá el sistema con `uname` (Darwin = Mac, Linux). En Windows: guiá Tailscale y Orca por la interfaz; ssh + tmux se reemplazan por Orca (o WSL si la persona ya lo usa).
- No abras puertos a internet ni cambies el router. Todo pasa por la red privada de Tailscale.
- Cuando verifiques por ssh, empezá el comando con `export PATH=/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH;` (por ssh no se cargan los programas de Homebrew).
- Si `$ARGUMENTS` nombra un paso, hacé solo ese. Si es `estado`, saltá a **Revisar todo** al final.

## Paso 1 · Roles

Preguntá (con opciones si tu herramienta tiene selector):
1. ¿Cuál compu se queda en casa trabajando? **(reco: la más potente, enchufada)**
2. ¿Desde dónde la vas a manejar? A) otra compu · B) el celular · C) las dos **(reco)**
3. ¿Qué sistema tiene cada una? (Mac / Linux / Windows) ¿La de casa es notebook o de escritorio?

Si estás corriendo en la compu de casa, anotá RAM y núcleos: Mac `sysctl -n hw.memsize hw.ncpu`, Linux `free -g; nproc`.

## Paso 2 · Tailscale en todos los equipos

Tailscale arma una red privada entre tus equipos: se ven entre sí como si estuvieran en la misma casa, sin abrir nada a internet. El plan **Personal es gratis para uso personal (no comercial)**; para una empresa hay planes pagos (tailscale.com/pricing).

- **Mac:** https://tailscale.com/download (App Store o .pkg) o `brew install --cask tailscale-app`. Al abrirlo, macOS pide permitir una **configuración de VPN / extensión del sistema** (VPN configuration / system extension): la persona toca Permitir (Allow). Después, ícono en la barra de menú → **Log in** → se abre el navegador.
- **Linux:** `curl -fsSL https://tailscale.com/install.sh | sh` y después **👉 lo corrés vos:** `sudo tailscale up` (muestra un link para iniciar sesión).
- **Windows / iPhone / Android:** desde tailscale.com/download o la tienda de apps.
- **Regla de oro: la MISMA cuenta en todos los equipos.**

**Verificación:** `tailscale status`. En Mac con la app, si el comando no existe, usá `/Applications/Tailscale.app/Contents/MacOS/Tailscale status` (o instalá el comando desde el menú de la app: Settings → CLI integration, si tu versión lo ofrece). También sirve la lista de https://login.tailscale.com/admin/machines. Tienen que aparecer todos los equipos como conectados.

Anotá el **nombre** de la compu de casa (ej. `compu-casa`): es el que se usa para conectarse, gracias a **MagicDNS** (viene activado; se revisa en la consola de Tailscale → DNS). Si el nombre no resuelve, usá la dirección que da `tailscale ip -4` en la compu de casa (empieza con `100.`).

## Paso 3 · Que la compu de casa no se duerma

Si se duerme, se corta todo. La pantalla se puede apagar; la compu no.

- **Mac notebook:** Ajustes del Sistema → Batería → Opciones… → activá **«Evitar el reposo automático con el adaptador de corriente cuando la pantalla está apagada»** (en inglés: System Settings → Battery → Options… → **«Prevent automatic sleeping on power adapter when the display is off»**). Tiene que quedar **enchufada** y **con la tapa abierta**: con la tapa cerrada se duerme igual (salvo que tenga monitor externo).
- **Mac de escritorio** (mini, Studio, iMac): Ajustes del Sistema → **Energía** (Energy) → activá **«Evitar el reposo automático cuando la pantalla está apagada»** (Prevent automatic sleeping when the display is off).
- Alternativa por terminal en Mac: **👉 lo corrés vos:** `sudo pmset -c sleep 0`.
- **Linux:** **👉 lo corrés vos:** `sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target` (para deshacerlo: `sudo systemctl unmask` con los mismos nombres).

**Verificación:** Mac `pmset -g | grep -E "^ *sleep"` muestra `sleep 0` con cargador.

Consejo para decir: si es notebook, su batería aguanta un corte de luz corto. Lo que se cae es el **router**: si en tu zona se corta seguido, una batería chica para el router te salva.

## Paso 4 · Abrir la puerta (ssh) con llave

**En la compu de casa:**
- **Mac:** Ajustes del Sistema → General → Compartir → **Inicio de sesión remoto** (System Settings → General → Sharing → **Remote Login**). Lo activa la persona. Después tocá la **(i)** al lado y activá **«Permitir acceso total al disco para usuarios remotos»** («Allow full disk access for remote users»): sin eso, por ssh Claude no puede leer el Escritorio ni Documentos.
- **Linux (Ubuntu/Debian):** **👉 lo corrés vos:** `sudo apt install openssh-server && sudo systemctl enable --now ssh`. Fedora: `sudo dnf install openssh-server && sudo systemctl enable --now sshd`.
- Usuario de la compu de casa: `whoami` (corrido en esa compu).

**En la notebook:**
1. ¿Ya tenés llave? `ls ~/.ssh/id_ed25519.pub`. Si no existe: `ssh-keygen -t ed25519` (Enter a todo).
2. **👉 lo corrés vos** (pide la contraseña de la compu de casa una sola vez): `ssh-copy-id USUARIO@compu-casa`
3. Alias para no escribir todo: agregá a `~/.ssh/config` de la notebook:
   ```
   Host casa
     HostName compu-casa
     User USUARIO
     ServerAliveInterval 30
   ```
4. **👉 lo corrés vos** la primera vez: `ssh casa` y respondé `yes` a la pregunta de la llave. Después `exit`.

**Verificación:**
- `ssh casa 'echo ok'` responde `ok` sin pedir contraseña.
- Mac: `ssh casa 'ls ~/Desktop >/dev/null && echo escritorio-ok'` responde `escritorio-ok`. Si da *Operation not permitted*, falta el acceso total al disco de arriba.

Si falla, el error dice qué es: *Host key verification failed* → falta el paso 4; *Permission denied (publickey)* → falta el paso 2; *Could not resolve hostname* → Tailscale apagado o el nombre está mal; *Connection refused* → Inicio de sesión remoto apagado.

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

**Sesión de Claude por ssh (Mac).** En una Mac la sesión de Claude Code se guarda en el **Llavero** (Keychain), y por ssh el Llavero está cerrado: Claude dice que no tenés sesión aunque en la pantalla de esa compu sí la tengas. Se arregla una vez, **en la compu de casa**:
1. **👉 lo corrés vos:** `claude setup-token` (te abre el navegador y te da un token largo).
2. **👉 lo corrés vos**, pegando el token: `echo 'export CLAUDE_CODE_OAUTH_TOKEN=EL-TOKEN' >> ~/.zshenv && chmod 600 ~/.zshenv`
3. El token es **como una contraseña**: no lo pegues en el chat ni lo subas a ningún repo.

**Verificación:** `ssh casa 'export PATH=/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH; tmux -V && claude --version && claude auth status --text'` responde las versiones y que hay sesión iniciada. (Con el repartidor instalado, `repartir doctor` revisa todo esto solo.)

## Paso 6 · Orca: todas las sesiones en un solo lugar

Orca es una app gratuita para ver y manejar varias sesiones de agentes (Claude Code, Codex…) y puede manejar las de otra compu. Docs: https://orca.dev/docs/remote-servers. **Los servidores remotos están en beta:** si algo no coincide con lo que ves, guiate por los nombres de los botones.

- **Descarga (en las dos compus):** https://orca.dev/download, o `brew install --cask stablyai/orca/orca`. Ojo: usá el nombre completo; `orca` a secas es otro programa.

**En la compu de casa** (Orca abierto; verificado en Orca 1.4.293):
1. **Settings** → **Remote Orca Servers**.
2. En la tarjeta **This computer**, tocá **Share** (si ya creaste links antes, el botón dice **Manage**).
3. Se abre **Share this computer**. En **Who will open the link**, elegí **Another device** (las otras opciones son *This computer* y *Custom address*).
4. En **Address**, elegí la dirección de Tailscale (empieza con `100.`). Si no aparece, tocá el botón de refrescar que está al lado.
5. Tocá **Create link** y copiá el **Access link** (empieza con `orca://pair?code=`).
6. Leé el aviso con la persona: *«Anyone with the link can run commands as you on this computer until you revoke it»* (cualquiera con el link puede correr comandos como vos en esta compu hasta que lo revoques).

**En la notebook:**
1. **Settings** → **Remote Orca Servers** → **+ Add server**. Se abre un menú con tres opciones: **Paste access link**, **Install via SSH** y **Cloud VM**.
2. Elegí **Paste access link**.
3. Pegá en **Access link**, poné un nombre en **Name (optional)** (ej. `casa`) y tocá **+ Add server** (o **Cancel** para salir).
4. Si después dice **Disconnected**, tocá **Connect**.

Si la compu de casa no tiene pantalla, el mismo diálogo lo dice: *«Running Orca without a window? On that computer, run `orca serve --pairing-address <address>`»* (con la dirección `100.` de Tailscale).

**Celular (opcional, sin verificar paso a paso):** Orca Mobile (en la App Store figura como Orca IDE; Android en Google Play), con Tailscale conectado a la misma cuenta, y emparejalo con un link creado para ese equipo.

**Seguridad:** el Access link es **como una contraseña**: mandalo solo a tu propio equipo. Para cortar el acceso: en la compu de casa, Settings → Remote Orca Servers → **Manage** → en **Active links**, **Revoke**. Claude Code, Codex y sus logins tienen que estar instalados **en la compu de casa**.

**Verificación:** en la notebook el servidor dice **Connected** y una sesión nueva abierta desde ahí aparece corriendo en la compu de casa: `ssh casa 'pgrep -fl claude'`.

## Paso 7 · Prueba de punta a punta y registro en el cerebro

1. Desde la notebook: abrí una sesión en la compu de casa, pedile algo chico ("listá los archivos de esta carpeta"), cerrá la notebook 1 minuto, volvé y confirmá que terminó.
2. Escribí `WIKI/compus.md` (solo si el cerebro tiene `WIKI/`; sumalo a `WIKI/index.md`): una fila por equipo con nombre, rol, sistema, RAM, núcleos, nombre en Tailscale y usuario ssh. **Sin IPs, sin links de Orca, sin tokens, sin contraseñas.**
3. Si existe `MEMORIA/`, una memoria corta: "La compu de casa es X; se entra con `ssh casa` y tmux; Orca la tiene como `casa`."
4. Entrada nueva **al principio** del changelog del mes, si existe.
5. Si el cerebro es un repo git: commit. Push solo si la persona ya lo hace habitualmente o lo pide.

## Revisar todo (`/conectar-compus estado`)

Corré y mostrá una lista ✓/✕ con el arreglo de cada ✕:
- `tailscale status` → las compus conectadas.
- `ssh casa 'echo ok'` → entra sin contraseña.
- Mac: `ssh casa 'ls ~/Desktop >/dev/null && echo ok'` → acceso total al disco.
- `ssh casa 'export PATH=/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH; claude --version; claude auth status --text; tmux -V'`.
- Mac: `ssh casa 'pmset -g | grep -E "^ *sleep"'` → `sleep 0`.
- Orca: que la persona confirme que la notebook dice **Connected**.
- Si está instalado el repartidor: `repartir doctor`.

## Cuidados (decilos al terminar)

- **Necesitás internet en las dos puntas.** Sin internet en casa, se corta.
- **Lo que prendés para probar, lo apagás.** Cualquier servicio que dejes corriendo en la compu de casa queda visible para todos tus equipos de Tailscale.
- **Claves y logins en una sola compu.** La notebook es una ventana: si la perdés, no perdiste nada.

Siguiente paso sugerido: `/optimizar-compu` en cada equipo y después `/repartir`.
