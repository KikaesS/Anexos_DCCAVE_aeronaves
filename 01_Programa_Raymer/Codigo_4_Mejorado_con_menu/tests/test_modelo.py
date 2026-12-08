"""Pruebas de física, unidades, balance y respuesta a cambios de datos."""
from copy import deepcopy
import math
from pathlib import Path
import tempfile
import unittest
from ecuaciones.atmosfera import isa,G
from ecuaciones.aerodinamica import factor_inducido,carga_empuje
from ecuaciones.regresiones import ajustar_potencial,preparar,leer_analogos
from ecuaciones.mision import breguet_crucero,breguet_espera,integrar_nivelado,calcular_mision
from ecuaciones.geometria import ala,empenajes
from ecuaciones.propulsion import alpha_oei,MapaMotor,gasto_combustible_kg_s
from ecuaciones.actuaciones import despegue,tw_despegue,Restricciones
from ecuaciones.pesos import masas
from motor_calculo.solver import cargar,resolver,validar

ROOT=Path(__file__).resolve().parents[1]


class Ecuaciones(unittest.TestCase):
    def test_isa_nivel_mar_y_continuidad(self):
        self.assertAlmostEqual(isa(0)["rho_kg_m3"],1.225,places=4)
        self.assertAlmostEqual(isa(11000)["T_k"],216.65,places=8)
        self.assertLess(abs(isa(11000.001)["p_pa"]-isa(11000)["p_pa"]),.01)
        self.assertLess(isa(0,20)["rho_kg_m3"],isa(0)["rho_kg_m3"])

    def test_breguet_ejemplo_documento(self):
        expected=math.exp(-14816000*(.50/3600)/(250*17.5))
        self.assertAlmostEqual(breguet_crucero(14816000,250,17.5,.50),expected,places=13)
        self.assertAlmostEqual(expected,.62478,delta=.0001)
        self.assertEqual(breguet_crucero(0,250,17.5,.5),1)
        self.assertEqual(breguet_espera(0,17.5,.5),1)

    def test_conversion_tsfc(self):
        # cT=0.5 /h, T=100 kN -> 5098.58 kg/h.
        self.assertAlmostEqual(gasto_combustible_kg_s(.5,100000)*3600,.5*100000/G,places=8)

    def test_geometria_ejemplo_documento(self):
        w=ala(400000,7000,8.5,.28)
        self.assertAlmostEqual(w["superficie_m2"],560.38,delta=.01)
        self.assertAlmostEqual(w["envergadura_m"],69.016,delta=.01)
        self.assertAlmostEqual(w["mac_m"],8.984,delta=.02)
        tails=empenajes(w["superficie_m2"],w["envergadura_m"],w["mac_m"],.9,.08,29,27)
        self.assertAlmostEqual(tails["horizontal_m2"],156.1,delta=.3)
        self.assertAlmostEqual(tails["vertical_m2"],114.6,delta=.3)

    def test_regresion_recupera_ley_conocida(self):
        x=[200000,300000,400000,500000,600000]
        y=[190000*(v/400000)**.91 for v in x]
        model=ajustar_potencial(x,y)
        self.assertAlmostEqual(model.a,190000,places=7)
        self.assertAlmostEqual(model.b,.91,places=12)
        self.assertAlmostEqual(model.r2_log,1,places=12)
        with self.assertRaises(ValueError): ajustar_potencial([1,1,1],[1,2,3])

    def test_oei_no_se_aplica_dos_veces(self):
        base=carga_empuje(7000,11375,.020,1/(math.pi*.83*8.5),.9,.25)
        oei=carga_empuje(7000,11375,.020,1/(math.pi*.83*8.5),.9,alpha_oei(.25,4))
        self.assertAlmostEqual(oei/base,4/3,places=12)
        self.assertAlmostEqual(base,.22,delta=.002)


