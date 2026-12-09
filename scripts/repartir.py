#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
repartir · manda cada trabajo de Claude Code a la compu que más conviene.

Regla: cada compu tiene un CUPO (cuántos trabajos aguanta a la vez). Nunca se
pasa de ese cupo. El trabajo va a la compu MÁS POTENTE que tenga lugar; si
llega al tope, pasa a la siguiente; si todas están llenas, queda en COLA y
sale solo cuando una se libera (con `repartir despachar` o `repartir vigilar`).

Primera vez:
    repartir instalar                         # deja el comando `repartir` en ~/.local/bin
    repartir configurar                       # mide tus compus y calcula el cupo
    repartir doctor                           # revisa que todo esté en orden

Mandar trabajos:
    repartir "resumí los cambios de la semana" -d ~/mi-cerebro
    repartir "renderizá el video del lunes" --necesita render
    repartir "..." --en casa                  # forzar una compu
    repartir "..." --permitir "Bash(ffmpeg *)"  # dejar correr un comando sin preguntar
    repartir -- "-una tarea que empieza con guion"
    repartir --archivo tarea.txt              # tarea larga desde un archivo (o "-" = stdin)

Mirar y ordenar:
    repartir estado          # cada compu: cupo, corriendo, memoria libre
    repartir ver             # tablero de trabajos: corriendo / terminó bien / falló
    repartir ver <nombre>    # las últimas líneas del log de ese trabajo
    repartir cola            # lo que espera
    repartir parar <nombre>  # corta un trabajo que está corriendo
    repartir quitar <nombre|número>   # saca algo de la cola
    repartir despachar | vigilar      # largar lo que espera (una vez / cada minuto)
    repartir limpiar         # borra logs de más de 30 días

Opciones globales: --simular (no toca ssh ni tmux; usa los datos "simulado" del
compus.json). La configuración vive en $REPARTIR_HOME (por defecto ~/.repartir).
Funciona en macOS y Linux. Python 3.9+ sin dependencias.
"""
import argparse
import contextlib
import fcntl
import json
import os
import platform
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

GB_POR_TRABAJO = 1.0
RESERVA_GB = 1.5
MODO_DEFECTO = "acceptEdits"
MODOS = ("acceptEdits", "auto", "plan", "dontAsk", "bypassPermissions")
MAX_INTENTOS = 3
DIAS_LIMPIAR = 30
PATH_EXTRA = 'export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"'
SUBCOMANDOS = {"configurar", "estado", "ver", "cola", "despachar", "vigilar", "ayuda",
               "doctor", "instalar", "parar", "quitar", "limpiar"}

SIMULAR = False


class Problema(Exception):
    """Error explicado para la persona: se imprime sin traceback."""


# ---------- archivos ----------
def home():
    return Path(os.environ.get("REPARTIR_HOME") or (Path.home() / ".repartir")).expanduser()


def archivo_compus():
    return home() / "compus.json"


def archivo_cola():
    return home() / "cola.jsonl"


def archivo_trabajos():
    return home() / "trabajos.jsonl"


def archivo_fallidos():
    return home() / "fallidos.jsonl"


@contextlib.contextmanager
def bloqueo():
    """Un solo proceso a la vez toca la cola y lanza (evita perder o duplicar trabajos)."""
    home().mkdir(parents=True, exist_ok=True)
    with open(home() / ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def escribir_atomico(ruta, texto):
    """Escribe en un temporal y lo renombra: nunca queda un archivo a medias."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(texto)
    os.replace(str(tmp), str(ruta))


def cargar_compus():
    p = archivo_compus()
    if not p.exists():
        return []
    try:
        datos = json.loads(p.read_text())
    except ValueError as e:
        raise Problema("%s está roto (%s). Arreglalo a mano, o borralo y corré `repartir configurar`." % (p, e))
    compus = datos.get("compus") if isinstance(datos, dict) else None
    if not isinstance(compus, list):
        raise Problema("%s no tiene la lista \"compus\". Borralo y corré `repartir configurar`." % p)
    vistos = set()
    for i, c in enumerate(compus, 1):
        if not isinstance(c, dict) or not isinstance(c.get("nombre"), str) or not c["nombre"].strip():
            raise Problema("En %s, la compu n.º %d no tiene \"nombre\"." % (p, i))
        if not isinstance(c.get("ssh", ""), str):
            raise Problema("En %s, «%s» tiene un \"ssh\" que no es texto." % (p, c["nombre"]))
        if c["nombre"] in vistos:
            raise Problema("En %s hay dos compus llamadas «%s»: cambiale el nombre a una." % (p, c["nombre"]))
        vistos.add(c["nombre"])
        c.setdefault("ssh", "local")
        c.setdefault("dir", "~")
        caps = c.get("capacidades") or []
        c["capacidades"] = [caps] if isinstance(caps, str) else list(caps)
    return compus


def guardar_compus(compus):
    escribir_atomico(archivo_compus(), json.dumps({"compus": compus}, ensure_ascii=False, indent=2) + "\n")


