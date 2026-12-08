import unittest
from validacion.validar_regresion import familia


class IdentidadFamilia(unittest.TestCase):
    def test_modelo_prevalece_sobre_alias_erroneo_fast(self):
        self.assertEqual(familia({'modelo':'A350_941','grupo':'A340-900'}),'A350')
        self.assertEqual(familia({'modelo':'A350_1041','grupo':'A340-1000'}),'A350')
        self.assertEqual(familia({'modelo':'nombre libre','grupo':'B747-8'}),'B747')
        self.assertEqual(familia({'modelo':'B748','grupo':'B747-8'}),'B747')
        self.assertEqual(familia({'modelo':'B773','grupo':'B777-300'}),'B777')


if __name__=='__main__':unittest.main()
