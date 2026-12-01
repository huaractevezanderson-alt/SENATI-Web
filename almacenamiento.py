"""Almacenamiento independiente del servidor web."""
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

EN_AZURE = bool(os.getenv('WEBSITE_SITE_NAME') or os.getenv('WEBSITE_INSTANCE_ID'))

def ruta_bd():
    valor = os.getenv('SENATI_DB_PATH')
    return Path(valor).expanduser().resolve() if valor else (Path('/home/senati_web/senati.db') if EN_AZURE else Path(__file__).with_name('senati.db'))

@contextmanager
def conexion(ruta):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta, timeout=10)
    try:
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()

def inicializar(ruta):
    with conexion(ruta) as con:
        con.execute('CREATE TABLE IF NOT EXISTS solicitudes (id INTEGER PRIMARY KEY AUTOINCREMENT, estudiante TEXT NOT NULL, categoria TEXT NOT NULL, solicitud TEXT NOT NULL, fecha TEXT NOT NULL)')
        con.execute('CREATE TABLE IF NOT EXISTS limites (tipo TEXT NOT NULL, sujeto TEXT NOT NULL, instante INTEGER NOT NULL)')
        con.execute('CREATE INDEX IF NOT EXISTS idx_limites ON limites(tipo,sujeto,instante)')

def reservar(ruta, tipo, reglas, ahora=None):
    """Reserva una petición de forma atómica. reglas: (sujeto, máximo, segundos)."""
    ahora = int(time.time() if ahora is None else ahora)
    with conexion(ruta) as con:
        con.execute('BEGIN IMMEDIATE')
        con.execute('DELETE FROM limites WHERE instante <= ?', (ahora-86400,))
        for sujeto, maximo, ventana in reglas:
            n = con.execute('SELECT COUNT(*) FROM limites WHERE tipo=? AND sujeto=? AND instante>?', (tipo,sujeto,ahora-ventana)).fetchone()[0]
            if n >= maximo:
                return False
        con.executemany('INSERT INTO limites VALUES (?,?,?)', [(tipo,sujeto,ahora) for sujeto,_,_ in reglas])
        return True
