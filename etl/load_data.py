import os
import random
from datetime import datetime, timedelta
import pandas as pd
from sqlalchemy import create_engine, text

DB_HOST = os.getenv("POSTGRES_HOST", "postgres")
DB_PORT = os.getenv("POSTGRES_PORT", "5432")
DB_NAME = os.getenv("POSTGRES_DB", "analitica_db")
DB_USER = os.getenv("POSTGRES_USER", "admin_datos")
DB_PASS = os.getenv("POSTGRES_PASSWORD", "TuPasswordSegura123!")

url = f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(url)

# 1. Generación de 100,000 registros en memoria
random.seed(42)
sucursales = ["Santo Domingo Este", "Distrito Nacional", "Santiago", "La Romana"]
categorias = ["Tecnología", "Hogar", "Accesorios", "Oficina"]
metodos_pago = ["Tarjeta", "Transferencia", "Efectivo"]
inicio = datetime(2025, 1, 1)

filas = []
for i in range(1, 100001):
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

    if i % 25000 == 0:
        print(f"Progreso: {i} registros generados.")

        df = pd.DataFrame(filas)

        # 2. Crear esquemas ANTES de llamar a to_sql
        with engine.begin() as conn:
            conn.execute(text("CREATE SCHEMA IF NOT EXISTS raw;"))
            conn.execute(text("CREATE SCHEMA IF NOT EXISTS dw;"))

            # 3. Cargar capa RAW
            df.to_sql(
                "ventas_lab",
                engine,
                schema="raw",
                if_exists="replace",
                index=False,
                chunksize=5000,
                method="multi",
            )
            print(f"RAW listo: {len(df)} registros en raw.ventas_lab.")

            # 4. Construir Modelo en Estrella (Capa DW)
            star_schema_sql = """
            DROP MATERIALIZED VIEW IF EXISTS dw.mv_resumen_mensual_ventas;
            DROP TABLE IF EXISTS dw.fact_ventas;
            DROP TABLE IF EXISTS dw.dim_sucursal;
            DROP TABLE IF EXISTS dw.dim_categoria;
            DROP TABLE IF EXISTS dw.dim_metodo_pago;
            DROP TABLE IF EXISTS dw.dim_fecha;

            CREATE TABLE dw.dim_sucursal (
                id_sucursal SERIAL PRIMARY KEY,
                nombre VARCHAR(100) UNIQUE NOT NULL
            );

            CREATE TABLE dw.dim_categoria (
                id_categoria SERIAL PRIMARY KEY,
                nombre VARCHAR(100) UNIQUE NOT NULL
            );

            CREATE TABLE dw.dim_metodo_pago (
                id_metodo_pago SERIAL PRIMARY KEY,
                nombre VARCHAR(50) UNIQUE NOT NULL
            );

            CREATE TABLE dw.dim_fecha (
                fecha DATE PRIMARY KEY,
                anio INT NOT NULL,
                mes INT NOT NULL,
                trimestre INT NOT NULL,
                dia_semana INT NOT NULL,
                es_fin_semana BOOLEAN NOT NULL
            );

            INSERT INTO dw.dim_sucursal (nombre)
            SELECT DISTINCT sucursal FROM raw.ventas_lab ORDER BY sucursal;

            INSERT INTO dw.dim_categoria (nombre)
            SELECT DISTINCT categoria FROM raw.ventas_lab ORDER BY categoria;

            INSERT INTO dw.dim_metodo_pago (nombre)
            SELECT DISTINCT metodo_pago FROM raw.ventas_lab ORDER BY metodo_pago;

            INSERT INTO dw.dim_fecha (fecha, anio, mes, trimestre, dia_semana, es_fin_semana)
            SELECT DISTINCT
            fecha,
            EXTRACT(YEAR FROM fecha)::INT,
            EXTRACT(MONTH FROM fecha)::INT,
            EXTRACT(QUARTER FROM fecha)::INT,
            EXTRACT(ISODOW FROM fecha)::INT,
            EXTRACT(ISODOW FROM fecha) IN (6, 7)
            FROM raw.ventas_lab
            ORDER BY fecha;

            CREATE TABLE dw.fact_ventas (
                id_venta INT PRIMARY KEY,
                fecha DATE NOT NULL REFERENCES dw.dim_fecha(fecha),
                id_sucursal INT NOT NULL REFERENCES dw.dim_sucursal(id_sucursal),
                id_categoria INT NOT NULL REFERENCES dw.dim_categoria(id_categoria),
                id_metodo_pago INT NOT NULL REFERENCES dw.dim_metodo_pago(id_metodo_pago),
                cantidad INT NOT NULL,
                precio_unitario NUMERIC(12, 2) NOT NULL,
                total NUMERIC(14, 2) NOT NULL
            );

            INSERT INTO dw.fact_ventas (
                id_venta, fecha, id_sucursal, id_categoria, id_metodo_pago, cantidad, precio_unitario, total
            )
            SELECT
            r.id_venta,
            r.fecha,
            s.id_sucursal,
            c.id_categoria,
            m.id_metodo_pago,
            r.cantidad,
            r.precio_unitario,
            r.total
            FROM raw.ventas_lab r
            JOIN dw.dim_sucursal s ON r.sucursal = s.nombre
            JOIN dw.dim_categoria c ON r.categoria = c.nombre
            JOIN dw.dim_metodo_pago m ON r.metodo_pago = m.nombre;

            CREATE INDEX idx_fact_ventas_fecha ON dw.fact_ventas(fecha);
            CREATE INDEX idx_fact_ventas_sucursal ON dw.fact_ventas(id_sucursal);
            CREATE INDEX idx_fact_ventas_categoria ON dw.fact_ventas(id_categoria);
            CREATE INDEX idx_fact_ventas_compuesto ON dw.fact_ventas(fecha, id_sucursal, id_categoria);

            CREATE MATERIALIZED VIEW dw.mv_resumen_mensual_ventas AS
            SELECT
            f.anio,
            f.mes,
            s.nombre AS sucursal,
            c.nombre AS categoria,
            COUNT(v.id_venta) AS total_transacciones,
            SUM(v.cantidad) AS unidades_vendidas,
            SUM(v.total) AS ingresos_totales,
            ROUND(AVG(v.total), 2) AS ticket_promedio
            FROM dw.fact_ventas v
            JOIN dw.dim_fecha f ON v.fecha = f.fecha
            JOIN dw.dim_sucursal s ON v.id_sucursal = s.id_sucursal
            JOIN dw.dim_categoria c ON v.id_categoria = c.id_categoria
            GROUP BY f.anio, f.mes, s.nombre, c.nombre;

            CREATE UNIQUE INDEX idx_mv_resumen_mensual
            ON dw.mv_resumen_mensual_ventas(anio, mes, sucursal, categoria);
            """

            with engine.begin() as conn:
                conn.execute(text(star_schema_sql))

                print("DW listo: modelo en estrella, índices y vista materializada creados.")