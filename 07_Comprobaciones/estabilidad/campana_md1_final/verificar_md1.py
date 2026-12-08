"""Comprobaciones físicas y de trazabilidad de la campaña MD-1 final."""
import json,math,sys,unittest
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from actualizar_md1 import read,verify_inputs,mass_at,tensor,body_to_stability,physical
from modelo_avl import values
from flight import coefficients,condition,matrices
class FinalMD1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db=read(ROOT/"datos/design_database.json")
        cls.cfg=read(ROOT/"datos/MD1_configuracion_final_ALAS.json")
        cls.project=read(ROOT/"caso_md1_final.json")
    def test_original_references_and_mass_balance(self):
        raw=(ROOT/"datos/avl_linear_cruise/avl/optimized_aircraft.avl").read_text()
        verify_inputs(self.db,self.cfg,raw)
        self.assertAlmostEqual(self.db["geometry"]["reference_area_m2"],519.683321872,places=8)
    def test_configuration_numeric_equivalence(self):
        original=read(ROOT/"datos/MD1_ih30_original.json")
        def numbers(a,b):
            if isinstance(a,dict):
                self.assertEqual(a.keys(),b.keys())
                for k in a:numbers(a[k],b[k])
            elif isinstance(a,list):
                self.assertEqual(len(a),len(b))
                for x,y in zip(a,b):numbers(x,y)
            elif a is None or type(a) in (bool,int,float):
                self.assertEqual(a,b)
        numbers(original,self.cfg)
    def test_original_tensors_and_frame_invariants(self):
        for s in self.db["feasibility"]["mass_balance"]["states"]:
            cg,t,_=mass_at(self.db,s["mass_kg"])
            np.testing.assert_allclose(cg,s["cg_m"],atol=1e-12)
            np.testing.assert_allclose(t,tensor(s),atol=1e-8)
            for angle in [-10,0,15]:
                tr=body_to_stability(t,angle);physical(tr)
                np.testing.assert_allclose(np.linalg.eigvalsh(t),np.linalg.eigvalsh(tr),rtol=1e-12)
    def test_intermediate_mass_tensors_remain_physical(self):
        s=self.db["feasibility"]["mass_balance"]["states"]
        lo=next(v["mass_kg"] for v in s if v["state"]=="zero fuel")
        hi=next(v["mass_kg"] for v in s if v["state"]=="maximum fuel takeoff")
        for m in np.linspace(lo,hi,41):
            cg,t,method=mass_at(self.db,float(m));physical(t)
            self.assertLess(abs(cg[1]),1e-10)
    def test_control_units_against_independent_avl_run(self):
        a=values((ROOT/"avl/crucero_diseno/estabilidad.st").read_text())
        b=values((ROOT/"avl/verificacion_elevador/estabilidad.st").read_text())
        fd=(b["Cmtot"]-a["Cmtot"])/.25
        self.assertLess(abs(fd/a["Cmd02"]-1),.002)
        d=self.project["cases"][0]["derivatives"]
        self.assertAlmostEqual(d["Cm_de"],a["Cmd02"]*180/math.pi,places=10)
    def test_descriptor_residuals(self):
        ca=self.project["cases"][0];co=condition(ca,self.project["aircraft"],ca["load"])
        A,B,L,U,E,F,H=matrices(co,coefficients(ca["derivatives"]))
        self.assertLess(np.max(abs(E@A-F)),1e-10)
        self.assertLess(np.max(abs(E@B-H)),1e-10)
    def test_augmented_modes_without_relying_on_labels(self):
        chosen=read(ROOT/"resultados/amortiguador_robusto.json")["elegido"]
        self.assertIsNotNone(chosen)
        gain=chosen["ganancia_s"];tw=chosen["washout_s"];tau=.15
        for ca in self.project["cases"]:
            co=condition(ca,self.project["aircraft"],ca["load"])
            _,_,L,U,*_=matrices(co,coefficients(ca["derivatives"]))
            T=np.zeros((6,6));T[:4,:4]=L;T[:4,5]=U[:,1]
            T[4,2]=1/tw;T[4,4]=-1/tw
            T[5,2]=gain/tau;T[5,4]=-gain/tau;T[5,5]=-1/tau
            poles=np.linalg.eigvals(T)
            self.assertLess(max(poles.real),-1e-8)
            zs=[-p.real/abs(p) for p in poles if p.imag>1e-8]
            self.assertGreaterEqual(min(zs,default=1.),.15-1e-10)
if __name__=="__main__":unittest.main(verbosity=2)

