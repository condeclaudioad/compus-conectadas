import contextlib
import importlib.util
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / "scripts" / "repartir.py"
spec = importlib.util.spec_from_file_location("repartir", SCRIPT)
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


def compu(nombre, ram, nuc, caps=()):
    return {"nombre": nombre, "ssh": nombre, "dir": "~", "capacidades": list(caps),
            "ram_gb": ram, "nucleos": nuc, "cupo": r.calcular_cupo(ram, nuc),
            "potencia": r.calcular_potencia(ram, nuc)}


LIBRE = {"encendida": True, "corriendo": 0, "libre_gb": 8.0}


def correr_main(*args):
    """Corre main y devuelve (código, salida, errores)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = r.main(list(args))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


class ConHome(unittest.TestCase):
    """Cada test con su propio REPARTIR_HOME vacío."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name)
        os.environ["REPARTIR_HOME"] = str(self.home)

    def tearDown(self):
        r.SIMULAR = False
        os.environ.pop("REPARTIR_HOME", None)
        self._tmp.cleanup()

    def dos_compus(self, casa_sim=None, note_sim=None):
        casa = compu("casa", 16, 10, ["render"])
        casa["simulado"] = dict(LIBRE, **(casa_sim or {}))
        note = compu("notebook", 8, 8)
        note["simulado"] = dict(LIBRE, **(note_sim or {}))
        r.guardar_compus([casa, note])
        return casa, note


class Cupo(unittest.TestCase):
    def test_cupo(self):
        self.assertEqual(r.calcular_cupo(16, 10), 4)
        self.assertEqual(r.calcular_cupo(8, 8), 2)
        self.assertEqual(r.calcular_cupo(4, 4), 1)
        self.assertEqual(r.calcular_cupo(2, 2), 1)      # mínimo 1
        self.assertEqual(r.calcular_cupo(64, 8), 8)     # nunca más que los núcleos


class Elegir(unittest.TestCase):
    def setUp(self):
        self.casa = compu("casa", 16, 10, ["render", "gpu"])
        self.note = compu("notebook", 8, 8)

    def test_mas_potente_primero(self):
        c, _ = r.elegir([self.note, self.casa], {"casa": LIBRE, "notebook": LIBRE})
        self.assertEqual(c["nombre"], "casa")

    def test_tope_pasa_a_la_otra(self):
        llena = dict(LIBRE, corriendo=4)
        c, motivos = r.elegir([self.casa, self.note], {"casa": llena, "notebook": LIBRE})
        self.assertEqual(c["nombre"], "notebook")
        self.assertIn("tope", motivos["casa"])

    def test_capacidad_render(self):
        m = {"casa": dict(LIBRE, corriendo=4), "notebook": LIBRE}
        c, _ = r.elegir([self.casa, self.note], m, necesita="render")
        self.assertIsNone(c)
        c, _ = r.elegir([self.casa, self.note], {"casa": LIBRE, "notebook": LIBRE}, necesita="render")
        self.assertEqual(c["nombre"], "casa")

    def test_necesita_con_coma_exige_todas(self):     # B6
        self.assertEqual(r.lista_necesita("render, gpu"), ["render", "gpu"])
        self.assertEqual(r.lista_necesita(["render,gpu", "x"]), ["render", "gpu", "x"])
        m = {"casa": LIBRE, "notebook": LIBRE}
        c, _ = r.elegir([self.casa, self.note], m, necesita="render,gpu")
        self.assertEqual(c["nombre"], "casa")
        c, motivos = r.elegir([self.casa, self.note], m, necesita="render,cuda")
        self.assertIsNone(c)
        self.assertIn("cuda", motivos["casa"])

    def test_memoria_y_apagada(self):
        m = {"casa": dict(LIBRE, libre_gb=2.0), "notebook": {"encendida": False, "motivo": "no contesta"}}
        c, motivos = r.elegir([self.casa, self.note], m)
        self.assertIsNone(c)
        self.assertIn("memoria", motivos["casa"])
        self.assertIn("no contesta", motivos["notebook"])

    def test_forzar(self):
        c, _ = r.elegir([self.casa, self.note], {"casa": LIBRE, "notebook": LIBRE}, en="notebook")
        self.assertEqual(c["nombre"], "notebook")

    def test_carpeta_propia_ignora_la_carpeta_por_defecto(self):
        m = {"casa": dict(LIBRE, dir_ok=False), "notebook": dict(LIBRE, dir_ok=False)}
        c, _ = r.elegir([self.casa, self.note], m)
        self.assertIsNone(c)
        c, _ = r.elegir([self.casa, self.note], m, carpeta_propia=True)
        self.assertEqual(c["nombre"], "casa")


