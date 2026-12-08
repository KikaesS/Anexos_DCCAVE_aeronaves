import json
from pathlib import Path
import tempfile
import unittest
from motor_calculo.solver import cargar

ROOT=Path(__file__).resolve().parents[1]


class Entradas(unittest.TestCase):
    def test_snapshot_sin_inventario_no_duplica_sistema_receptor(self):
        cfg=cargar(ROOT)[0]
        expected=cfg['masas']['sistemas_adicionales_kg']
        cfg['masas'].pop('archivo_inventario_vvip')
        public={k:v for k,v in cfg.items() if not k.startswith('_')}
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'snapshot.json'
            p.write_text(json.dumps(public),encoding='utf-8')
            again=cargar(ROOT,p)[0]
        self.assertEqual(again['masas']['sistemas_adicionales_kg'],expected)


if __name__=='__main__':unittest.main()
