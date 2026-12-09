#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
repartir · manda cada trabajo de Claude Code a la compu que más conviene.

Regla: cada compu tiene un CUPO (cuántos trabajos aguanta a la vez). Nunca se
pasa de ese cupo. El trabajo va a la compu MÁS POTENTE que tenga lugar; si
llega al tope, pasa a la siguiente; si todas están llenas, queda en COLA y
sale solo cuando una se libera (con `repartir despachar` o `repartir vigilar`).

    repartir configurar                       # mide tus compus y calcula el cupo
    repartir "resumí los cambios de la semana" -d ~/mi-cerebro
    repartir "renderizá el video del lunes" --necesita render
    repartir "..." --en casa                  # forzar una compu
    repartir estado | ver [nombre] | cola | despachar | vigilar

Opciones globales: --simular (no toca ssh ni tmux; usa los datos "simulado" del
compus.json). La configuración vive en $REPARTIR_HOME (por defecto ~/.repartir).
Funciona en macOS y Linux. Python 3.9+ sin dependencias.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

GB_POR_TRABAJO = 1.0
RESERVA_GB = 1.5
MODO_DEFECTO = "acceptEdits"
PATH_EXTRA = 'export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"'
SUBCOMANDOS = {"configurar", "estado", "ver", "cola", "despachar", "vigilar", "ayuda"}

SIMULAR = False


# ---------- archivos ----------
def home():
    return Path(os.environ.get("REPARTIR_HOME") or (Path.home() / ".repartir")).expanduser()


def archivo_compus():
    return home() / "compus.json"


def archivo_cola():
    return home() / "cola.jsonl"


def cargar_compus():
    p = archivo_compus()
    if not p.exists():
        return []
    return json.loads(p.read_text()).get("compus", [])


def guardar_compus(compus):
    home().mkdir(parents=True, exist_ok=True)
    archivo_compus().write_text(json.dumps({"compus": compus}, ensure_ascii=False, indent=2) + "\n")


def leer_cola():
    p = archivo_cola()
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def escribir_cola(items):
    home().mkdir(parents=True, exist_ok=True)
    archivo_cola().write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))


