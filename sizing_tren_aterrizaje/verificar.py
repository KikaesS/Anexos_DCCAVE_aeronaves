"""Comprobaciones reproducibles de equilibrio, energía y resultados de referencia."""
import math
import unittest

from dimensionado import G
from geometria import apoyos, casco, distancia_interior, reacciones, rodar
from sizing import ROOT, evaluar, leer_json, validar


class TrenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        datos = ROOT/"datos"
        cls.catalogo = leer_json(datos/"catalogo.json")
        cls.md_cfg = leer_json(datos/"md1.json")
        cls.acap_cfg = leer_json(datos/"boeing_747_8i.json")
        for cfg in (cls.md_cfg, cls.acap_cfg):
            validar(cfg, cls.catalogo)
        cls.md = evaluar(cls.md_cfg, cls.catalogo)
        cls.acap = evaluar(cls.acap_cfg, cls.catalogo)

    def test_triciclo_analitico_y_transferencia(self):
        grupo = self.md_cfg["geometria"]["grupos"][:2]
        u = apoyos(dict(grupos=grupo))
        x_n, x_m = grupo[0]["x_m"], grupo[1]["x_m"]
        peso = 120000.0
        xc = x_m - 3
        r = reacciones(u, peso, xc, 0)
        self.assertAlmostEqual(r["Morro"], peso * 3/(x_m-x_n), places=6)
        self.assertAlmostEqual(r["Ala D"], r["Ala I"])
        rf = reacciones(u, peso, xc, 0, altura=4, nx=0.31)
        self.assertAlmostEqual(rf["Morro"] - r["Morro"], peso*4*0.31/(x_m-x_n), places=6)

    def test_equilibrio_vertical_por_caso_y_momentos(self):
        for resultado in (self.md, self.acap):
            g = resultado["entradas"]["geometria"]
            h = g["altura_cg_m"]
            posiciones = {u["nombre"]: (u["x_m"], u["y_m"]) for u in resultado["unidades"]}
            for f in resultado["cargas"]:
                with self.subTest(caso=f["caso"], tipo=f["tipo"]):
                    self.assertTrue(f["equilibrio"])
                    peso = f["masa_kg"] * G
                    apoyos_f = f["cargas"]
                    normal = sum(c["vertical_n"] for c in apoyos_f.values())
                    self.assertAlmostEqual(normal/peso, f["nz_g"], places=10)
                    mx = sum((posiciones[n][0] - f["x_cg_m"])*c["vertical_n"]
                             for n,c in apoyos_f.items())
                    my = sum((posiciones[n][1] - f["y_cg_m"])*c["vertical_n"]
                             for n,c in apoyos_f.items())
                    if "solo principales" not in f["tipo"]:
                        nx = 0 if "instantáneo" in f["tipo"] else f["nx_g"]
                        self.assertAlmostEqual(mx/peso, -nx*h, places=9)
                        self.assertAlmostEqual(my/peso, f["ny_g"]*h, places=9)
                    if "Rodadura frenada" in f["tipo"]:
                        for nombre, c in apoyos_f.items():
                            if nombre != "Morro":
                                self.assertAlmostEqual(c["longitudinal_n"], 0.8*c["vertical_n"],
                                                       delta=0.01)

    def test_apoyo_y_retraccion(self):
        cuadro = casco([(0, 0), (0, 10), (10, 0), (10, 10), (5, 5)])
        self.assertAlmostEqual(distancia_interior(cuadro, 5, 5), 5)
        self.assertLess(distancia_interior(cuadro, 11, 5), 0)
        self.assertIsNone(reacciones(self.md["unidades"], 10000, 42, 0))
        q = rodar((1, 0, 0), (0, 0, 1), math.pi/2)
        self.assertAlmostEqual(q[0], 0)
        self.assertAlmostEqual(q[1], 1)
        fichas = self.md["retraccion"]["unidades"]
        self.assertEqual(len(fichas), 5)
        self.assertTrue(all(f["margen_bahia_m"] > 0 for f in fichas))

    def test_reserva_vertical_y_frenos(self):
        o = self.md["amortiguadores"]["principal"]
        r = o["impacto"][-1]
        self.assertAlmostEqual(r["energia_vertical_j"], 0.5 * 236100 * 3.6576**2)
        self.assertGreater(r["margen_energia_j"], 0)
        self.assertEqual(self.md["frenos"]["gobernante"], "RTO máximo preliminar")
        freno = self.md["frenos"]["casos"][-1]
        self.assertEqual(freno["frenos_activos"], 15)
        self.assertGreater(freno["pico_por_freno_j"], freno["energia_frenos_j"]/15)

    def test_catalogo_y_variante_de_crecimiento(self):
        self.assertIsNotNone(self.md["ruedas"]["morro"]["candidato"])
        self.assertIsNotNone(self.md["ruedas"]["principal"]["candidato"])
        caso = dict(self.md_cfg, ruedas=dict(self.md_cfg["ruedas"], factor_crecimiento=1.25))
        resultado = evaluar(caso, self.catalogo)
        self.assertIsNone(resultado["ruedas"]["morro"]["candidato"])
        self.assertIsNotNone(resultado["ruedas"]["principal"]["candidato"])

    def test_neumatico_incluye_velocidad_de_toma_pesada(self):
        caso = dict(self.md_cfg, frenos=dict(self.md_cfg["frenos"], toma_pesada_m_s=110))
        resultado = evaluar(caso, self.catalogo)
        self.assertEqual(resultado["velocidades"]["v_critica_neumatico_m_s"], 110)
        self.assertTrue(all(not t["criterios"]["velocidad"]
                            for r in resultado["ruedas"].values() for t in r["lista"]))

    def test_contraste_de_cargas_publicadas(self):
        contraste = self.acap["contraste_acap"]
        self.assertEqual(len(contraste), 5)
        for f in contraste:
            self.assertLess(abs(f["diferencia_pct"]), 2.0, f["magnitud"])
        self.assertEqual(sum(len(u["ruedas"]) for u in self.acap["unidades"]), 18)


if __name__ == "__main__":
    unittest.main(verbosity=2)
