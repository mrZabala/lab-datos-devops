import os
import random
from datetime import datetime, timedelta
import pandas as pd
from sqlalchemy import create_engine

DB_HOST = os.getenv("POSTGRES_HOST", "postgres")
DB_PORT = os.getenv("POSTGRES_PORT", "5432")
DB_NAME = os.getenv("POSTGRES_DB", "analitica_db")
DB_USER = os.getenv("POSTGRES_USER", "admin_datos")
DB_PASS = os.getenv("POSTGRES_PASSWORD", "TuPasswordSegura123!")

url = f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(url)

# Generación de 50,000 registros de ventas para pruebas
random.seed(42)
sucursales = ["Santo Domingo Este", "Distrito Nacional", "Santiago", "La Romana"]
categorias = ["Tecnología", "Hogar", "Accesorios", "Oficina"]
metodos_pago = ["Tarjeta", "Transferencia", "Efectivo"]
inicio = datetime(2025, 1, 1)

filas = []
for i in range(1, 50001):
    fecha = inicio + timedelta(days=random.randint(0, 700))
    cantidad = random.randint(1, 5)
    precio_unit = round(random.uniform(350, 18500), 2)
    filas.append({
        "id_venta": i,
        "fecha": fecha.date(),
        "sucursal": random.choice(sucursales),
        "categoria": random.choice(categorias),
        "metodo_pago": random.choice(metodos_pago),
        "cantidad": cantidad,
        "precio_unitario": precio_unit,
        "total": round(cantidad * precio_unit, 2),
    })

    df = pd.DataFrame(filas)
    df.to_sql("ventas_lab", engine, if_exists="replace", index=False)
    print(f"Carga completa: {len(df)} registros insertados en la tabla 'ventas_lab'.")