class Comando(unittest.TestCase):
    def interno(self, cmd):
        partes = shlex.split(cmd.rsplit(" && ", 1)[1])
        self.assertEqual(partes[:5], ["tmux", "new-session", "-d", "-s", "rep-prueba"])
        return partes[-1]

    def test_la_tarea_no_va_en_el_comando(self):         # B9: comillas, $, guion
        cmd = r.comando_lanzar("~/mi cerebro", "prueba")
        interno = self.interno(cmd)
        self.assertIn("claude -p --permission-mode acceptEdits < \"$HOME/.repartir/tareas/prueba.txt\"", interno)
        self.assertIn("\"$HOME\"/'mi cerebro'", cmd)
        self.assertIn("cat > \"$HOME/.repartir/tareas/prueba.txt\"", cmd)

    def test_path_y_fin_dentro_de_tmux(self):            # B16 y B17
        interno = self.interno(r.comando_lanzar("~", "prueba"))
        self.assertTrue(interno.startswith(r.PATH_EXTRA))
        self.assertIn('echo "__FIN__ $?" >>', interno)

    def test_permitir_va_a_allowed_tools(self):
        interno = self.interno(r.comando_lanzar("~", "prueba", "acceptEdits", ["Bash(ffmpeg *)", "Edit"]))
        self.assertIn("--allowedTools 'Bash(ffmpeg *)' Edit <", interno)

    def test_nombre_seguro(self):
        self.assertEqual(r.nombre_seguro("Renderizá el VIDEO!!"), "renderiza-el-video")
        self.assertEqual(r.nombre_seguro("Añadí acción"), "anadi-accion")
        self.assertEqual(r.nombre_seguro("###"), "trabajo")

    def test_nombre_unico(self):                         # B8
        self.assertEqual(r.nombre_unico("video", set()), "video")
        self.assertEqual(r.nombre_unico("video", {"video", "video-2"}), "video-3")

    def test_memoria_mac_como_el_sistema(self):          # B15
        self.assertIn("kern.memorystatus_level", r.SCRIPT_MEDIR)