# ---------- cálculo ----------
def calcular_cupo(ram_gb, nucleos):
    """Cuántos trabajos a la vez: 1 cada 4 GB de RAM, nunca más que los núcleos, mínimo 1."""
    return max(1, min(int(nucleos), int(ram_gb) // 4))


def calcular_potencia(ram_gb, nucleos):
    return int(ram_gb) * int(nucleos)


def puede(compu, medida, necesita=None, gb=GB_POR_TRABAJO, reserva=RESERVA_GB):
    """Devuelve (True, '') o (False, motivo)."""
    if necesita and necesita not in compu.get("capacidades", []):
        return False, "no tiene «%s»" % necesita
    if not medida.get("encendida"):
        return False, "apagada o sin conexión"
    if medida.get("dir_ok") is False:
        return False, "no tiene la carpeta"
    if medida.get("corriendo", 0) >= compu.get("cupo", 1):
        return False, "en el tope (%d de %d)" % (medida.get("corriendo", 0), compu.get("cupo", 1))
    if medida.get("libre_gb", 0) < gb + reserva:
        return False, "poca memoria libre (%.1f GB)" % medida.get("libre_gb", 0)
    return True, ""


def elegir(compus, medidas, necesita=None, en=None):
    """La más potente que puede. medidas = {nombre: medida}. Devuelve (compu|None, motivos)."""
    motivos = {}
    orden = sorted(compus, key=lambda c: c.get("potencia", 0), reverse=True)
    for c in orden:
        if en and c["nombre"] != en:
            continue
        ok, motivo = puede(c, medidas.get(c["nombre"], {}), necesita)
        if ok:
            return c, motivos
        motivos[c["nombre"]] = motivo
    return None, motivos


def nombre_seguro(texto):
    n = re.sub(r"[^a-z0-9]+", "-", texto.lower()).strip("-")[:30].strip("-")
    return n or "trabajo"


def comando_lanzar(tarea, carpeta, nombre, modo=MODO_DEFECTO):
    """Comando de shell que se corre en la compu elegida (por ssh o local)."""
    log = "$HOME/.repartir/logs/%s.log" % nombre
    interno = "claude -p %s --permission-mode %s > %s 2>&1" % (
        shlex.quote(tarea), shlex.quote(modo), '"%s"' % log)
    return "%s; mkdir -p \"$HOME/.repartir/logs\" && cd %s && tmux new-session -d -s %s %s" % (
        PATH_EXTRA, carpeta_shell(carpeta), shlex.quote("rep-" + nombre), shlex.quote(interno))


def carpeta_shell(carpeta):
    """~ se expande en la compu destino; el resto va entre comillas."""
    if carpeta == "~":
        return '"$HOME"'
    if carpeta.startswith("~/"):
        return '"$HOME"/' + shlex.quote(carpeta[2:])
    return shlex.quote(carpeta)


# ---------- ejecutar en una compu ----------
def correr(compu, cmd, timeout=20):
    if compu.get("ssh", "local") == "local":
        args = ["bash", "-lc", cmd]
    else:
        args = ["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", compu["ssh"], cmd]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except (subprocess.TimeoutExpired, OSError) as e:
        return 255, "", str(e)


SCRIPT_MEDIR = r'''%s
if [ "$(uname)" = Darwin ]; then
  ps=$(sysctl -n hw.pagesize)
  vm_stat | awk -v ps="$ps" '/Pages free/{f=$3}/Pages inactive/{i=$3}/Pages speculative/{s=$3}END{gsub(/\./,"",f);gsub(/\./,"",i);gsub(/\./,"",s);printf "libre_kb=%%d\n",(f+i+s)*ps/1024}'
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
fi'''


def parsear(salida):
    d = {}
    for l in salida.splitlines():
        if "=" in l:
            k, v = l.split("=", 1)
            d[k.strip()] = v.strip()
    return d


def medir(compu, carpeta=None):
    if SIMULAR:
        m = dict(compu.get("simulado", {"encendida": True, "corriendo": 0, "libre_gb": 8.0}))
        return m
    extra = ""
    if carpeta:
        extra = "[ -d %s ] && echo dir_ok=1 || echo dir_ok=0" % carpeta_shell(carpeta)
    code, out, _ = correr(compu, SCRIPT_MEDIR % (PATH_EXTRA, extra))
    if code != 0 and not out:
        return {"encendida": False}
    d = parsear(out)
    m = {"encendida": True,
         "corriendo": int(d.get("corriendo", "0") or 0),
         "libre_gb": round(int(d.get("libre_kb", "0") or 0) / 1048576, 1)}
    if carpeta:
        m["dir_ok"] = d.get("dir_ok") == "1"
    return m


def medir_todas(compus, carpeta=None):
    return {c["nombre"]: medir(c, carpeta or c.get("dir")) for c in compus}


def lanzar(compu, item):
    cmd = comando_lanzar(item["tarea"], item.get("dir") or compu.get("dir") or "~", item["nombre"], item.get("modo", MODO_DEFECTO))
    if SIMULAR:
        print("  [simulado] en %s: %s" % (compu["nombre"], cmd))
        return True
    code, _, err = correr(compu, cmd)
    if code != 0:
        print("  ✕ no pude lanzar en %s: %s" % (compu["nombre"], err.strip()[:200]))
        return False
    return True


# ---------- comandos ----------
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
            code, out, _ = correr(c, SCRIPT_HARDWARE)
            if code != 0:
                print("✕ %s: no responde por ssh (%s). La salteo." % (c["nombre"], c.get("ssh")))
                continue
            d = parsear(out)
        c["so"] = d.get("so", "?")
        c["ram_gb"] = round(int(d.get("ram_bytes", "0")) / 1024 ** 3)
        c["nucleos"] = int(d.get("nucleos", "1"))
        if not c.get("cupo_manual"):
            c["cupo"] = calcular_cupo(c["ram_gb"], c["nucleos"])
        c["potencia"] = calcular_potencia(c["ram_gb"], c["nucleos"])
        print("✓ %-10s %-5s %3d GB  %2d núcleos → cupo %d" % (c["nombre"], c["so"], c["ram_gb"], c["nucleos"], c["cupo"]))
    guardar_compus(compus)
    print("Guardado en %s. Para fijar un cupo a mano: \"cupo\": N y \"cupo_manual\": true." % archivo_compus())
    return 0


def cmd_estado():
    compus = cargar_compus()
    if not compus:
        print("Sin compus. Corré `repartir configurar`.")
        return 1
    medidas = medir_todas(compus)
    print("%-10s %-10s %-6s %-10s %-10s %s" % ("compu", "estado", "cupo", "corriendo", "libre", "potencia"))
    for c in sorted(compus, key=lambda c: c.get("potencia", 0), reverse=True):
        m = medidas[c["nombre"]]
        est = "encendida" if m.get("encendida") else "apagada"
        print("%-10s %-10s %-6s %-10s %-10s %s" % (c["nombre"], est, c.get("cupo", "?"),
              m.get("corriendo", "-"), ("%.1f GB" % m["libre_gb"]) if "libre_gb" in m else "-", c.get("potencia", "?")))
    print("en cola: %d" % len(leer_cola()))
    return 0


def despachar(compus=None, quiet=False):
    compus = compus if compus is not None else cargar_compus()
    cola = leer_cola()
    if not cola or not compus:
        return 0
    medidas = medir_todas(compus)
    quedan, salieron = [], 0
    for item in cola:
        c, _ = elegir(compus, medidas, item.get("necesita"), item.get("en"))
        if c and lanzar(c, item):
            m = medidas[c["nombre"]]
            m["corriendo"] = m.get("corriendo", 0) + 1
            m["libre_gb"] = m.get("libre_gb", 0) - GB_POR_TRABAJO
            print("→ de la cola a %s: %s" % (c["nombre"], item["nombre"]))
            salieron += 1
        else:
            quedan.append(item)
    escribir_cola(quedan)
    if not quiet and not salieron:
        print("Cola: %d esperando, ninguna compu libre todavía." % len(quedan))
    return salieron


def cmd_nuevo(tarea, carpeta, nombre, necesita, en, modo):
    compus = cargar_compus()
    if not compus:
        print("Sin compus. Corré `repartir configurar`.")
        return 1
    despachar(compus, quiet=True)
    item = {"tarea": tarea, "dir": carpeta, "nombre": nombre or nombre_seguro(tarea) + time.strftime("-%H%M%S"),
            "necesita": necesita, "en": en, "modo": modo, "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
    medidas = {c["nombre"]: medir(c, carpeta or c.get("dir")) for c in compus}
    c, motivos = elegir(compus, medidas, necesita, en)
    if c:
        if lanzar(c, item):
            m = medidas[c["nombre"]]
            print("→ %s (%d de %d) · trabajo «%s» · log: ~/.repartir/logs/%s.log" % (
                c["nombre"], m.get("corriendo", 0) + 1, c.get("cupo", 1), item["nombre"], item["nombre"]))
            return 0
        return 1
    escribir_cola(leer_cola() + [item])
    print("Ninguna compu puede ahora; queda en cola (%d esperando)." % len(leer_cola()))
    for n, mot in motivos.items():
        print("  · %s: %s" % (n, mot))
    return 0


def cmd_ver(nombre=None):
    for c in cargar_compus():
        if nombre:
            seguro = nombre if re.match(r"^[A-Za-z0-9._-]+$", nombre) else nombre_seguro(nombre)
            cmd = "tail -n 30 \"$HOME/.repartir/logs/%s.log\" 2>/dev/null" % seguro
        else:
            cmd = PATH_EXTRA + "; tmux ls -F '#S' 2>/dev/null | grep '^rep-' || true"
        if SIMULAR:
            print("[simulado] %s: %s" % (c["nombre"], cmd))
            continue
        _, out, _ = correr(c, cmd)
        if out.strip():
            print("── %s ──\n%s" % (c["nombre"], out.rstrip()))
    return 0


def cmd_cola():
    cola = leer_cola()
    if not cola:
        print("La cola está vacía.")
    for i, it in enumerate(cola, 1):
        print("%d. %s · %s%s" % (i, it["nombre"], it["tarea"][:70], (" · necesita " + it["necesita"]) if it.get("necesita") else ""))
    return 0


def cmd_vigilar(cada=60):
    print("Vigilando la cola cada %d s (Ctrl+C para cortar)." % cada)
    while True:
        despachar(quiet=True)
        time.sleep(cada)


def main(argv=None):
    global SIMULAR
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--simular" in argv:
        SIMULAR = True
        argv.remove("--simular")
    if not argv or argv[0] in ("ayuda", "-h", "--help"):
        print(__doc__)
        return 0
    sub = argv[0]
    if sub == "configurar":
        return cmd_configurar()
    if sub == "estado":
        return cmd_estado()
    if sub == "ver":
        return cmd_ver(argv[1] if len(argv) > 1 else None)
    if sub == "cola":
        return cmd_cola()
    if sub == "despachar":
        despachar()
        return 0
    if sub == "vigilar":
        return cmd_vigilar()
    import argparse
    p = argparse.ArgumentParser(prog="repartir")
    p.add_argument("tarea")
    p.add_argument("-d", "--dir", default=None)
    p.add_argument("-n", "--nombre", default=None)
    p.add_argument("--necesita", default=None)
    p.add_argument("--en", default=None)
    p.add_argument("--modo", default=MODO_DEFECTO, help="permission-mode de Claude Code (defecto acceptEdits)")
    a = p.parse_args(argv)
    nombre = nombre_seguro(a.nombre) if a.nombre else None
    return cmd_nuevo(a.tarea, a.dir, nombre, a.necesita, a.en, a.modo)


if __name__ == "__main__":
    sys.exit(main())
