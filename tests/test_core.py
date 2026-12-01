import tempfile
import unittest
from pathlib import Path
from almacenamiento import inicializar, reservar, conexion
from azure_config import endpoint_v1

class Core(unittest.TestCase):
    def test_endpoint(self):
        self.assertEqual(endpoint_v1('https://test.openai.azure.com/'),'https://test.openai.azure.com/openai/v1/')
        self.assertEqual(endpoint_v1('https://test.services.ai.azure.com/openai/v1/'),'https://test.services.ai.azure.com/openai/v1/')
        for valor in ('http://test.openai.azure.com','https://evil.example','https://test.openai.azure.com/path','https://test.openai.azure.com/?x=1'):
            with self.assertRaises(ValueError): endpoint_v1(valor)
    def test_db(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'nested'/'db.sqlite'; inicializar(p)
            with conexion(p) as c:
                c.execute('INSERT INTO solicitudes(estudiante,categoria,solicitud,fecha) VALUES (?,?,?,?)',('Demo','Otros','Consulta','2026-01-01'))
            inicializar(p)
            with conexion(p) as c: self.assertEqual(c.execute('SELECT COUNT(*) FROM solicitudes').fetchone()[0],1)
    def test_limite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'db.sqlite'; inicializar(p)
            self.assertTrue(reservar(p,'chat',[('a',1,60),('global',2,86400)],100000))
            self.assertFalse(reservar(p,'chat',[('a',1,60),('global',2,86400)],100001))
            self.assertTrue(reservar(p,'chat',[('b',1,60),('global',2,86400)],100002))
            self.assertFalse(reservar(p,'chat',[('c',1,60),('global',2,86400)],100061))
            self.assertTrue(reservar(p,'chat',[('a',1,60),('global',2,86400)],186402))
if __name__=='__main__': unittest.main()