class LanzarDeVerdad(unittest.TestCase):
    """Corre el comando real con tmux y un `claude` falso (sin gastar nada)."""

    def setUp(self):
        if not shutil.which("tmux") and not Path("/opt/homebrew/bin/tmux").exists():
            self.skipTest("sin tmux")
        if any(Path(p, "claude").exists() for p in ("/opt/homebrew/bin", "/usr/local/bin")):
            self.skipTest("hay un claude real antes en el PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.h = Path(self._tmp.name)
        (self.h / ".local" / "bin").mkdir(parents=True)
        falso = self.h / ".local" / "bin" / "claude"
        falso.write_text('#!/bin/sh\necho "args: $*"\necho "tarea: $(cat)"\nexit ${SALIDA:-0}\n')
        falso.chmod(0o755)
        (self.h / "trabajo").mkdir()
        self.env = dict(os.environ, HOME=str(self.h), TMUX_TMPDIR=str(self.h))
        self.env.pop("TMUX", None)

    def tearDown(self):
        subprocess.run(["bash", "-c", r.PATH_EXTRA + "; tmux kill-server"], env=self.env, capture_output=True)
        self._tmp.cleanup()

    def lanzar(self, carpeta, nombre, tarea):
        cmd = r.comando_lanzar(carpeta, nombre, "plan", ["Bash(ffmpeg *)"])
        return subprocess.run(["bash", "-c", cmd], input=tarea, capture_output=True, text=True, env=self.env)

    def esperar_log(self, nombre):
        log = self.h / ".repartir" / "logs" / (nombre + ".log")
        for _ in range(50):
            if log.exists() and "__FIN__" in log.read_text():
                return log.read_text()
            time.sleep(0.1)
        self.fail("el trabajo no terminó")

    def test_tarea_rara_llega_entera_y_deja_fin(self):
        tarea = '-empieza con guion; "comillas" $HOME `date` & listo'
        p = self.lanzar("~/trabajo", "raro", tarea)
        self.assertEqual(p.returncode, 0, p.stderr)
        texto = self.esperar_log("raro")
        self.assertIn("tarea: " + tarea, texto)
        self.assertIn("args: -p --permission-mode plan --allowedTools Bash(ffmpeg *)", texto)
        self.assertIn("__FIN__ 0", texto)

    def test_carpeta_inexistente_da_codigo_3(self):      # B3
        p = self.lanzar("~/no-existe", "x", "hola")
        self.assertEqual(p.returncode, 3)

    def test_nombre_repetido_da_codigo_6(self):          # B8
        self.env["SALIDA"] = "0"
        largo = self.h / ".local" / "bin" / "claude"
        largo.write_text("#!/bin/sh\nsleep 5\n")
        self.assertEqual(self.lanzar("~", "dup", "a").returncode, 0)
        self.assertEqual(self.lanzar("~", "dup", "b").returncode, 6)


class Archivos(ConHome):
    def test_compus_json_roto_explica(self):            # B4
        (self.home / "compus.json").write_text("{ esto no es json")
        code, out, err = correr_main("estado")
        self.assertEqual(code, 1)
        self.assertIn("está roto", err)
        self.assertNotIn("Traceback", err)

    def test_compu_sin_nombre_o_repetida(self):
        (self.home / "compus.json").write_text(json.dumps({"compus": [{"ssh": "x"}]}))
        self.assertIn("no tiene \"nombre\"", correr_main("estado")[2])
        (self.home / "compus.json").write_text(json.dumps({"compus": [{"nombre": "a"}, {"nombre": "a"}]}))
        self.assertIn("dos compus", correr_main("estado")[2])

    def test_linea_rota_en_cola_se_aparta(self):        # B4
        (self.home / "cola.jsonl").write_text('{"nombre": "a", "tarea": "x"}\nbasura\n')
        with contextlib.redirect_stderr(io.StringIO()):
            cola = r.leer_cola()
        self.assertEqual([i["nombre"] for i in cola], ["a"])
        self.assertIn("basura", (self.home / "cola.rotas").read_text())
        self.assertNotIn("basura", (self.home / "cola.jsonl").read_text())

    def test_cola_no_pierde_trabajos_con_procesos_a_la_vez(self):   # B1
        self.dos_compus({"corriendo": 4}, {"corriendo": 2})
        procs = [subprocess.Popen([sys.executable, str(SCRIPT), "--simular", "tarea %d" % i],
                                  env=dict(os.environ), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                 for i in range(12)]
        for p in procs:
            _, err = p.communicate()
            self.assertEqual(p.returncode, 0, err)
        cola = r.leer_cola()
        self.assertEqual(len(cola), 12)
        self.assertEqual(len({i["nombre"] for i in cola}), 12)
        self.assertFalse((self.home / "cola.jsonl.tmp").exists())


class Validar(ConHome):
    def test_en_desconocida(self):                      # B5
        self.dos_compus()
        code, _, err = correr_main("--simular", "hola", "--en", "kasa")
        self.assertEqual(code, 1)
        self.assertIn("kasa", err)
        self.assertIn("casa, notebook", err)

    def test_necesita_que_nadie_tiene(self):            # B6
        self.dos_compus()
        code, _, err = correr_main("--simular", "hola", "--necesita", "cuda")
        self.assertEqual(code, 1)
        self.assertIn("cuda", err)
        self.assertEqual(r.leer_cola(), [])

    def test_necesita_con_coma(self):
        self.dos_compus()
        code, out, _ = correr_main("--simular", "renderizá", "--necesita", "render")
        self.assertEqual(code, 0)
        self.assertIn("→ casa", out)

    def test_tarea_vacia(self):                         # B10
        self.dos_compus()
        code, _, err = correr_main("--simular", "   ")
        self.assertEqual(code, 1)
        self.assertIn("vacía", err)

    def test_tarea_con_guion(self):                     # B9
        self.dos_compus()
        code, out, _ = correr_main("--simular", "--", "-arreglá el login")
        self.assertEqual(code, 0)
        self.assertIn("arregla-el-login", out)

    def test_modo_invalido(self):                       # B11
        self.dos_compus()
        code, _, err = correr_main("--simular", "hola", "--modo", "yolo")
        self.assertEqual(code, 2)
        self.assertIn("invalid choice", err)

    def test_nombres_repetidos_reciben_sufijo(self):    # B8
        self.dos_compus()
        correr_main("--simular", "video", "-n", "video")
        _, out, _ = correr_main("--simular", "video", "-n", "video")
        self.assertIn("«video-2»", out)


class Cola(ConHome):
    def test_cola_cuando_ninguna_puede_y_despacho(self):
        casa, note = self.dos_compus({"corriendo": 4}, {"corriendo": 2})
        correr_main("--simular", "renderizá el video", "--necesita", "render", "-n", "video")
        cola = r.leer_cola()
        self.assertEqual(len(cola), 1)
        self.assertEqual(cola[0]["necesita"], ["render"])
        casa["simulado"]["corriendo"] = 1   # se libera casa
        r.guardar_compus([casa, note])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(r.despachar(), 1)
        self.assertEqual(r.leer_cola(), [])
        self.assertEqual(r.leer_trabajos()[-1]["compu"], "casa")

    def test_si_falla_lanzar_prueba_la_siguiente(self):  # B7
        self.dos_compus({"falla_lanzar": "no encuentro `claude`"})
        code, out, _ = correr_main("--simular", "hola")
        self.assertEqual(code, 0)
        self.assertIn("→ notebook", out)

    def test_si_fallan_todas_queda_en_cola_y_sale_a_los_3(self):   # B7 y B3
        casa, note = self.dos_compus({"falla_lanzar": "no existe la carpeta"}, {"falla_lanzar": "no existe la carpeta"})
        _, out, _ = correr_main("--simular", "hola", "-d", "~/no-existe")
        self.assertIn("queda en cola", out)
        self.assertIn("no pude lanzar", out)
        for _ in range(3):
            with contextlib.redirect_stdout(io.StringIO()) as o:
                r.despachar(quiet=True)
        self.assertEqual(r.leer_cola(), [])
        fallidos = [json.loads(l) for l in (self.home / "fallidos.jsonl").read_text().splitlines()]
        self.assertEqual(fallidos[0]["intentos"], 3)
        self.assertIn("falló 3 veces", o.getvalue())

    def test_si_solo_estan_ocupadas_no_cuenta_intentos(self):
        self.dos_compus({"corriendo": 4}, {"corriendo": 2})
        correr_main("--simular", "hola")
        for _ in range(5):
            r.despachar(quiet=True)
        self.assertEqual(r.leer_cola()[0].get("intentos", 0), 0)

    def test_quitar(self):
        self.dos_compus({"corriendo": 4}, {"corriendo": 2})
        correr_main("--simular", "uno", "-n", "uno")
        correr_main("--simular", "dos", "-n", "dos")
        code, out, _ = correr_main("quitar", "uno")
        self.assertEqual(code, 0)
        self.assertEqual([i["nombre"] for i in r.leer_cola()], ["dos"])
        self.assertEqual(correr_main("quitar", "7")[0], 1)
        correr_main("quitar", "1")
        self.assertEqual(r.leer_cola(), [])


class Varios(ConHome):
    def test_vigilar_se_corta_limpio(self):             # B12
        self.dos_compus()
        with mock.patch.object(r.time, "sleep", side_effect=KeyboardInterrupt):
            code, out, err = correr_main("--simular", "vigilar")
        self.assertEqual(code, 0)
        self.assertIn("dejé de vigilar", out)
        self.assertNotIn("Traceback", err)

    def test_vigilar_sigue_si_una_vuelta_falla(self):
        self.dos_compus()
        vueltas = []

        def dormir(_):
            vueltas.append(1)
            if len(vueltas) == 2:
                raise KeyboardInterrupt
        with mock.patch.object(r, "despachar", side_effect=RuntimeError("se cortó la red")), \
                mock.patch.object(r.time, "sleep", side_effect=dormir):
            code, _, err = correr_main("vigilar")
        self.assertEqual(code, 0)
        self.assertEqual(len(vueltas), 2)
        self.assertIn("se cortó la red", err)

    def test_motivos_ssh(self):                         # B13
        c = {"ssh": "casa"}
        self.assertIn("ssh casa", r.motivo_ssh(c, "Host key verification failed."))
        self.assertIn("ssh-copy-id casa", r.motivo_ssh(c, "casa: Permission denied (publickey)."))
        self.assertIn("Tailscale", r.motivo_ssh(c, "ssh: Could not resolve hostname casa"))
        self.assertIn("Remote Login", r.motivo_ssh(c, "connect to host casa port 22: Connection refused"))
        self.assertIn("dormida", r.motivo_ssh(c, "connect to host casa port 22: Operation timed out"))

    def test_esta_compu_se_detecta_por_host(self):      # B14
        self.assertTrue(r.es_local({"ssh": "local"}))
        self.assertTrue(r.es_local({"ssh": "air", "host": r.host_local().upper() + ".local"}))
        self.assertFalse(r.es_local({"ssh": "air", "host": "otra-compu"}))

    def test_texto_estado(self):                        # B17
        self.assertIn("terminó bien", r.texto_estado("fin:0"))
        self.assertIn("código 1", r.texto_estado("fin:1"))
        self.assertIn("paraste", r.texto_estado("fin:parado"))
        self.assertIn("corriendo", r.texto_estado("corriendo"))
        self.assertIn("sin dato", r.texto_estado(None))

    def test_instalar_deja_el_comando(self):
        destino = self.home / "bin"
        with mock.patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}):
            code, out, _ = correr_main("instalar", str(destino))
        self.assertEqual(code, 0)
        self.assertIn("no está en tu PATH", out)
        p = subprocess.run([str(destino / "repartir"), "ayuda"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0)
        self.assertIn("repartir", p.stdout)

    def test_instalar_no_pisa_otro_repartir(self):
        destino = self.home / "bin"
        destino.mkdir()
        (destino / "repartir").write_text("#!/bin/sh\necho otro\n")
        code, _, err = correr_main("instalar", str(destino))
        self.assertEqual(code, 1)
        self.assertIn("No lo piso", err)
        self.assertEqual((destino / "repartir").read_text(), "#!/bin/sh\necho otro\n")

    def test_configurar_con_respuesta_rara_no_explota(self):   # B18
        r.guardar_compus([{"nombre": "x", "ssh": "x"}])
        with mock.patch.object(r, "correr", return_value=(0, "so=mac\nram_bytes=abc\nnucleos=\n", "")):
            code, out, err = correr_main("configurar")
        self.assertEqual(code, 0)
        self.assertIn("respuesta rara", out)
        self.assertNotIn("Traceback", err)


if __name__ == "__main__":
    unittest.main()
