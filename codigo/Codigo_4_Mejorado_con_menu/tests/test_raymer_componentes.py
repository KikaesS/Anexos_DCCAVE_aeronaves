"""Oráculos British independientes del adaptador SI y de los CSV editables."""
from copy import deepcopy
import math
import csv
import shutil
import tempfile
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ecuaciones.raymer_componentes import calcular_componente,cargar_catalogo

LB=.45359237
FT=.3048
FT2=FT**2
KNOT=1852./3600.


def ala():
    return dict(masa_diseno_kg=100000*LB,nz_ultimo=3.75,superficie_m2=1000*FT2,
        ar=8.,espesor_relativo_raiz=.12,taper=.3,flecha_cuarto_deg=25.,area_control_m2=100*FT2)


class ComponentesRaymer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogo=cargar_catalogo()

    def calcular(self,id,inputs):
        return calcular_componente(id,inputs,self.catalogo)

    def test_ala_oraculo_y_conversiones(self):
        # Eq15.25 evaluada directamente en British: Wdg100000lb,Nz3.75,
        # Sw1000ft2,AR8,t/c.12,taper.3,sweep25deg,Scsw100ft2.
        result=self.calcular('ala',ala())
        self.assertAlmostEqual(result['resultado_lb'],6812.346208869422,places=8)
        self.assertAlmostEqual(result['masa_kg'],3090.0282621415963,places=8)
        for symbol,expected in [('Wdg',100000),('Sw',1000),('Scsw',100)]:
            self.assertAlmostEqual(result['entradas_britanicas'][symbol],expected,places=9)
        self.assertEqual(result['fuente']['edicion'],6)
        self.assertEqual(result['fuente']['pdf_page'],604)

    def test_fuselaje_oraculo_longitud_estructural(self):
        inputs=dict(masa_diseno_kg=100000*LB,nz_ultimo=3.75,longitud_estructural_m=100*FT,
            superficie_mojada_m2=3000*FT2,profundidad_estructural_m=10*FT,
            envergadura_m=math.sqrt(8000)*FT,taper_ala=.3,flecha_ala_cuarto_deg=25,kdoor=1.,klg=1.)
        self.assertAlmostEqual(self.calcular('fuselaje',inputs)['resultado_lb'],9091.552031546598,places=8)

    def test_colas_oraculos(self):
        h=dict(masa_diseno_kg=100000*LB,nz_ultimo=3.75,ancho_fuselaje_m=10*FT,
            envergadura_m=math.sqrt(800)*FT,superficie_m2=200*FT2,brazo_m=40*FT,
            radio_giro_cabeceo_m=12*FT,flecha_cuarto_deg=30,ar=4,
            area_elevador_m2=40*FT2,kuht=1.)
        v=dict(masa_diseno_kg=100000*LB,nz_ultimo=3.75,altura_ht_sobre_hv=0,
            superficie_m2=150*FT2,brazo_m=40*FT,radio_giro_guinada_m=40*FT,
            flecha_cuarto_deg=35,ar=1.5,espesor_relativo_raiz=.12)
        self.assertAlmostEqual(self.calcular('cola_horizontal',h)['resultado_lb'],711.1464445432367,places=8)
        self.assertAlmostEqual(self.calcular('cola_vertical',v)['resultado_lb'],631.1739001943213,places=8)

    def test_tren_oraculos_inch_knots(self):
        main=dict(masa_aterrizaje_kg=80000*LB,nl_ultimo=4.5,longitud_extendida_m=60*.0254,
            numero_ruedas=8,numero_amortiguadores=2,velocidad_stall_m_s=120*KNOT,kmp=1.)
        nose=dict(masa_aterrizaje_kg=80000*LB,nl_ultimo=4.5,longitud_extendida_m=50*.0254,
            numero_ruedas=2,knp=1.)
        result=self.calcular('tren_principal',main)
        self.assertAlmostEqual(result['resultado_lb'],3991.2452519871013,places=8)
        self.assertAlmostEqual(result['entradas_britanicas']['Lm'],60.)
        self.assertAlmostEqual(result['entradas_britanicas']['Vstall'],120.)
        self.assertAlmostEqual(self.calcular('tren_morro',nose)['resultado_lb'],613.955809071448,places=8)

    def test_coeficientes_editables_sin_eval(self):
        modified=deepcopy(self.catalogo)
        row=next(r for r in modified['filas'] if r['component']=='wing')
        row['A']=str(float(row['A'])*2)
        row['formula_text']='__import__("os").remove("DO_NOT_EXECUTE")'
        self.assertAlmostEqual(calcular_componente('ala',ala(),modified)['masa_kg'],
            2*self.calcular('ala',ala())['masa_kg'],places=8)

    def test_csv_modificado_conserva_coeficientes_y_avisa_variante(self):
        folder=Path(__file__).resolve().parents[1]/'datos/raymer/edicion_6'
        self.assertFalse(cargar_catalogo()['fuente']['variante_usuario'])
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            shutil.copy2(folder/'registry.json',dest/'registry.json')
            rows=deepcopy(self.catalogo['filas'])
            next(r for r in rows if r['component']=='wing')['A']=str(float(next(r for r in rows if r['component']=='wing')['A'])*2)
            with (dest/'component_weights_transport.csv').open('w',encoding='utf-8',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter=';')
                writer.writeheader();writer.writerows(rows)
            answer=calcular_componente('ala',ala(),cargar_catalogo(dest))
            self.assertTrue(answer['fuente']['variante_usuario'])
            self.assertTrue(any('variante del usuario' in v for v in answer['advertencias']))
            self.assertAlmostEqual(answer['masa_kg'],2*self.calcular('ala',ala())['masa_kg'],places=8)

    def test_carga_ultima_sin_multiplicador_oculto(self):
        first=ala();second=dict(first,nz_ultimo=7.5)
        ratio=self.calcular('ala',second)['masa_kg']/self.calcular('ala',first)['masa_kg']
        self.assertAlmostEqual(ratio,1.4712067458557376,places=12) #2**.557

    def test_rechazos_sin_geometria_supuesta(self):
        missing=ala();del missing['area_control_m2']
        with self.assertRaisesRegex(ValueError,'area_control_m2'):
            self.calcular('ala',missing)
        for bad in (float('nan'),0,-1):
            with self.assertRaises(ValueError):
                self.calcular('ala',dict(ala(),masa_diseno_kg=bad))
        with self.assertRaises(ValueError):
            self.calcular('ala',dict(ala(),flecha_cuarto_deg=90))
        with self.assertRaises(ValueError):
            self.calcular('ala',dict(ala(),area_control_m2=1001*FT2))
        with self.assertRaises(ValueError):
            calcular_componente('ala',ala(),dict(self.catalogo,edicion=7))
        with self.assertRaises(ValueError):
            self.calcular('furnishings',{})

    def test_factor_normal_explicito_y_recuento(self):
        inputs=dict(masa_aterrizaje_kg=80000*LB,nl_ultimo=4.5,
            longitud_extendida_m=50*.0254,numero_ruedas=2)
        with self.assertRaisesRegex(ValueError,'knp'):
            self.calcular('tren_morro',inputs)
        inputs.update(knp=1,numero_ruedas=2.5)
        with self.assertRaisesRegex(ValueError,'entero'):
            self.calcular('tren_morro',inputs)


if __name__=='__main__':unittest.main()