class Integracion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg,cls.tables,cls.models,cls.audit,cls.segments,cls.zones,cls.allocation=cargar(ROOT,ROOT/"datos/requisitos_codigo3.json")
        cls.map=MapaMotor(ROOT/"datos/mapa_motor.csv")

    def test_rk4_con_solucion_analitica_polar(self):
        m0,s,h,mach,t,cd0,k=400000,560,11000,.85,3600,.019,factor_inducido(8.5,.85)
        atm=isa(h);q=.5*atm["rho_kg_m3"]*(mach*atm["a_m_s"])**2
        _,c=self.map.evaluar(h,mach)
        # dm/dt=-(A+B*m²). Solución exacta a h,M,S constantes.
        a=c*q*s*cd0/(3600*G);b=c*k*G/(3600*q*s)
        exact=math.sqrt(a/b)*math.tan(math.atan(m0*math.sqrt(b/a))-math.sqrt(a*b)*t)
        actual,_=integrar_nivelado(m0,s,h,mach,t,cd0,k,self.map,20)
        self.assertLess(abs(actual-exact)/exact,1e-10)

    def test_balance_reservas_y_rampa(self):
        m=calcular_mision(400000,7000,self.cfg,self.segments,self.map)
        self.assertAlmostEqual(m["trip_kg"]+m["reserva_segmentos_kg"]+m["contingencia_kg"],m["combustible_vuelo_kg"],places=8)
        self.assertAlmostEqual(400000-m["trip_kg"],m["masa_destino_kg"],places=8)
        self.assertAlmostEqual(m["masa_rampa_kg"]-400000,self.cfg["mision"]["taxi_previo_kg"],places=8)
        self.assertAlmostEqual(m["combustible_rampa_kg"]-m["combustible_vuelo_kg"],self.cfg["mision"]["taxi_previo_kg"],places=8)

    def test_crew_referencia_evitar_doble_conteo(self):
        w=masas(400000,self.cfg,self.models["oew"])
        additional=w["interior_adicional_kg"]+w["sistemas_adicionales_kg"]+w["redundancia_adicional_kg"]
        # crew real = crew de referencia en el baseline.
        self.assertAlmostEqual(w["oew_vvip_kg"],w["oew_convencional_kg"]+additional,places=8)

    def test_respuesta_fisica_de_combustible(self):
        base=calcular_mision(400000,7000,self.cfg,self.segments,self.map)
        c=deepcopy(self.cfg);c["mision"]["alcance_nmi"]*=1.1
        longer=calcular_mision(400000,7000,c,self.segments,self.map)
        thirst=calcular_mision(400000,7000,self.cfg,self.segments,MapaMotor(ROOT/"datos/mapa_motor.csv",1.1))
        self.assertGreater(longer["combustible_vuelo_kg"],base["combustible_vuelo_kg"])
        self.assertGreater(thirst["combustible_vuelo_kg"],base["combustible_vuelo_kg"])

    def test_pista_corta_necesita_mas_empuje(self):
        baseline=tw_despegue(7000,self.cfg,self.map)
        c=deepcopy(self.cfg);c["aeropuerto"]["pista_to_m"]=2200
        short=tw_despegue(7000,c,self.map)
        self.assertGreater(short,baseline)
        s1=despegue(7000,.3,self.cfg,self.map,160)["total_m"]
        s2=despegue(7000,.3,self.cfg,self.map,640)["total_m"]
        self.assertLess(abs(s1-s2)/s2,1e-4)

    def test_csv_editable_cambia_regresion(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"datos.csv"
            path.write_text("activo;modelo;grupo;mtow_kg;oew_kg;longitud_m;envergadura_m;superficie_m2\n1;A;A;200000;100000;50;;\n1;B;B;400000;190000;70;;\n1;C;C;600000;270000;80;;\n",encoding="utf-8")
            m1,_=preparar(leer_analogos(path),self.tables)
            path.write_text(path.read_text().replace("190000","230000"),encoding="utf-8")
            m2,_=preparar(leer_analogos(path),self.tables)
            self.assertGreater(m2["oew"].evaluar(400000),m1["oew"].evaluar(400000))

    def test_bucle_acoplado_y_region_factible(self):
        r=resolver(self.cfg,self.tables,self.models,self.segments,self.zones,self.allocation,ROOT)
        self.assertLess(abs(r["residuo_masa_kg"])/r["mtow_kg"],self.cfg["solver"]["tolerancia_relativa"])
        x=r["punto_diseno"]["ws_n_m2"];d=r["diagrama"];i=d["ws_n_m2"].index(x)
        self.assertGreaterEqual(r["punto_diseno"]["tw"],d["envolvente_tw"][i])
        self.assertGreaterEqual(x,d["limite_ws_min_envergadura"])
        self.assertLessEqual(x,min(d["limites_ws_max"].values()))
        self.assertAlmostEqual(sum(v["masa_kg"] for v in r["reparto_vacio"]),r["pesos"]["oew_vvip_kg"],places=7)

    def test_region_infactible_y_entrada_invalida(self):
        c=deepcopy(self.cfg);c["geometria"]["envergadura_max_m"]=20
        miss=calcular_mision(400000,7000,c,self.segments,self.map)
        rt=Restricciones(c,self.map,self.tables)
        with self.assertRaisesRegex(ValueError,"No hay punto factible"):
            rt.seleccionar(rt.curvas(400000,miss,[6500,7000]))
        c["solver"]["relajacion"]=0
        with self.assertRaises(ValueError): validar(c,self.segments)


if __name__=="__main__": unittest.main()
