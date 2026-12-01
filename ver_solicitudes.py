from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).with_name('.env'))
from almacenamiento import ruta_bd, conexion
ruta=ruta_bd()
if not ruta.exists():
    print('Primero ejecuta app.py')
    raise SystemExit(1)
with conexion(ruta) as con:
    datos=con.execute('SELECT id, estudiante, categoria, solicitud, fecha FROM solicitudes ORDER BY id').fetchall()
print('SOLICITUDES DE DEMOSTRACIÓN (fecha UTC)')
for fila in datos: print(' | '.join(map(str,fila)))
print(f'Total de solicitudes: {len(datos)}')