def _leer_jsonl(ruta, avisar=True):
    if not ruta.exists():
        return []
    items, rotas = [], []
    for linea in ruta.read_text().splitlines():
        if not linea.strip():
            continue
        try:
            obj = json.loads(linea)
            if not isinstance(obj, dict):
                raise ValueError("no es un objeto")
            items.append(obj)
        except ValueError:
            rotas.append(linea)
    if rotas:
        with open(ruta.with_name(ruta.stem + ".rotas"), "a") as f:
            f.write("".join(l + "\n" for l in rotas))
        escribir_atomico(ruta, "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))
        if avisar:
            print("⚠ %d línea(s) rota(s) en %s: las aparté en %s." % (len(rotas), ruta.name, ruta.stem + ".rotas"), file=sys.stderr)
    return items


def leer_cola():
    return _leer_jsonl(archivo_cola())


def escribir_cola(items):
    escribir_atomico(archivo_cola(), "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))


def leer_trabajos():
    return _leer_jsonl(archivo_trabajos())


def escribir_trabajos(items):
    escribir_atomico(archivo_trabajos(), "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))


def agregar_linea(ruta, obj):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "a") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


# ---------- cálculo ----------
def calcular_cupo(ram_gb, nucleos):
    """Cuántos trabajos a la vez: 1 cada 4 GB de RAM, nunca más que los núcleos, mínimo 1."""
    return max(1, min(int(nucleos), int(ram_gb) // 4))


def calcular_potencia(ram_gb, nucleos):
    return int(ram_gb) * int(nucleos)


def lista_necesita(necesita):
    """'render,gpu' o ['render'] o None → ['render', 'gpu']."""
    if not necesita:
        return []
    if isinstance(necesita, str):
        necesita = [necesita]
    out = []
    for n in necesita:
        out += [p.strip() for p in str(n).split(",") if p.strip()]
    return out


def puede(compu, medida, necesita=None, carpeta_propia=False, gb=GB_POR_TRABAJO, reserva=RESERVA_GB):
    """Devuelve (True, '') o (False, motivo)."""
    caps = compu.get("capacidades", [])
    for n in lista_necesita(necesita):
        if n not in caps:
            return False, "no tiene «%s»" % n
    if not medida.get("encendida"):
        return False, medida.get("motivo") or "apagada o sin conexión"
    if not carpeta_propia and medida.get("dir_ok") is False:
        return False, "no tiene la carpeta %s" % compu.get("dir", "~")
    if medida.get("corriendo", 0) >= compu.get("cupo", 1):
        return False, "en el tope (%d de %d)" % (medida.get("corriendo", 0), compu.get("cupo", 1))
    if medida.get("libre_gb", 0) < gb + reserva:
        return False, "poca memoria libre (%.1f GB)" % medida.get("libre_gb", 0)
    return True, ""


def candidatas(compus, medidas, necesita=None, en=None, carpeta_propia=False):
    """Todas las que pueden, de la más potente a la menos. Devuelve (lista, motivos)."""
    motivos, ok = {}, []
    for c in sorted(compus, key=lambda c: c.get("potencia", 0), reverse=True):
        if en and c["nombre"] != en:
            continue
        si, motivo = puede(c, medidas.get(c["nombre"], {}), necesita, carpeta_propia)
        if si:
            ok.append(c)
        else:
            motivos[c["nombre"]] = motivo
    return ok, motivos


def elegir(compus, medidas, necesita=None, en=None, carpeta_propia=False):
    """La más potente que puede. medidas = {nombre: medida}. Devuelve (compu|None, motivos)."""
    ok, motivos = candidatas(compus, medidas, necesita, en, carpeta_propia)
    return (ok[0] if ok else None), motivos


def nombre_seguro(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    n = re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-")[:30].strip("-")
    return n or "trabajo"


def nombre_unico(base, usados):
    if base not in usados:
        return base
    i = 2
    while "%s-%d" % (base, i) in usados:
        i += 1
    return "%s-%d" % (base, i)


def carpeta_shell(carpeta):
    """~ se expande en la compu destino; el resto va entre comillas."""
    if carpeta == "~":
        return '"$HOME"'
    if carpeta.startswith("~/"):
        return '"$HOME"/' + shlex.quote(carpeta[2:])
    return shlex.quote(carpeta)


def comando_lanzar(carpeta, nombre, modo=MODO_DEFECTO, permitir=()):
    """Comando de shell que se corre en la compu elegida (por ssh o local).

    La tarea NO va en el comando: llega por la entrada estándar, se guarda en
    ~/.repartir/tareas/<nombre>.txt y Claude la lee de ahí. Así no hay problemas
    con comillas, signos $ ni tareas que empiezan con guion o son muy largas.
    """
    tarea_f = '"$HOME/.repartir/tareas/%s.txt"' % nombre
    log = '"$HOME/.repartir/logs/%s.log"' % nombre
    args = ["-p", "--permission-mode", modo]
    if permitir:
        args += ["--allowedTools"] + list(permitir)
    interno = '%s; claude %s < %s > %s 2>&1; echo "__FIN__ $?" >> %s' % (
        PATH_EXTRA, " ".join(shlex.quote(a) for a in args), tarea_f, log, log)
    sesion = shlex.quote("=rep-" + nombre)
    return (
        PATH_EXTRA + "; "
        "command -v tmux >/dev/null 2>&1 || { echo FALTA_TMUX >&2; exit 5; }; "
        "command -v claude >/dev/null 2>&1 || { echo FALTA_CLAUDE >&2; exit 4; }; "
        "cd %s 2>/dev/null || { echo SIN_CARPETA >&2; exit 3; }; "
        "tmux has-session -t %s 2>/dev/null && { echo YA_EXISTE >&2; exit 6; }; "
        'mkdir -p "$HOME/.repartir/logs" "$HOME/.repartir/tareas" && cat > %s && '
        'tmux new-session -d -s %s -c "$PWD" %s'
    ) % (carpeta_shell(carpeta), sesion, tarea_f, shlex.quote("rep-" + nombre), shlex.quote(interno))


# ---------- ejecutar en una compu ----------
def host_local():
    return socket.gethostname().split(".")[0].lower()


def es_local(compu):
    if compu.get("ssh", "local") == "local":
        return True
    return bool(compu.get("host")) and compu["host"].split(".")[0].lower() == host_local()


def correr(compu, cmd, timeout=20, entrada=None):
    if es_local(compu):
        args = ["bash", "-lc", cmd]
    else:
        args = ["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", compu["ssh"], cmd]
    try:
        r = subprocess.run(args, input=entrada if entrada is not None else "", capture_output=True,
                           text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 255, "", "timed out"
    except OSError as e:
        return 255, "", str(e)


def motivo_ssh(compu, err, code=255):
    """Traduce el error de ssh a algo que se pueda arreglar."""
    alias = compu.get("ssh", "?")
    e = (err or "").lower()
    if "host key verification failed" in e:
        return "falta aceptar la llave de esa compu: conectate una vez a mano con `ssh %s` y respondé yes" % alias
    if "permission denied" in e:
        return "esa compu no tiene tu llave: corré `ssh-copy-id %s` (paso a paso en /conectar-compus)" % alias
    if "could not resolve hostname" in e:
        return "no encuentro «%s»: ¿Tailscale prendido en las dos y MagicDNS activo?" % alias
    if "connection refused" in e:
        return "rechaza la conexión: activá Inicio de sesión remoto (Remote Login) en esa compu"
    if "timed out" in e or "no route to host" in e or "host is down" in e:
        return "no contesta: apagada, dormida o sin Tailscale"
    primera = (err or "").strip().splitlines()
    return primera[-1][:160] if primera else "falló con código %d" % code


SCRIPT_MEDIR = r'''%s
if [ "$(uname)" = Darwin ]; then
  lvl=$(sysctl -n kern.memorystatus_level 2>/dev/null)
  mem=$(sysctl -n hw.memsize)
  if [ -n "$lvl" ]; then
    echo "libre_kb=$((mem / 1024 * lvl / 100))"
  else
    ps=$(sysctl -n hw.pagesize)
    vm_stat | awk -v ps="$ps" '/Pages free/{f=$3}/Pages inactive/{i=$3}/Pages speculative/{s=$3}END{gsub(/\./,"",f);gsub(/\./,"",i);gsub(/\./,"",s);printf "libre_kb=%%d\n",(f+i+s)*ps/1024}'
  fi
else
  awk '/MemAvailable/{print "libre_kb="$2}' /proc/meminfo
fi
echo "corriendo=$(tmux ls -F '#S' 2>/dev/null | grep -c '^rep-')"
%s
'''

SCRIPT_HARDWARE = r'''if [ "$(uname)" = Darwin ]; then
  echo "so=mac"; echo "ram_bytes=$(sysctl -n hw.memsize)"; echo "nucleos=$(sysctl -n hw.ncpu)"
else
  echo "so=linux"; awk '/MemTotal/{print "ram_bytes="$2*1024}' /proc/meminfo; echo "nucleos=$(nproc)"
fi
echo "host=$(hostname -s 2>/dev/null || hostname)"'''


def parsear(salida):
    d = {}
    for l in salida.splitlines():
        if "=" in l:
            k, v = l.split("=", 1)
            d[k.strip()] = v.strip()
    return d


def a_entero(valor, defecto=0):
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return defecto


def medir(compu, carpeta=None):
    if SIMULAR:
        m = dict(compu.get("simulado", {"encendida": True, "corriendo": 0, "libre_gb": 8.0}))
        return m
    extra = ""
    if carpeta:
        extra = "[ -d %s ] && echo dir_ok=1 || echo dir_ok=0" % carpeta_shell(carpeta)
    code, out, err = correr(compu, SCRIPT_MEDIR % (PATH_EXTRA, extra))
    if code != 0 and "libre_kb=" not in out:
        return {"encendida": False, "motivo": motivo_ssh(compu, err, code)}
    d = parsear(out)
    m = {"encendida": True,
         "corriendo": a_entero(d.get("corriendo")),
         "libre_gb": round(a_entero(d.get("libre_kb")) / 1048576, 1)}
    if carpeta:
        m["dir_ok"] = d.get("dir_ok") == "1"
    return m


def medir_todas(compus):
    return {c["nombre"]: medir(c, c.get("dir")) for c in compus}


MOTIVOS_LANZAR = {
    3: "no existe la carpeta %s en esa compu",
    4: "no encuentro `claude` en esa compu (corré `repartir doctor`)",
    5: "falta tmux en esa compu (Mac: `brew install tmux`)",
    6: "ya hay un trabajo corriendo con ese nombre",
}


def lanzar(compu, item):
    """Devuelve (True, '') o (False, motivo)."""
    carpeta = item.get("dir") or compu.get("dir") or "~"
    cmd = comando_lanzar(carpeta, item["nombre"], item.get("modo", MODO_DEFECTO), item.get("permitir") or ())
    if SIMULAR:
        falla = compu.get("simulado", {}).get("falla_lanzar")
        if falla:
            return False, falla
        print("  [simulado] en %s: %s" % (compu["nombre"], item["nombre"]))
        return True, ""
    code, _, err = correr(compu, cmd, timeout=30, entrada=item["tarea"])
    if code == 0:
        return True, ""
    if code in MOTIVOS_LANZAR:
        texto = MOTIVOS_LANZAR[code]
        return False, (texto % carpeta) if "%s" in texto else texto
    return False, motivo_ssh(compu, err, code)


def registrar(item, compu):
    agregar_linea(archivo_trabajos(), {
        "nombre": item["nombre"], "compu": compu["nombre"], "tarea": item["tarea"][:300],
        "dir": item.get("dir"), "modo": item.get("modo", MODO_DEFECTO),
        "ts": time.strftime("%Y-%m-%d %H:%M:%S")})


def intentar(item, compus, medidas):
    """Prueba las compus que pueden, en orden. Devuelve (compu|None, motivos, hubo_error_al_lanzar)."""
    ok, motivos = candidatas(compus, medidas, item.get("necesita"), item.get("en"), bool(item.get("dir")))
    error_lanzar = False
    for c in ok:
        bien, motivo = lanzar(c, item)
        if bien:
            m = medidas.setdefault(c["nombre"], {})
            m["corriendo"] = m.get("corriendo", 0) + 1
            m["libre_gb"] = m.get("libre_gb", 0) - GB_POR_TRABAJO
            registrar(item, c)
            return c, motivos, False
        motivos[c["nombre"]] = "no pude lanzar: " + motivo
        error_lanzar = True
    return None, motivos, error_lanzar


# ---------- comandos ----------
def exigir_compus():
    compus = cargar_compus()
    if not compus:
        raise Problema("Sin compus. Corré `repartir configurar`.")
    return compus


def cmd_configurar():
    compus = cargar_compus()
    if not compus:
        ejemplo = [{"nombre": "casa", "ssh": "casa", "dir": "~", "capacidades": ["render"]},
                   {"nombre": "notebook", "ssh": "local", "dir": "~", "capacidades": []}]
        guardar_compus(ejemplo)
        print("Creé %s con un ejemplo. Editá nombres y alias ssh (\"local\" = esta compu) y corré de nuevo `repartir configurar`." % archivo_compus())
        return 0
    for c in compus:
        if SIMULAR:
            d = {"ram_bytes": str(c.get("ram_gb", 8) * 1024 ** 3), "nucleos": str(c.get("nucleos", 8)), "so": c.get("so", "mac")}
        else:
            code, out, err = correr(c, SCRIPT_HARDWARE)
            if code != 0:
                print("✕ %-10s %s. La salteo." % (c["nombre"], motivo_ssh(c, err, code)))
                continue
            d = parsear(out)
        ram_bytes, nucleos = a_entero(d.get("ram_bytes")), a_entero(d.get("nucleos"))
        if ram_bytes <= 0 or nucleos <= 0:
            print("✕ %-10s no pude leer memoria o núcleos (respuesta rara). La salteo." % c["nombre"])
            continue
        c["so"] = d.get("so", "?")
        c["ram_gb"] = round(ram_bytes / 1024 ** 3)
        c["nucleos"] = nucleos
        if d.get("host"):
            c["host"] = d["host"]
        if not c.get("cupo_manual"):
            c["cupo"] = calcular_cupo(c["ram_gb"], c["nucleos"])
        c["potencia"] = calcular_potencia(c["ram_gb"], c["nucleos"])
        esta = "  (es esta compu: corro sin ssh)" if es_local(c) and c.get("ssh") != "local" else ""
        print("✓ %-10s %-5s %3d GB  %2d núcleos → cupo %d%s" % (c["nombre"], c["so"], c["ram_gb"], c["nucleos"], c["cupo"], esta))
    guardar_compus(compus)
    print("Guardado en %s. Para fijar un cupo a mano: \"cupo\": N y \"cupo_manual\": true." % archivo_compus())
    return 0


def cmd_estado():
    compus = exigir_compus()
    medidas = medir_todas(compus)
    print("%-10s %-10s %-6s %-10s %-10s %s" % ("compu", "estado", "cupo", "corriendo", "libre", "potencia"))
    for c in sorted(compus, key=lambda c: c.get("potencia", 0), reverse=True):
        m = medidas[c["nombre"]]
        est = "encendida" if m.get("encendida") else "apagada"
        nombre = c["nombre"] + ("*" if es_local(c) else "")
        print("%-10s %-10s %-6s %-10s %-10s %s" % (nombre, est, c.get("cupo", "?"),
              m.get("corriendo", "-"), ("%.1f GB" % m["libre_gb"]) if "libre_gb" in m else "-", c.get("potencia", "?")))
        if not m.get("encendida") and m.get("motivo"):
            print("           ↳ %s" % m["motivo"])
    print("* = esta compu · en cola: %d" % len(leer_cola()))
    fallidos = _leer_jsonl(archivo_fallidos(), avisar=False)
    if fallidos:
        print("no salieron después de %d intentos: %d (mirá %s)" % (MAX_INTENTOS, len(fallidos), archivo_fallidos()))
    return 0


def _despachar(compus, medidas, quiet=False):
    """Sin bloqueo: lo llama quien ya tiene el bloqueo."""
    cola = leer_cola()
    if not cola:
        return 0
    quedan, salieron = [], 0
    for item in cola:
        c, motivos, error_lanzar = intentar(item, compus, medidas)
        if c:
            print("→ de la cola a %s: %s" % (c["nombre"], item["nombre"]))
            salieron += 1
            continue
        if error_lanzar:
            item["intentos"] = item.get("intentos", 0) + 1
            item["ultimo_error"] = "; ".join("%s: %s" % kv for kv in motivos.items())
            if item["intentos"] >= MAX_INTENTOS:
                agregar_linea(archivo_fallidos(), item)
                print("✕ «%s» falló %d veces y salió de la cola (%s). Está en %s." % (
                    item["nombre"], item["intentos"], item["ultimo_error"], archivo_fallidos()))
                continue
        quedan.append(item)
    escribir_cola(quedan)
    if not quiet and not salieron:
        print("Cola: %d esperando, ninguna compu libre todavía." % len(quedan))
    return salieron


def despachar(compus=None, quiet=False):
    compus = compus if compus is not None else exigir_compus()
    with bloqueo():
        if not leer_cola():
            if not quiet:
                print("La cola está vacía.")
            return 0
        return _despachar(compus, medir_todas(compus), quiet)


def validar(compus, en, necesita):
    nombres = [c["nombre"] for c in compus]
    if en and en not in nombres:
        raise Problema("No tengo ninguna compu llamada «%s». Tus compus: %s." % (en, ", ".join(nombres)))
    posibles = [c for c in compus if not en or c["nombre"] == en]
    for n in lista_necesita(necesita):
        if not any(n in c.get("capacidades", []) for c in posibles):
            donde = ("«%s»" % en) if en else "ninguna compu"
            raise Problema("%s tiene «%s». Agregalo en \"capacidades\" de %s y probá de nuevo." % (
                donde[0].upper() + donde[1:], n, archivo_compus()))


def cmd_nuevo(tarea, carpeta, nombre, necesita, en, modo, permitir=()):
    tarea = (tarea or "").strip()
    if not tarea:
        raise Problema("La tarea está vacía. Ejemplo: repartir \"resumí los cambios de la semana\"")
    compus = exigir_compus()
    necesita = lista_necesita(necesita)
    validar(compus, en, necesita)
    with bloqueo():
        usados = {t.get("nombre") for t in leer_trabajos()} | {i.get("nombre") for i in leer_cola()}
        item = {"tarea": tarea, "dir": carpeta, "nombre": nombre_unico(nombre or nombre_seguro(tarea), usados),
                "necesita": necesita, "en": en, "modo": modo, "permitir": list(permitir),
                "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
        medidas = medir_todas(compus)       # se mide una sola vez
        _despachar(compus, medidas, quiet=True)
        c, motivos, _ = intentar(item, compus, medidas)
        if c:
            m = medidas[c["nombre"]]
            print("→ %s (%d de %d) · trabajo «%s» · log: ~/.repartir/logs/%s.log" % (
                c["nombre"], m.get("corriendo", 1), c.get("cupo", 1), item["nombre"], item["nombre"]))
            return 0
        cola = leer_cola() + [item]
        escribir_cola(cola)
    print("Ninguna compu puede ahora; «%s» queda en cola (%d esperando)." % (item["nombre"], len(cola)))
    for n, mot in motivos.items():
        print("  · %s: %s" % (n, mot))
    print("Sale solo con `repartir despachar` o dejando `repartir vigilar` abierto.")
    return 0


SCRIPT_ESTADOS = r'''%s
for n in %s; do
  if tmux has-session -t "=rep-$n" 2>/dev/null; then echo "$n=corriendo"
  elif [ -f "$HOME/.repartir/logs/$n.log" ]; then
    f=$(grep '^__FIN__' "$HOME/.repartir/logs/$n.log" | tail -n 1 | awk '{print $2}')
    if [ -n "$f" ]; then echo "$n=fin:$f"; else echo "$n=cortado"; fi
  else echo "$n=sin-log"; fi
done'''


def texto_estado(valor):
    if valor == "corriendo":
        return "⏳ corriendo"
    if valor == "fin:0":
        return "✓ terminó bien"
    if valor == "fin:parado":
        return "■ lo paraste"
    if valor and valor.startswith("fin:"):
        return "✕ falló (código %s)" % valor[4:]
    if valor == "cortado":
        return "✕ se cortó sin terminar (¿se apagó la compu?)"
    if valor == "sin-log":
        return "? sin log"
    return "? sin dato (compu sin conexión)"


def estados_en(compu, nombres):
    if not nombres:
        return {}
    if SIMULAR:
        return {n: "corriendo" for n in nombres}
    code, out, _ = correr(compu, SCRIPT_ESTADOS % (PATH_EXTRA, " ".join(shlex.quote(n) for n in nombres)))
    return parsear(out)


def cmd_ver(nombre=None, cuantos=15):
    compus = exigir_compus()
    por_nombre = {c["nombre"]: c for c in compus}
    trabajos = leer_trabajos()
    if nombre:
        seguro = nombre if re.match(r"^[a-z0-9-]+$", nombre) else nombre_seguro(nombre)
        donde = [por_nombre[t["compu"]] for t in trabajos if t.get("nombre") == seguro and t.get("compu") in por_nombre]
        for c in (donde[-1:] or compus):
            cmd = 'tail -n 40 "$HOME/.repartir/logs/%s.log" 2>/dev/null' % seguro
            if SIMULAR:
                print("[simulado] %s: %s" % (c["nombre"], cmd))
                continue
            _, out, _ = correr(c, cmd)
            if out.strip():
                lineas = [l for l in out.rstrip().splitlines() if not l.startswith("__FIN__")]
                estado = estados_en(c, [seguro]).get(seguro)
                print("── %s · %s · %s ──" % (seguro, c["nombre"], texto_estado(estado)))
                print("\n".join(lineas) if lineas else "(todavía no escribió nada)")
                return 0
        print("No encontré el log de «%s». Mirá los nombres con `repartir ver`." % seguro)
        return 1
    recientes = trabajos[-cuantos:]
    if not recientes:
        print("Todavía no mandaste trabajos. Probá: repartir \"resumí los cambios de la semana\"")
    else:
        estados = {}
        for cn in sorted({t.get("compu") for t in recientes}):
            if cn in por_nombre:
                estados[cn] = estados_en(por_nombre[cn], [t["nombre"] for t in recientes if t.get("compu") == cn])
        print("%-32s %-10s %-17s %s" % ("trabajo", "compu", "mandado", "estado"))
        for t in recientes:
            est = estados.get(t.get("compu"), {}).get(t["nombre"])
            print("%-32s %-10s %-17s %s" % (t["nombre"], t.get("compu", "?"), t.get("ts", "")[:16], texto_estado(est)))
    cola = leer_cola()
    if cola:
        print("en cola: %d (repartir cola)" % len(cola))
    return 0


def cmd_cola():
    cola = leer_cola()
    if not cola:
        print("La cola está vacía.")
    for i, it in enumerate(cola, 1):
        nec = lista_necesita(it.get("necesita"))
        extra = (" · necesita " + ",".join(nec)) if nec else ""
        if it.get("intentos"):
            extra += " · %d intento(s) fallido(s): %s" % (it["intentos"], it.get("ultimo_error", ""))
        print("%d. %s · %s%s" % (i, it["nombre"], it["tarea"][:70], extra))
    return 0


def cmd_parar(nombre):
    compus = exigir_compus()
    por_nombre = {c["nombre"]: c for c in compus}
    seguro = nombre if re.match(r"^[a-z0-9-]+$", nombre) else nombre_seguro(nombre)
    trabajos = [t for t in leer_trabajos() if t.get("nombre") == seguro and t.get("compu") in por_nombre]
    if not trabajos:
        raise Problema("No encontré el trabajo «%s». Mirá los nombres con `repartir ver`." % seguro)
    c = por_nombre[trabajos[-1]["compu"]]
    cmd = ('%s; tmux kill-session -t %s 2>/dev/null && echo "__FIN__ parado" >> "$HOME/.repartir/logs/%s.log" && echo parado'
           % (PATH_EXTRA, shlex.quote("=rep-" + seguro), seguro))
    if SIMULAR:
        print("[simulado] %s: paro %s" % (c["nombre"], seguro))
        return 0
    code, out, err = correr(c, cmd)
    if "parado" in out:
        print("■ Paré «%s» en %s." % (seguro, c["nombre"]))
        return 0
    if code == 255:
        raise Problema("No pude hablar con %s: %s" % (c["nombre"], motivo_ssh(c, err, code)))
    print("«%s» ya no estaba corriendo en %s." % (seguro, c["nombre"]))
    return 0


def cmd_quitar(cual):
    with bloqueo():
        cola = leer_cola()
        if cual.isdigit() and 1 <= int(cual) <= len(cola):
            idx = int(cual) - 1
        else:
            idx = next((i for i, it in enumerate(cola) if it.get("nombre") == cual), None)
        if idx is None:
            raise Problema("No hay «%s» en la cola. Mirala con `repartir cola`." % cual)
        item = cola.pop(idx)
        escribir_cola(cola)
    print("Saqué «%s» de la cola (quedan %d)." % (item["nombre"], len(cola)))
    return 0


def cmd_limpiar(dias=DIAS_LIMPIAR):
    compus = exigir_compus()
    cmd = ('find "$HOME/.repartir/logs" "$HOME/.repartir/tareas" -type f -mtime +%d -print -delete 2>/dev/null | wc -l'
           % int(dias))
    for c in compus:
        if SIMULAR:
            print("[simulado] %s: %s" % (c["nombre"], cmd))
            continue
        code, out, err = correr(c, cmd)
        if code == 0:
            print("✓ %-10s borré %s archivo(s) de más de %d días" % (c["nombre"], out.strip() or "0", dias))
        else:
            print("✕ %-10s %s" % (c["nombre"], motivo_ssh(c, err, code)))
    limite = time.strftime("%Y-%m-%d", time.localtime(time.time() - dias * 86400))
    with bloqueo():
        trabajos = leer_trabajos()
        quedan = [t for t in trabajos if t.get("ts", "9999")[:10] >= limite]
        escribir_trabajos(quedan)
    print("Registro: saqué %d trabajo(s) viejo(s)." % (len(trabajos) - len(quedan)))
    return 0


SCRIPT_DOCTOR = r'''%s
echo "so=$(uname)"
echo "host=$(hostname -s 2>/dev/null || hostname)"
if command -v claude >/dev/null 2>&1; then
  echo "claude=$(claude --version 2>/dev/null | head -n 1)"
  if claude auth status --json 2>/dev/null | grep -Eq '"loggedIn" *: *true'; then echo auth=1; else echo auth=0; fi
else echo claude=; fi
if command -v tmux >/dev/null 2>&1; then echo "tmux=$(tmux -V)"; else echo tmux=; fi
[ -d %s ] && echo dir=1 || echo dir=0
if [ "$(uname)" = Darwin ]; then ls "$HOME/Desktop" >/dev/null 2>&1 && echo escritorio=1 || echo escritorio=0; fi
'''


def cmd_doctor():
    problemas = 0

    def bien(texto):
        print("  ✓ " + texto)

    def mal(texto, arreglo):
        nonlocal problemas
        problemas += 1
        print("  ✕ %s\n      → %s" % (texto, arreglo))

    print("Esta compu (%s)" % host_local())
    v = sys.version_info
    bien("Python %d.%d" % (v.major, v.minor)) if v >= (3, 9) else mal(
        "Python %d.%d (hace falta 3.9 o más)" % (v.major, v.minor), "actualizá Python (Mac: `xcode-select --install`)")
    instalado = shutil.which("repartir")
    if not instalado:
        mal("el comando `repartir` no está en el PATH", "corré `python3 scripts/repartir.py instalar`")
    elif es_nuestro(Path(instalado)):
        bien("el comando `repartir` está instalado")
    else:
        mal("`repartir` en %s es otro programa, no este" % instalado,
            "usá `python3 scripts/repartir.py ...` o instalalo en otra carpeta: `python3 scripts/repartir.py instalar ~/bin`")
    compus = cargar_compus()      # si está roto, Problema lo explica
    if not compus:
        mal("no hay compus configuradas", "corré `repartir configurar`")
        print("\n%d cosa(s) para arreglar." % problemas)
        return 1
    bien("%s se lee bien (%d compus)" % (archivo_compus(), len(compus)))
    for c in compus:
        print("\n%s (%s)" % (c["nombre"], "esta compu" if es_local(c) else "ssh " + c["ssh"]))
        if SIMULAR:
            bien("[simulado] no reviso por ssh")
            continue
        code, out, err = correr(c, SCRIPT_DOCTOR % (PATH_EXTRA, carpeta_shell(c.get("dir") or "~")), timeout=40)
        d = parsear(out)
        if "so" not in d:
            mal("no me puedo conectar: " + motivo_ssh(c, err, code), "seguí /conectar-compus en esta compu")
            continue
        bien("conecta (%s)" % ("local" if es_local(c) else "ssh"))
        if d.get("claude"):
            bien("Claude Code " + d["claude"])
            if d.get("auth") == "1":
                bien("Claude Code tiene la sesión iniciada")
            else:
                mal("Claude Code no tiene sesión" + ("" if es_local(c) else " cuando entro por ssh"),
                    "en una Mac la sesión vive en el Llavero, que por ssh está cerrado. En esa compu corré "
                    "`claude setup-token`, copiá el token y guardalo en ~/.zshenv como "
                    "`export CLAUDE_CODE_OAUTH_TOKEN=...` (después `chmod 600 ~/.zshenv`). Paso a paso en /conectar-compus")
        else:
            mal("no encuentro `claude`", "instalalo en esa compu: `curl -fsSL https://claude.ai/install.sh | bash`")
        if d.get("tmux"):
            bien(d["tmux"])
        else:
            mal("falta tmux", "Mac: `brew install tmux` · Linux: `sudo apt install tmux`")
        if d.get("dir") == "1":
            bien("existe la carpeta %s" % c.get("dir", "~"))
        else:
            mal("no existe la carpeta %s" % c.get("dir", "~"), "corregí \"dir\" en %s" % archivo_compus())
        if d.get("escritorio") == "0" and not es_local(c):
            mal("por ssh no puedo leer el Escritorio ni Documentos",
                "en esa Mac: Ajustes → General → Compartir → Inicio de sesión remoto (i) → «Permitir acceso total al disco para usuarios remotos» "
                "(en inglés: Settings → General → Sharing → Remote Login (i) → «Allow full disk access for remote users»)")
        if c.get("host") and d.get("host") and d["host"].lower() != c["host"].lower():
            mal("responde otra compu (%s) que la que configuraste (%s)" % (d["host"], c["host"]), "revisá el alias ssh y corré `repartir configurar`")
    print("\n" + ("Todo en orden." if not problemas else "%d cosa(s) para arreglar." % problemas))
    return 0 if not problemas else 1


def es_nuestro(ruta):
    """¿Ese `repartir` apunta a este script?"""
    try:
        return str(Path(__file__).resolve()) in ruta.read_text(errors="ignore") or ruta.resolve() == Path(__file__).resolve()
    except OSError:
        return False


def cmd_instalar(destino=None):
    origen = Path(__file__).resolve()
    carpeta = Path(destino).expanduser() if destino else Path.home() / ".local" / "bin"
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / "repartir"
    if ruta.exists() and not es_nuestro(ruta):
        raise Problema("Ya hay otro comando `repartir` en %s que no es este. No lo piso: instalalo en otra carpeta, "
                       "por ejemplo `python3 scripts/repartir.py instalar ~/bin`." % ruta)
    ruta.write_text('#!/bin/sh\nexec python3 %s "$@"\n' % shlex.quote(str(origen)))
    ruta.chmod(0o755)
    print("✓ Instalé `repartir` en %s (apunta a %s)." % (ruta, origen))
    en_path = [Path(p).expanduser().resolve() for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    if carpeta.resolve() not in en_path:
        shell = os.path.basename(os.environ.get("SHELL", "zsh"))
        rc = "~/.zshrc" if shell == "zsh" else ("~/.bash_profile" if platform.system() == "Darwin" else "~/.bashrc")
        print("⚠ %s no está en tu PATH. Corré esto una vez y abrí una Terminal nueva:" % carpeta)
        print("    echo 'export PATH=\"%s:$PATH\"' >> %s" % (str(carpeta).replace(str(Path.home()), "$HOME"), rc))
    return 0


def cmd_vigilar(cada=60):
    print("Vigilando la cola cada %d s (Ctrl+C para cortar)." % cada)
    try:
        while True:
            try:
                despachar(quiet=True)
            except Problema as e:
                print("✕ %s" % e, file=sys.stderr)
            except Exception as e:      # una vuelta mala no corta la vigilancia
                print("✕ error en esta vuelta: %s" % e, file=sys.stderr)
            time.sleep(cada)
    except KeyboardInterrupt:
        print("\nListo, dejé de vigilar. Lo que quedó en cola sigue ahí.")
        return 0


def confirmar_bypass():
    if not sys.stdin.isatty():
        print("⚠ --modo bypassPermissions: Claude va a poder hacer cualquier cosa sin preguntar.", file=sys.stderr)
        return True
    r = input("⚠ bypassPermissions deja que Claude haga cualquier cosa en esa compu sin preguntar. ¿Seguro? (s/N) ")
    return r.strip().lower() in ("s", "si", "sí", "y", "yes")


def main(argv=None):
    global SIMULAR
    argv = list(sys.argv[1:] if argv is None else argv)
    corte = argv.index("--") if "--" in argv else len(argv)
    if "--simular" in argv[:corte]:
        SIMULAR = True
        argv.remove("--simular")
    try:
        return _main(argv)
    except Problema as e:
        print("✕ %s" % e, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCortado.", file=sys.stderr)
        return 130


def _main(argv):
    if not argv or argv[0] in ("ayuda", "-h", "--help"):
        print(__doc__)
        return 0
    sub, resto = argv[0], argv[1:]
    if sub == "configurar":
        return cmd_configurar()
    if sub == "estado":
        return cmd_estado()
    if sub == "ver":
        return cmd_ver(resto[0] if resto else None)
    if sub == "cola":
        return cmd_cola()
    if sub == "despachar":
        despachar()
        return 0
    if sub == "vigilar":
        return cmd_vigilar()
    if sub == "doctor":
        return cmd_doctor()
    if sub == "instalar":
        return cmd_instalar(resto[0] if resto else None)
    if sub == "limpiar":
        return cmd_limpiar()
    if sub in ("parar", "quitar"):
        if not resto:
            raise Problema("Decime cuál: repartir %s <nombre>" % sub)
        return cmd_parar(resto[0]) if sub == "parar" else cmd_quitar(resto[0])
    p = argparse.ArgumentParser(prog="repartir", description="Manda un trabajo de Claude Code a la compu que más conviene.")
    p.add_argument("tarea", nargs="*", help="lo que tiene que hacer Claude (si empieza con guion: repartir -- \"-...\")")
    p.add_argument("--archivo", help="leer la tarea de un archivo (\"-\" = entrada estándar)")
    p.add_argument("-d", "--dir", default=None, help="carpeta donde trabaja (en la compu destino)")
    p.add_argument("-n", "--nombre", default=None)
    p.add_argument("--necesita", action="append", default=None, help="capacidad requerida; varias con coma: render,gpu")
    p.add_argument("--en", default=None, help="forzar una compu por nombre")
    p.add_argument("--modo", default=MODO_DEFECTO, choices=MODOS, help="permission-mode de Claude Code (defecto acceptEdits)")
    p.add_argument("--permitir", action="append", default=[], metavar="HERRAMIENTA",
                   help="herramienta que puede usar sin preguntar, ej. \"Bash(ffmpeg *)\" (se repite)")
    a = p.parse_args(argv)
    tarea = " ".join(a.tarea)
    if a.archivo:
        if tarea:
            raise Problema("Usá la tarea escrita o --archivo, no las dos.")
        try:
            tarea = sys.stdin.read() if a.archivo == "-" else Path(a.archivo).expanduser().read_text()
        except OSError as e:
            raise Problema("No pude leer %s: %s" % (a.archivo, e.strerror or e))
    if a.modo == "bypassPermissions" and not confirmar_bypass():
        print("No mandé nada.")
        return 1
    nombre = nombre_seguro(a.nombre) if a.nombre else None
    return cmd_nuevo(tarea, a.dir, nombre, a.necesita, a.en, a.modo, a.permitir)


if __name__ == "__main__":
    sys.exit(main())
