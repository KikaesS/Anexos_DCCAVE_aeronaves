"""Verificación de balances, dependencias y dominios; no validación empírica."""
from copy import deepcopy
import json
import math
from pathlib import Path
import unittest

from ecuaciones.componentes import modelo_predeterminado
from ecuaciones.geometria import ala, enriquecer
from ecuaciones.pesos import masas, repartir_vacio
from ecuaciones.regresiones import Potencial
from ecuaciones.aerodinamica import buildup, hipersustentacion, interpolar_incremento, parametros_estado

ROOT=Path(__file__).resolve().parents[1]


class Componentes(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((ROOT/"datos/requisitos.json").read_text(encoding="utf-8-sig"))
        self.model=deepcopy(modelo_predeterminado())
        ref=self.model["referencia"]
        self.cfg["_modelo_componentes"]=self.model
        self.cfg["masas"].update(metodo_oew="componentes",factor_tecnologia_oew=1.0,n_ultimo=ref["n_ultimo"],factor_sistemas=1.0,factor_tren=1.0)
        self.cfg["geometria"].update(espesor_relativo=ref["espesor_relativo"],flecha_cuarto_cuerda_deg=ref["flecha_deg"],nariz_m=8.0,cono_cola_m=12.0)
        self.cfg["aerodinamica"].update(ar=ref["envergadura_m"]**2/ref["superficie_m2"],metodo="buildup")
        self.cfg["propulsion"]["numero_motores"]=4
        wing=ala(ref["mtow_kg"],ref["mtow_kg"]*9.80665/ref["superficie_m2"],self.cfg["aerodinamica"]["ar"],0.28)
        self.geometry={"ala":wing,"empenajes":{"horizontal_m2":ref["horizontal_m2"],"vertical_m2":ref["vertical_m2"]},
                       "fuselaje":{"longitud_m":ref["longitud_m"],"longitud_cabina_m":ref["longitud_m"]-20,"diametro_equivalente_m":ref["diametro_m"]},
                       "propulsion":{"empuje_motor_neto_n":ref["empuje_motor_neto_n"]},"combustible":{}}
        enriquecer(self.geometry,self.cfg)
        self.m0=ref["mtow_kg"]

    def estimate(self,cfg=None,geometry=None):
        return masas(self.m0,cfg or self.cfg,None,geometry or self.geometry,self.model)

    def test_ancla_es_calibracion_y_balance_componentes(self):
        c=deepcopy(self.cfg)
        for key in ["interior_vvip_adicional_kg","sistemas_adicionales_kg","redundancia_adicional_kg"]:
            c["masas"][key]=0
        w=self.estimate(c)
        self.assertAlmostEqual(w["oew_convencional_kg"],220128.0,places=6)
        self.assertAlmostEqual(w["oew_vvip_kg"],sum(r["masa_kg"] for r in w["componentes"]),places=6)
        self.assertAlmostEqual(sum(r["masa_kg"] for r in repartir_vacio(w,[])),w["oew_vvip_kg"],places=6)
        self.assertTrue(all(math.isfinite(r["x_m"]) and math.isfinite(r["z_m"]) for r in w["componentes"]))

    def test_estadistico_legado_y_crew_una_vez(self):
        c=deepcopy(self.cfg);c["masas"]["metodo_oew"]="estadistico"
        w=masas(400000,c,Potencial("ejemplo",200000,1,400000))
        self.assertAlmostEqual(w["oew_vvip_kg"],200000-c["masas"]["crew_incluido_oew_referencia_kg"]+c["masas"]["tripulantes"]*c["masas"]["masa_por_tripulante_kg"]+sum(c["masas"][k] for k in ["interior_vvip_adicional_kg","sistemas_adicionales_kg","redundancia_adicional_kg"]))
        self.assertNotIn("componentes",w)
        c["masas"]["metodo_oew"]="componentes"
        original=self.estimate(c)
        c["masas"]["tripulantes"]+=1
        changed=self.estimate(c)
        self.assertAlmostEqual(changed["oew_vvip_kg"]-original["oew_vvip_kg"],c["masas"]["masa_por_tripulante_kg"])

    def test_masas_responden_a_geometria_y_arquitectura(self):
        base=self.estimate()
        b={r["grupo"]:r["masa_kg"] for r in base["componentes"]}
        larger=deepcopy(self.geometry);larger["empenajes"]["horizontal_m2"]*=1.20
        a={r["grupo"]:r["masa_kg"] for r in self.estimate(geometry=larger)["componentes"]}
        self.assertGreater(a["Estabilizador horizontal"],b["Estabilizador horizontal"])
        self.assertEqual(a["Fuselaje"],b["Fuselaje"])
        longer=deepcopy(self.geometry);longer["fuselaje"]["longitud_m"]*=1.10
        self.assertGreater(self.estimate(geometry=longer)["vacio_sin_crew_kg"],base["vacio_sin_crew_kg"])
        thinner=deepcopy(self.cfg);thinner["geometria"]["espesor_relativo"]*=0.90
        self.assertGreater(self.estimate(thinner)["vacio_sin_crew_kg"],base["vacio_sin_crew_kg"])
        twin=deepcopy(self.cfg);twin["propulsion"]["numero_motores"]=2
        big_engines=deepcopy(self.geometry);big_engines["propulsion"]["empuje_motor_neto_n"]*=2
        twin_mass={r["grupo"]:r["masa_kg"] for r in self.estimate(twin,big_engines)["componentes"]}
        self.assertNotEqual(twin_mass["Motores y nacelas"],b["Motores y nacelas"])

    def test_fracciones_y_dominios_invalidos_rechazados(self):
        bad=deepcopy(self.model);bad["componentes"][0]["fraccion_vacio_ref"]+=0.1
        with self.assertRaises(ValueError): masas(self.m0,self.cfg,None,self.geometry,bad)
        with self.assertRaises(ValueError): masas(self.m0,self.cfg,None)
        c=deepcopy(self.cfg);c["masas"]["factor_tecnologia_oew"]=float("nan")
        with self.assertRaises(ValueError): self.estimate(c)

    def test_buildup_suma_mojadas_y_fuselaje_mas_largo_penaliza(self):
        base=buildup(self.geometry,self.cfg,11000,0.85)
        expected=sum(r["cd0"] for r in base["desglose_resistencia"])+0.0015+0.003
        self.assertAlmostEqual(base["cd0"],expected,places=12)
        self.assertEqual(len(base["desglose_resistencia"]),5)
        longer=deepcopy(self.geometry)
        longer["fuselaje"]["longitud_m"]+=10
        longer["fuselaje"]["longitud_cabina_m"]+=10
        enriquecer(longer,self.cfg)
        changed=buildup(longer,self.cfg,11000,0.85)
        self.assertGreater(changed["cd0"],base["cd0"])
        self.assertGreater(base["cd0_landing"],base["cd0_to"])

    def test_tabla_onda_interpolacion_flecha_y_aviso(self):
        self.assertAlmostEqual(interpolar_incremento(0.825,[[0.80,0.001],[0.85,0.003]])[0],0.002)
        self.assertTrue(interpolar_incremento(0.95,[[0.8,0.001],[0.9,0.009]])[1])
        with self.assertRaises(ValueError): interpolar_incremento(0.85,[[0.9,0.009],[0.8,0.001]])
        base=buildup(self.geometry,self.cfg,11000,0.85)
        swept=deepcopy(self.cfg);swept["geometria"]["flecha_cuarto_cuerda_deg"]=42.0
        changed=buildup(self.geometry,swept,11000,0.85)
        self.assertLess(changed["delta_cd_onda"],base["delta_cd_onda"])
        self.assertLess(changed["clmax_clean"],base["clmax_clean"])
        self.assertGreater(buildup(self.geometry,self.cfg,11000,0.9)["delta_cd_onda"],base["delta_cd_onda"])

    def test_hipersustentacion_sin_flaps_y_mas_area(self):
        base=hipersustentacion(self.cfg)
        self.assertLess(base["clmax_clean"],base["clmax_to"])
        self.assertLess(base["clmax_to"],base["clmax_approach"])
        self.assertLess(base["clmax_approach"],base["clmax_landing"])
        c=deepcopy(self.cfg);c["aerodinamica"]["hipersustentacion"]={"fraccion_superficie_flap":0.0,"fraccion_superficie_slat":0.0}
        clean=hipersustentacion(c)
        self.assertEqual(clean["clmax_landing"],clean["clmax_clean"])

    def test_adaptador_estado_preserva_legado_y_cfg(self):
        c=deepcopy(self.cfg);c["aerodinamica"]["metodo"]="prescrito"
        c['version_modelo']='4.0'  # El oráculo comprueba el adaptador legado.
        self.assertEqual(parametros_estado(c,10000,0.85)["cd0"],c["aerodinamica"]["cd0"])
        before=deepcopy(self.cfg)
        result=parametros_estado(self.cfg,11000,0.85,self.geometry)
        self.assertGreater(result["cd0"],0)
        self.assertEqual(self.cfg,before)
        with self.assertRaises(ValueError): parametros_estado(self.cfg,11000,0.85)


if __name__=="__main__":
    unittest.main()
