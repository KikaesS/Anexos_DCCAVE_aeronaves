"""Pruebas de referencia, equilibrio, respuesta y factibilidad del diseño."""
from pathlib import Path
import copy
import math
import unittest

from estabilidad import read_project
import numpy as np
from flight import dynamics, response
from geometry import mass_properties, slope_finite, planform
from study import evaluate, robustify, size

ROOT=Path(__file__).resolve().parent


def example(name):
    return read_project(ROOT/"casos"/name)


class Verification(unittest.TestCase):

    def test_published_B747_roots(self):
        # Caughey (2011), ecuaciones (5.54) y (5.95). Unidades s^-1.
        case=evaluate(example("747_publicado.json"))["casos"][0]
        expected={"corto_periodo":(-.5515,.6880),"fugoide":(-.00178,.1339),
                  "balanceo_holandes":(-.08066,.7433),"espiral":(-.04641,0),
                  "amortiguamiento_alabeo":(-1.2308,0)}
        all_modes={m["modo"]:m for b in case["dinamica"].values() for m in b["modos"]}
        self.assertEqual(expected.keys(),all_modes.keys())
        for key,(sigma,omega) in expected.items():
            with self.subTest(mode=key):
                np.testing.assert_allclose([all_modes[key]["sigma"],all_modes[key]["wd"]],
                                           [sigma,omega],rtol=.003,atol=2e-5)
        self.assertAlmostEqual(case["estatica"]["margen_MAC"],1.26/5.7,12)

    def test_trim_residuals_static_slope_and_OEI_symmetry(self):
        p=example("transporte_conceptual.json")
        a=evaluate(robustify(p))
        for case in a["casos"]:
            with self.subTest(case=case["id"]):
                for t in case["trim"]:
                    self.assertLess(abs(t["residuo_CL"]),1e-12)
                    self.assertLess(abs(t["residuo_Cm"]),1e-12)
                if case["OEI"]:
                    self.assertTrue(case["OEI"]["soluble"])
                    self.assertLess(max(map(abs,case["OEI"]["residuo_CY_Cl_Cn"])),1e-12)
        p["cases"]=[x for x in p["cases"] if x.get("oei")][0:1]
        x=evaluate(p)["casos"][0]
        p["cases"][0]["oei"]["y_engine_m"]*=-1
        y=evaluate(p)["casos"][0]
        for k in ("bank_deg","beta_deg","da_deg","dr_deg"):
            self.assertAlmostEqual(x["OEI"][k],-y["OEI"][k],8)
        # Pendiente de momento mediante evaluación independiente del momento
        # a dos ángulos, manteniendo la deflexión en el trim.
        t=x["trim"][0]
        cg=x["vuelo"]["cg"]
        c=x["vuelo"]["c"]
        g=x["geometria_local"]
        a0=math.radians(t["alpha_deg"])
        de=math.radians(t["de_deg"])
        point=p["cases"][0]
        def cm(a):
            clw=point["CL0_w"]+g["aw"]*a
            clh=g["ah"]*((1-g["eps"])*a+math.radians(t["ih_deg"]-point["eps0_deg"])+g["te"]*de)
            return point["Cm0"]+(cg-g["xw"])*clw-g["eta"]*g["sh"]/x["vuelo"]["S"]*g["dh"]/c*clh
        h=1e-5
        self.assertAlmostEqual((cm(a0+h)-cm(a0-h))/(2*h),x["derivadas"]["Cm_a"],9)

    def test_mass_tensor_parallel_axis(self):
        p=mass_properties([{"m_kg":10,"x_m":2,"z_m":1},
                           {"m_kg":10,"x_m":6,"z_m":3},
                           {"m_kg":10,"x_m":4,"y_m":3,"z_m":2},
                           {"m_kg":10,"x_m":4,"y_m":-3,"z_m":2}],
                           {"LEMAC_m":3,"c_m":2})
        self.assertEqual(p["cg_xyz_m"],[4,0,2])
        self.assertEqual((p["m_kg"],p["cg_mac"],p["Ix"],p["Iy"],p["Iz"],p["Ixz"]),(40,.5,200,100,260,40))
        q=evaluate(example("centrado_componentes.json"))
        self.assertGreater(q["casos"][0]["vuelo"]["m"],295000)

    def test_response_zoh_and_pulse_outside_sample(self):
        # dx/dt=-2x+u with x(0)=1 and 0.13–0.37 s with u=1.
        b={"A":[[-2]],"B":[[1]]}
        series=list(response(b,1,.25,[1],[[.13,.37,0,180/math.pi]]))
        x_expected=math.exp(-2)+.5*(math.exp(-2*(1-.37))-math.exp(-2*(1-.13)))
        self.assertAlmostEqual(series[-1][1],x_expected,13)

    def test_sizing_finds_robust_and_reports_failure(self):
        p=example("transporte_conceptual.json")
        p["sizing"]["budget"]=96
        robust=robustify(p)
        before=evaluate(robust)
        self.assertFalse(before["cumple_criterios"])
        self.assertTrue(all(x["cumple_criterios"] for x in before["casos"][:4]))
        info,q=size(p)
        self.assertEqual(info["estado"],"factible_en_escenarios")
        self.assertEqual(len(q["cases"]),7)
        self.assertTrue(evaluate(robustify(q))["cumple_criterios"])
        for k,(lo,hi) in p["sizing"]["bounds"].items():
            self.assertTrue(lo-1e-10<=q["geometry"][k]<=hi+1e-10)
        p["targets"]["Cn_b_min"]=8.
        p["sizing"]["budget"]=20
        info,q=size(p)
        self.assertEqual(info["estado"],"sin_factible_encontrado")
        self.assertTrue(info["restricciones_incumplidas"])
        self.assertFalse(evaluate(q)["cumple_criterios"])

    def test_planform_and_stick_free(self):
        g=planform(18,4,.5)
        self.assertAlmostEqual(g["envergadura_o_altura_m"]*(g["cuerda_raiz_m"]+g["cuerda_punta_m"])/2,18)
        # Caso recto e incompresible de Caughey (2.24) con AR=4 y a0=2 pi.
        self.assertAlmostEqual(slope_finite(4,0,0,2*math.pi),4*math.pi/(1+math.sqrt(5)),13)
        p=example("transporte_conceptual.json")
        p["cases"]=[p["cases"][0]]
        p["cases"][0]["hinge"]={"Ch_a":-.08,"Ch_de":-.22}
        c=evaluate(p)["casos"][0]
        self.assertLess(c["mando_libre"]["margen_MAC"],c["estatica"]["margen_MAC"])

    def test_invalid_inertia_is_rejected(self):
        p=copy.deepcopy(example("747_publicado.json"))
        p["cases"][0]["load"]["Ixz"]=100000000000
        with self.assertRaisesRegex(ValueError,"Tensor de inercia"):
            evaluate(p)


if __name__=="__main__":
    unittest.main(verbosity=2)
