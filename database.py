"""SQLite schema, request-scoped connections and legacy data migrations."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from flask import current_app, g

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS insumos(id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, categoria TEXT DEFAULT '', unidad TEXT NOT NULL DEFAULT 'kg', stock_min REAL NOT NULL DEFAULT 0, activo INTEGER NOT NULL DEFAULT 1, proveedor_id INTEGER REFERENCES proveedores(id) ON DELETE SET NULL);
CREATE TABLE IF NOT EXISTS lotes(id INTEGER PRIMARY KEY, insumo_id INTEGER NOT NULL REFERENCES insumos(id), codigo TEXT DEFAULT '', fecha_entrada TEXT NOT NULL, vencimiento TEXT, cantidad_inicial REAL NOT NULL, cantidad REAL NOT NULL, coste_unitario REAL NOT NULL DEFAULT 0, origen TEXT DEFAULT 'Compra');
CREATE TABLE IF NOT EXISTS compras(id INTEGER PRIMARY KEY, fecha TEXT NOT NULL, proveedor TEXT DEFAULT '', insumo_id INTEGER NOT NULL REFERENCES insumos(id), cantidad REAL NOT NULL, coste_total REAL NOT NULL DEFAULT 0, lote_id INTEGER REFERENCES lotes(id));
CREATE TABLE IF NOT EXISTS proveedores(id INTEGER PRIMARY KEY, nombre TEXT NOT NULL UNIQUE, cif TEXT DEFAULT '', telefono TEXT DEFAULT '', email TEXT DEFAULT '', notas TEXT DEFAULT '', activo INTEGER NOT NULL DEFAULT 1, creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS compras_cabecera(id INTEGER PRIMARY KEY, proveedor_id INTEGER REFERENCES proveedores(id) ON DELETE RESTRICT, fecha TEXT NOT NULL, referencia TEXT DEFAULT '', estado TEXT NOT NULL DEFAULT 'borrador' CHECK(estado IN ('borrador','recibida','cancelada')), subtotal REAL NOT NULL DEFAULT 0 CHECK(subtotal>=0), notas TEXT DEFAULT '', creada_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, recibida_en TEXT, legado_id INTEGER UNIQUE);
CREATE TABLE IF NOT EXISTS compras_lineas(id INTEGER PRIMARY KEY, compra_id INTEGER NOT NULL REFERENCES compras_cabecera(id) ON DELETE CASCADE, insumo_id INTEGER NOT NULL REFERENCES insumos(id) ON DELETE RESTRICT, cantidad REAL NOT NULL CHECK(cantidad>0), coste_unitario REAL NOT NULL DEFAULT 0 CHECK(coste_unitario>=0), total REAL NOT NULL CHECK(total>=0), codigo_lote TEXT DEFAULT '', vencimiento TEXT, cantidad_recibida REAL NOT NULL DEFAULT 0, lote_id INTEGER REFERENCES lotes(id) ON DELETE RESTRICT);
CREATE INDEX IF NOT EXISTS idx_compras_fecha ON compras_cabecera(fecha DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_compras_estado ON compras_cabecera(estado);
CREATE INDEX IF NOT EXISTS idx_compras_lineas_compra ON compras_lineas(compra_id);
CREATE TABLE IF NOT EXISTS recetas(id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, producto_id INTEGER, rendimiento REAL NOT NULL DEFAULT 1, unidad_rendimiento TEXT NOT NULL DEFAULT 'porciones', pasos TEXT DEFAULT '', ocr_texto TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS productos(id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, unidad TEXT NOT NULL DEFAULT 'unidad', precio_venta REAL NOT NULL DEFAULT 0, stock REAL NOT NULL DEFAULT 0, stock_min REAL NOT NULL DEFAULT 0, activo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS receta_detalle(id INTEGER PRIMARY KEY, receta_id INTEGER NOT NULL REFERENCES recetas(id) ON DELETE CASCADE, insumo_id INTEGER NOT NULL REFERENCES insumos(id), cantidad REAL NOT NULL);
CREATE TABLE IF NOT EXISTS produccion(id INTEGER PRIMARY KEY, fecha TEXT NOT NULL, receta_id INTEGER NOT NULL REFERENCES recetas(id), cantidad REAL NOT NULL, producto_id INTEGER NOT NULL REFERENCES productos(id), merma REAL NOT NULL DEFAULT 0, notas TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS ventas(id INTEGER PRIMARY KEY, fecha TEXT NOT NULL, producto_id INTEGER NOT NULL REFERENCES productos(id), cantidad REAL NOT NULL, precio_unitario REAL NOT NULL, medio_pago TEXT DEFAULT 'Efectivo');
CREATE TABLE IF NOT EXISTS movimientos(id INTEGER PRIMARY KEY, fecha TEXT NOT NULL, tipo TEXT NOT NULL, referencia TEXT NOT NULL, detalle TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS produccion_consumos(id INTEGER PRIMARY KEY, produccion_id INTEGER NOT NULL REFERENCES produccion(id) ON DELETE CASCADE, insumo_id INTEGER NOT NULL REFERENCES insumos(id), lote_id INTEGER NOT NULL REFERENCES lotes(id), cantidad REAL NOT NULL CHECK(cantidad>0), coste_unitario REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS configuracion(clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
"""

