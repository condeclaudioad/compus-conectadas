import importlib.util
import os
import shlex
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("repartir", RAIZ / "scripts" / "repartir.py")
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


def compu(nombre, ram, nuc, caps=()):
    return {"nombre": nombre, "ssh": nombre, "dir": "~", "capacidades": list(caps),
            "ram_gb": ram, "nucleos": nuc, "cupo": r.calcular_cupo(ram, nuc),
            "potencia": r.calcular_potencia(ram, nuc)}


LIBRE = {"encendida": True, "corriendo": 0, "libre_gb": 8.0}


class Cupo(unittest.TestCase):
    def test_cupo(self):
        self.assertEqual(r.calcular_cupo(16, 10), 4)
        self.assertEqual(r.calcular_cupo(8, 8), 2)
        self.assertEqual(r.calcular_cupo(4, 4), 1)
        self.assertEqual(r.calcular_cupo(2, 2), 1)      # mínimo 1
        self.assertEqual(r.calcular_cupo(64, 8), 8)     # nunca más que los núcleos


class Elegir(unittest.TestCase):
    def setUp(self):
        self.casa = compu("casa", 16, 10, ["render"])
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

    def test_memoria_y_apagada(self):
        m = {"casa": dict(LIBRE, libre_gb=2.0), "notebook": {"encendida": False}}
        c, motivos = r.elegir([self.casa, self.note], m)
        self.assertIsNone(c)
        self.assertIn("memoria", motivos["casa"])
        self.assertIn("apagada", motivos["notebook"])

    def test_forzar(self):
        c, _ = r.elegir([self.casa, self.note], {"casa": LIBRE, "notebook": LIBRE}, en="notebook")
        self.assertEqual(c["nombre"], "notebook")


class Comando(unittest.TestCase):
    def test_quoting(self):
        tarea = 'resumí "lo de hoy"; no gastes $5 ni corras `date` & listo'
        cmd = r.comando_lanzar(tarea, "~/mi cerebro", "prueba")
        tmux = cmd.split(" && ", 2)[2]
        partes = shlex.split(tmux)
        self.assertEqual(partes[:5], ["tmux", "new-session", "-d", "-s", "rep-prueba"])
        interno = shlex.split(partes[5])
        self.assertEqual(interno[:3], ["claude", "-p", tarea])
        self.assertIn("\"$HOME\"/'mi cerebro'", cmd)

    def test_nombre_seguro(self):
        self.assertEqual(r.nombre_seguro("Renderizá el VIDEO!!"), "renderiz-el-video")
        self.assertEqual(r.nombre_seguro("###"), "trabajo")


class Cola(unittest.TestCase):
    def tearDown(self):
        r.SIMULAR = False
        os.environ.pop("REPARTIR_HOME", None)

    def test_cola_cuando_ninguna_puede_y_despacho(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["REPARTIR_HOME"] = d
            casa = compu("casa", 16, 10, ["render"])
            casa["simulado"] = dict(LIBRE, corriendo=4)
            note = compu("notebook", 8, 8)
            note["simulado"] = dict(LIBRE, corriendo=2)
            r.guardar_compus([casa, note])
            r.main(["--simular", "renderizá el video", "--necesita", "render", "-n", "video"])
            cola = r.leer_cola()
            self.assertEqual(len(cola), 1)
            self.assertEqual(cola[0]["necesita"], "render")
            casa["simulado"]["corriendo"] = 1   # se libera casa
            r.guardar_compus([casa, note])
            self.assertEqual(r.despachar(), 1)
            self.assertEqual(r.leer_cola(), [])


if __name__ == "__main__":
    unittest.main()
