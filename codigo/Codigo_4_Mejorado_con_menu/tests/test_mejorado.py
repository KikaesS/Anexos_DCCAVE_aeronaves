"""Referencias analíticas, leyes independientes y controles de las entradas."""
from pathlib import Path
from copy import deepcopy
import json,math,tempfile,unittest
import numpy as np
from ecuaciones.academicos_mejorado import *
from ecuaciones.convenciones_masas import aplicar_margen_oew
from ecuaciones.convenciones_mision import alcance_preliminar
from ecuaciones.entradas_mejorado import cargar_entradas,guardar_entradas
from ecuaciones.first_order import first_order
from ecuaciones.initial_sizing_mejorado import crucero_polar_analitico,matching_academico
from ecuaciones.md2_mejorado import cas_a_tas,tas_a_cas,integrar_orbita,integrar_contacto,simular_md2
from ecuaciones.excel_hoja import LibroExcel,trasladar_formula
from ecuaciones.mision import integrar_nivelado,calcular_mision_4
from ecuaciones.atmosfera import isa,G
from motor_calculo.solver import cargar,resolver
from validacion.auditar_historicos_mejorado import auditar

ROOT=Path(__file__).resolve().parents[1]
TMP=ROOT/'tmp_pruebas';TMP.mkdir(exist_ok=True)


def caso(name='initial_calibrado'):
    path=ROOT/'datos/casos_zara'/f'{name}.json'
    loaded=cargar_entradas(ROOT,base=path)
    return cargar(ROOT,path,configuracion=loaded)