# Columns added after a table was first released. init_db adds the missing ones,
# so existing rows take the default: earlier production was always confirmed.
ADDED_COLUMNS = {
    "insumos": {"proveedor_id": "INTEGER REFERENCES proveedores(id) ON DELETE SET NULL"},
    "recetas": {"activo": "INTEGER NOT NULL DEFAULT 1"},
    "produccion": {
        "estado": "TEXT NOT NULL DEFAULT 'confirmada' CHECK(estado IN ('planificada','confirmada','cancelada'))",
        "cantidad_objetivo": "REAL",
        "responsable": "TEXT NOT NULL DEFAULT ''",
        "coste_ingredientes": "REAL",
    },
}


def get_db():
    """Return the SQLite connection bound to the current Flask app context."""
    if "db" not in g:
        connection = sqlite3.connect(current_app.config["DATABASE"])
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        g.db = connection
    return g.db


def close_db(error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_app(app):
    app.teardown_appcontext(close_db)


def init_db(database_path):
    """Create the current schema and migrate the first version's purchases once."""
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.executescript(SCHEMA)
        for table, columns in ADDED_COLUMNS.items():
            existing = {row[1] for row in connection.execute(f"PRAGMA table_info({table})").fetchall()}
            for name, definition in columns.items():
                if name not in existing:
                    connection.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
        old_columns = {row[1] for row in connection.execute("PRAGMA table_info(compras)").fetchall()}
        legacy_columns = {"fecha", "proveedor", "insumo_id", "cantidad", "coste_total", "lote_id"}
        if legacy_columns.issubset(old_columns):
            legacy_rows = connection.execute(
                "SELECT id,fecha,proveedor,insumo_id,cantidad,coste_total,lote_id FROM compras ORDER BY id"
            ).fetchall()
            for old in legacy_rows:
                if connection.execute("SELECT 1 FROM compras_cabecera WHERE legado_id=?", (old[0],)).fetchone():
                    continue
                supplier_id = None
                if old[2]:
                    connection.execute("INSERT OR IGNORE INTO proveedores(nombre) VALUES(?)", (old[2],))
                    supplier_id = connection.execute("SELECT id FROM proveedores WHERE nombre=?", (old[2],)).fetchone()[0]
                header = connection.execute(
                    """INSERT INTO compras_cabecera
                       (proveedor_id,fecha,estado,subtotal,notas,recibida_en,legado_id)
                       VALUES(?,?,'recibida',?,?,CURRENT_TIMESTAMP,?)""",
                    (supplier_id, old[1], old[5], "Migrada desde el registro anterior", old[0]),
                )
                connection.execute(
                    """INSERT INTO compras_lineas
                       (compra_id,insumo_id,cantidad,coste_unitario,total,cantidad_recibida,lote_id)
                       VALUES(?,?,?,?,?,?,?)""",
                    (header.lastrowid, old[3], old[4], old[5] / old[4] if old[4] else 0, old[5], old[4], old[6]),
                )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def db():
    """Compatibility-friendly alias used by the API modules."""
    return get_db()


def rows(sql, args=()):
    return get_db().execute(sql, args).fetchall()


def one(sql, args=()):
    return get_db().execute(sql, args).fetchone()


@contextmanager
def transaction():
    """Commit everything done inside the block, or nothing if it raises."""
    connection = get_db()
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield connection
    except BaseException:
        connection.rollback()
        raise
    connection.commit()


def record_movement(kind, reference, detail):
    get_db().execute(
        "INSERT INTO movimientos(fecha,tipo,referencia,detalle) VALUES(?,?,?,?)",
        (datetime.now().isoformat(timespec="minutes"), kind, str(reference), detail),
    )