class ReferenciasAnaliticas(unittest.TestCase):
    def test_mac_rectangular(self):
        r=mac_multitramo([dict(y0=0,y1=10,c0=2,c1=2,x_le0=1,x_le1=1)])
        self.assertAlmostEqual(r['superficie_m2'],40);self.assertAlmostEqual(r['mac_m'],2);self.assertAlmostEqual(r['y_mac_m'],5)
    def test_mac_tramos_zara(self):
        cfg=caso()[0];r=mac_multitramo(cfg['academicos']['ala_multitramo'])
        self.assertAlmostEqual(r['superficie_m2'],602.8736,places=4)
        self.assertAlmostEqual(r['mac_m'],10.53,delta=.02);self.assertAlmostEqual(r['y_mac_m'],12.80,delta=.02)
    def test_datcom_no_factor_oculto(self):
        ar=8.;expected=2*math.pi*ar/(2+math.sqrt(4+ar*ar))
        self.assertAlmostEqual(pendiente_datcom(ar,0,0)['cl_alpha_por_rad'],expected)
    def test_datcom_expuesto(self):
        full=pendiente_datcom(8,.3,25)['cl_alpha_por_rad'];exposed=pendiente_datcom(8,.3,25,s_expuesta_s=.8)['cl_alpha_por_rad']
        self.assertAlmostEqual(exposed/full,.8)
    def test_aleron_limitado(self):
        r=aleron_datcom(.25,.2,5.,9.,1.,20.,.35,cl_p=-.5,velocidad_m_s=100.,b_m=30.)
        self.assertLessEqual(r['dCL_ddelta_efectivo_por_rad'],r['limite_hoerner_por_rad'])
        self.assertAlmostEqual(r['p_rad_s'],r['p_adimensional']*200/30)
    def test_aeroelasticidad_limite_rigido(self):
        r=aeroelasticidad_aleron(1000,40,20,1e15,-.5,.2,-1.5,.1,.2,.1,10)
        self.assertAlmostEqual(r['p_adimensional'],.2*math.radians(10)/.5,places=8)
    def test_scissors_mando_libre(self):
        r=scissors([.3,.4],1.2,-.05,.25,5.5,4,.9,.35,3.5,-1,1,ch_alpha=-.08,ch_delta=-.4,cl_delta_e=1)
        self.assertAlmostEqual(r['CLalpha_H_libre_por_rad'],3.8)
        self.assertGreater(r['curvas'][1]['sh_s_estabilidad_libre'],r['curvas'][1]['sh_s_estabilidad_fijo'])
    def test_vtp_signos(self):
        r=derivadas_vtp(.12,.4,.1,4,.9,.1,.5)
        self.assertGreater(r['cn_beta'],0);self.assertLess(r['cy_beta'],0);self.assertLess(r['cn_delta_r'],0)
    def test_viento_cruzado_equilibrio(self):
        derivatives=dict(cy_beta=-.8,cy_delta_a=0.,cy_delta_r=.3,cl_beta=-.1,
            cl_delta_a=.2,cl_delta_r=.02,cn_beta=.15,cn_delta_a=0.,cn_delta_r=-.1)
        r=trim_viento_cruzado(derivatives,100000,5000,200,40,80,5)
        beta=math.radians(r['beta_deg']);phi=math.radians(r['phi_deg']);dr=math.radians(r['delta_r_deg'])
        self.assertAlmostEqual(-.8*beta+.3*dr+100000*G*math.sin(phi)/1e6,0,places=10)
        self.assertAlmostEqual(.15*beta-.1*dr,0,places=10)
        self.assertLess(r['residuo_max'],1e-10)
    def test_tren_balance(self):
        r=tren_estatico(10000,15,2,3,17,5)
        self.assertAlmostEqual(r['reaccion_morro_n']+r['reaccion_principal_n'],10000*G)
        self.assertAlmostEqual(r['fraccion_morro'],2/14)
    def test_lopa_plazas(self):
        r=cabina_lopa(101,6,.5,.9,2,.5,10)
        self.assertGreaterEqual(r['plazas_disponibles'],101);self.assertEqual(r['filas_por_cubierta'],17)
    def test_liftingline_eliptica(self):
        r=lifting_line(50,20,.5,5,n=22,eliptica=True)
        expected=2*math.pi/(1+2/8)*math.radians(5)
        self.assertAlmostEqual(r['CL'],expected,places=9);self.assertAlmostEqual(r['e_inducido'],1,places=9)
    def test_liftingline_no_transonico(self):
        with self.assertRaises(ValueError):lifting_line(554,68.4,.2,3,mach=.85)
    def test_fem_carga_punta(self):
        r=viga_fem(20,1e9,carga_punta_n=10000,elementos=12)
        self.assertAlmostEqual(r['flecha_m'][-1],10000*20**3/(3e9),places=9)
        self.assertAlmostEqual(abs(r['momento_raiz_nm']),200000,places=4)
    def test_fem_uniforme(self):
        r=viga_fem(20,1e9,carga_n_m=1000,elementos=12,masa_lineal_kg_m=20)
        self.assertAlmostEqual(r['flecha_m'][-1],1000*20**4/(8e9),places=9)
        exact=1.875104068711961**2/(2*math.pi*20**2)*math.sqrt(1e9/20)
        self.assertAlmostEqual(r['frecuencias_hz'][0],exact,delta=exact*.0001)
    def test_modos(self):
        r=modos_lineales([[-.1,2],[-2,-.1]])
        self.assertTrue(r['todos_estables']);self.assertAlmostEqual(r['modos'][0]['frecuencia_natural_rad_s'],math.sqrt(4.01))
    def test_naca_simetrico(self):
        r=perfil_naca4('0012');self.assertTrue(np.allclose(r['y_superior'],-np.array(r['y_inferior'])))
    def test_margen_oew_no_crew_doble(self):
        r=aplicar_margen_oew(100000,3000,10000,.065)
        self.assertAlmostEqual(r['oew_kg'],113000/.935)
        self.assertAlmostEqual(r['margen_integracion_kg']/r['oew_kg'],.065)
    def test_reserva_tiempo_no_fuel(self):
        r=alcance_preliminar({'alcance_nominal_destino_nmi':5980,'reserva_tiempo_fraccion':.1,'alternativo_nmi':320})
        self.assertAlmostEqual(r['principal_equivalente_nmi']+r['alternativo_nmi'],6898)
    def test_crucero_analitico_contra_rk4(self):
        class Mapa:
            def evaluar(self,*a,**kw):return .25,.5
        m0=300000;ws=6500;h=10668;mach=.85;atm=isa(h);v=mach*atm['a_m_s'];q=.5*atm['rho_kg_m3']*v*v
        exact=crucero_polar_analitico(1.,10000.,ws,q,.015,.05,.5)*m0
        numeric,_=integrar_nivelado(m0,m0*G/ws,h,mach,10000.,.015,.05,Mapa(),dt_max=20.)
        self.assertAlmostEqual(exact,numeric,delta=.001)
    def test_cas_compresible_ida_vuelta(self):
        v,m=cas_a_tas(240*.5144444444444445,9144)
        self.assertAlmostEqual(tas_a_cas(v,9144),240*.5144444444444445,places=8)
    def test_contacto_no_crea_masa(self):
        cfg=dict(s=400,cd0=.015,k=.05,ct_h=.4,emax=18,h_m=9000,bank_deg=0,cas_min_kt=230,cas_max_kt=260)
        final,received,burned,_=integrar_contacto(250000,300000,1200,cfg,'documento',rate_received=60)
        self.assertAlmostEqual(250000+received-burned,final,places=7)
        self.assertLessEqual(final,300000.00001)
        self.assertGreater(received,50000)
    def test_contacto_insuficiente(self):
        cfg=dict(s=400,cd0=.015,k=.05,ct_h=.4,emax=18,h_m=9000,bank_deg=0,cas_min_kt=230,cas_max_kt=260)
        final,received,burned,_=integrar_contacto(250000,300000,600,cfg,'documento',rate_received=20)
        self.assertLess(final,300000);self.assertAlmostEqual(received,12000)
    def test_evento_agotamiento_orbita(self):
        cfg=dict(s=400,cd0=.015,k=.05,ct_h=.4,emax=18,h_m=9000,bank_deg=0,cas_min_kt=230,cas_max_kt=260)
        end,states=integrar_orbita(300000,24*3600,cfg,masa_minima_kg=250000,paso_s=90)
        expected=18/.4*math.log(300000/250000)*3600
        self.assertEqual(end,250000);self.assertAlmostEqual(states[-1]['t_s'],expected,delta=.001)
        self.assertTrue(all(s['masa_kg']>=250000 for s in states))
    def test_contacto_caudal_estimado(self):
        cfg=dict(s=400,cd0=.015,k=.05,ct_h=.4,emax=18,h_m=9000,bank_deg=0,cas_min_kt=230,cas_max_kt=260)
        end,received,burned,required=integrar_contacto(250000,300000,1200,cfg,'documento')
        self.assertAlmostEqual(end,300000,delta=.001)
        self.assertAlmostEqual(received,1200*required,delta=.001)
        self.assertAlmostEqual(250000+received-burned,end,places=7)


class EntradasYCasos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        values=caso();cls.cfg=values[0]
        cls.result=resolver(values[0],values[1],values[2],values[4],values[5],values[6],ROOT)
    def test_initial_reproduce_documento_sin_fit(self):
        self.assertLess(abs(self.result['m0_kg']/369500-1),.003)
        self.assertAlmostEqual(self.result['empuje_total_neto_n'],4*299800,places=5)
    def test_balance_initial(self):
        self.assertLess(abs(self.result['OEW_modelo_kg']+self.result['payload_kg']+self.result['combustible_kg']-self.result['m0_kg']),.001)
    def test_historico_real_ar_ws(self):
        cfg,t,m,a,s,z,r=caso('historico_6');answer=resolver(cfg,t,m,s,z,r,ROOT)
        self.assertAlmostEqual(answer['ar'],8.75);self.assertAlmostEqual(answer['ws_n_m2'],586*G)
        self.assertAlmostEqual(answer['estimaciones_aplicadas']['aerodinamica.swet_s']['valor'],6.3)
    def test_leyes_historicas_independientes(self):
        self.assertTrue(auditar(ROOT)['cumple'])
    def test_cargar_requisitos_y_selectores(self):
        with tempfile.TemporaryDirectory(dir=TMP) as tmp:
            folder=Path(tmp);req=folder/'mision.json';param=folder/'param.json'
            req.write_text(json.dumps({'mision':{'alcance_nominal_destino_nmi':4000,'reserva_tiempo_fraccion':.1,'alternativo_nmi':200}}))
            param.write_text(json.dumps({'aerodinamica.ar':{'modo':'manual','valor':9.1}}))
            cfg=cargar_entradas(ROOT,base=ROOT/'datos/casos_zara/primer_orden.json',requisitos=req,parametros=param)
            ready=cargar(ROOT,configuracion=cfg)[0]
            self.assertAlmostEqual(ready['aerodinamica']['ar'],9.1)
            self.assertEqual(ready['mision']['alcance_total_destino_nmi'],4000)
            before=req.read_bytes();guardar_entradas(cfg,folder/'snapshot.json');self.assertEqual(req.read_bytes(),before)
    def test_typo_requisito_rechazado(self):
        with tempfile.TemporaryDirectory(dir=TMP) as tmp:
            p=Path(tmp)/'bad.json';p.write_text('{"misoin":{}}')
            with self.assertRaises(ValueError):cargar_entradas(ROOT,requisitos=p)
    def test_componentes_no_se_ignora_en_first_order(self):
        cfg=cargar_entradas(ROOT,base=ROOT/'datos/casos_zara/primer_orden.json',perfil='componentes')
        with self.assertRaisesRegex(ValueError,'perfil componentes'):cargar(ROOT,configuracion=cfg)
    def test_selector_tsfc_prevalece_sobre_fase_por_defecto(self):
        path=ROOT/'datos/casos_zara/primer_orden.json';cfg=cargar_entradas(ROOT,base=path)
        cfg['estimaciones']['opciones']['parametros']['propulsion.tsfc_crucero_h_inv']={'modo':'manual','valor':.51}
        c,t,m,a,s,z,r=cargar(ROOT,path,configuracion=cfg);answer=resolver(c,t,m,s,z,r,ROOT)
        self.assertAlmostEqual(answer['tsfc_crucero_h_inv'],.51)
    def test_cd0_manual_explicito_prevalece_sobre_estrategia_actual(self):
        with tempfile.TemporaryDirectory(dir=TMP) as tmp:
            path=Path(tmp)/'manual.json';path.write_text(json.dumps({'aerodinamica.cd0':{'modo':'manual','valor':.0152}}))
            cfg=cargar_entradas(ROOT,base=ROOT/'datos/casos_zara/initial_calibrado.json',parametros=path)
            c,t,m,a,s,z,r=cargar(ROOT,configuracion=cfg);answer=resolver(c,t,m,s,z,r,ROOT)
            self.assertAlmostEqual(answer['cd0_base_limpia'],.0152,places=10)
            self.assertTrue(cfg['carga_entradas']['normalizaciones'])
    def test_cd0_y_ld_manuales_first_order_se_respetan(self):
        with tempfile.TemporaryDirectory(dir=TMP) as tmp:
            path=Path(tmp)/'manual.json';path.write_text(json.dumps({'aerodinamica.cd0':{'modo':'manual','valor':.0144},
                'aerodinamica.ld_max':{'modo':'manual','valor':18.}}))
            cfg=cargar_entradas(ROOT,base=ROOT/'datos/casos_zara/primer_orden.json',parametros=path)
            c,t,m,a,s,z,r=cargar(ROOT,configuracion=cfg);answer=resolver(c,t,m,s,z,r,ROOT)
            self.assertAlmostEqual(answer['cd0_base_limpia'],.0144,places=10)
            self.assertAlmostEqual(answer['ld_max'],18.,places=10)
            self.assertAlmostEqual(answer['k'],1/(4*.0144*18**2),places=10)
    def test_perfil_manual_conserva_vacio_y_aplica_polar(self):
        cfg=cargar_entradas(ROOT,base=ROOT/'datos/casos_zara/initial_calibrado.json',perfil='manual')
        c,t,m,a,s,z,r=cargar(ROOT,configuracion=cfg);answer=resolver(c,t,m,s,z,r,ROOT)
        self.assertAlmostEqual(answer['m0_kg'],self.result['m0_kg'],delta=.001)
        self.assertEqual(c['masas']['metodo_oew'],'raymer_historico')
    def test_referencias_academicas_integrado(self):
        cfg={'academicos':{'cargas_ala':{'masa_kg':'@m0_kg','b_m':'@b_m'}}}
        r={'mtow_kg':100000.,'geometria':{'ala':{'envergadura_m':40.,'superficie_m2':200.}}}
        data=evaluar_academicos(cfg,r)
        self.assertEqual(data['cargas_ala']['estado'],'calculado')
        self.assertAlmostEqual(data['cargas_ala']['resultado']['cortante_raiz_analitico_n'],50000*G)
    def test_snapshot_recarga_mismas_entradas(self):
        with tempfile.TemporaryDirectory(dir=TMP) as tmp:
            cfg=cargar_entradas(ROOT,base=ROOT/'datos/casos_zara/initial_calibrado.json')
            path=guardar_entradas(cfg,Path(tmp)/'caso.json')
            c,t,m,a,s,z,r=cargar(ROOT,path,configuracion=cargar_entradas(ROOT,base=path))
            answer=resolver(c,t,m,s,z,r,ROOT)
            self.assertAlmostEqual(answer['m0_kg'],self.result['m0_kg'],delta=.001)
    def test_reserva_tiempo_mision_integrada(self):
        class Mapa:
            def evaluar(self,h,mach):return 1.,.5
        c=deepcopy(self.cfg);c['mision'].update(alcance_nmi=500.,alcance_total_destino_nmi=500.,
            perfil_ascenso='prescrito',taxi_previo_kg=0.,contingencia_fraccion_trip=0.,reserva_final_kg=0.,reserva_tiempo_fraccion=.1)
        c['aerodinamica']['metodo']='prescrito'
        segments=[dict(nombre='Cruise',tipo='crucero',grupo='mision',valor=1.,altitud_m=6000.,mach=.6),
            dict(nombre='Reserva temporal',tipo='reserva_tiempo',grupo='reserva',valor=.1,altitud_m=6000.,mach=.6)]
        answer=calcular_mision_4(200000,6000,c,segments,Mapa(),masa_seca_kg=100000,combustible_inicial_kg=100000)
        rows=answer['segmentos']
        self.assertAlmostEqual(rows[1]['duracion_s'],.1*rows[0]['duracion_s'],places=7)
        self.assertAlmostEqual(rows[1]['base_tiempo_hasta_destino_s'],rows[0]['duracion_s'],places=7)
        self.assertGreater(rows[1]['combustible_kg'],0)
    def test_md2_mismo_avion_balance(self):
        result=simular_md2(self.result,self.cfg,modelo='documento',paso_s=120)
        self.assertEqual(len(result['contactos']),5)
        self.assertAlmostEqual(result['duracion_simulada_h'],72)
        self.assertLess(abs(result['balance_masas_residuo_kg']),.001)
        self.assertTrue(all(abs(c['masa_despues_kg']-self.result['m0_kg'])<.001 for c in result['contactos']))
        self.assertEqual(len(result['tramos_verificados']),6)
    def test_md2_contacto_perdido_se_detiene_fisicamente(self):
        answer=simular_md2(self.result,self.cfg,modelo='polar',omitir_contacto=1)
        self.assertIsNotNone(answer['fallo']);self.assertLess(answer['duracion_simulada_h'],24.)
        self.assertEqual(answer['combustible_final_kg'],0.)
        self.assertTrue(all(s['masa_kg']>=answer['masa_seca_kg'] for s in answer['estados']))
        self.assertLess(abs(answer['balance_masas_residuo_kg']),.001)
    def test_excel_todas_formulas_y_shared(self):
        path=ROOT/'datos/referencia/A-C_Preliminary_Sizing.xlsx'
        if not path.exists():self.skipTest('Libro de referencia no instalado')
        book=LibroExcel(path);r=book.verificar_cache_original()
        self.assertEqual(r['total'],239);self.assertEqual(r['coinciden'],239)
        self.assertIn(('3.) Preliminary Sizing II','D23'),book.ast)
    def test_shared_no_mueve_nombre_p0(self):
        f=trasladar_formula('p0*POWER(1-0.02256*A22,5.256)','E22','E23',{'p0':'algo'})
        self.assertIn('p0',f);self.assertIn('A23',f)
    def test_oei_solo_un_factor_numero_motores(self):
        cfg=deepcopy(self.cfg);r=matching_academico(cfg,.0144,.05,ws_values=[685])['curvas'][0]
        cfg['propulsion']['numero_motores']=2
        r2=matching_academico(cfg,.0144,.05,ws_values=[685])['curvas'][0]
        self.assertGreater(r2['segundo_segmento_oei'],r['segundo_segmento_oei'])
        # Se cambia n/(n−1) y el gradiente exigido, no alpha otra vez.
        base=r['segundo_segmento_oei']/(4/3)-.030
        self.assertAlmostEqual(r2['segundo_segmento_oei'],2*(base+.024))


if __name__=='__main__':unittest.main()
