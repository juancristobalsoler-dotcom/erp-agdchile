# -*- coding: utf-8 -*-
"""
ERP AGDchile — Backend Flask + SQLite
"""
from flask import Flask, jsonify, request, send_from_directory, render_template
import sqlite3, os, datetime, json

BASE = os.path.dirname(os.path.abspath(__file__))
DB   = os.path.join(BASE, 'erp.db')
TMPL = os.path.join(BASE, 'templates')

app = Flask(__name__, template_folder=TMPL)
app.config['JSON_AS_ASCII'] = False

@app.template_filter('clp')
def format_clp(value):
    try:
        return "${:,.0f}".format(int(float(value))).replace(',', '.')
    except:
        return '—'

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS ejecutivos (
        id      INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo  TEXT NOT NULL UNIQUE,
        nombre  TEXT NOT NULL
    );
    INSERT OR IGNORE INTO ejecutivos(codigo,nombre) VALUES
        ('OFI','Oficina'),('AAA','Ejecutivo A'),('EHM','Ejecutivo B'),
        ('TSR','Ejecutivo C'),('ASC','Ejecutivo D'),('RLS','Ejecutivo E');

    CREATE TABLE IF NOT EXISTS vehiculos (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        marca           TEXT NOT NULL,
        modelo          TEXT NOT NULL,
        anio            INTEGER,
        color           TEXT,
        kms             INTEGER DEFAULT 0,
        patente         TEXT,
        tipo            TEXT DEFAULT 'Auto',
        chassis         TEXT,
        motor           TEXT,
        origen          TEXT DEFAULT 'CONSIG',
        proveedor_nom   TEXT,
        proveedor_rut   TEXT,
        proveedor_tel   TEXT,
        precio_toma     REAL DEFAULT 0,
        precio_lista    REAL DEFAULT 0,
        gastos          REAL DEFAULT 0,
        fecha_ingreso   TEXT,
        ejecutivo       TEXT,
        estado          TEXT DEFAULT 'STOCK',
        notas           TEXT,
        created_at      TEXT DEFAULT (datetime('now','localtime'))
    );

    CREATE TABLE IF NOT EXISTS ventas (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        vehiculo_id     INTEGER REFERENCES vehiculos(id),
        cliente_nom     TEXT,
        cliente_rut     TEXT,
        cliente_tel     TEXT,
        cliente_email   TEXT,
        cliente_dir     TEXT,
        cliente_ciudad  TEXT,
        precio_venta    REAL DEFAULT 0,
        descuento       REAL DEFAULT 0,
        pagos           TEXT DEFAULT '[]',
        fecha_venta     TEXT,
        ejecutivo       TEXT,
        contribucion    REAL DEFAULT 0,
        notas           TEXT,
        created_at      TEXT DEFAULT (datetime('now','localtime'))
    );
    """)
    conn.commit()
    # Migrar BD existente
    for table, col, defn in [
        ("vehiculos", "tipo",           "TEXT DEFAULT 'Auto'"),
        ("vehiculos", "chassis",        "TEXT DEFAULT ''"),
        ("vehiculos", "motor",          "TEXT DEFAULT ''"),
        ("ventas",    "cliente_dir",    "TEXT DEFAULT ''"),
        ("ventas",    "cliente_ciudad", "TEXT DEFAULT ''"),
        ("ventas",    "pagos",          "TEXT DEFAULT '[]'"),
        ("ventas",    "numero",         "INTEGER"),
        ("ventas",    "pp_vehiculo_id", "INTEGER"),
        ("vehiculos", "como_llego",     "TEXT DEFAULT ''"),
        ("vehiculos", "doc_rtv",            "INTEGER DEFAULT 0"),
        ("vehiculos", "doc_soap",           "INTEGER DEFAULT 0"),
        ("vehiculos", "doc_patente",        "INTEGER DEFAULT 0"),
        ("ventas",    "gastos_transf",      "REAL DEFAULT 0"),
        ("ventas",    "quien_paga_transf",  "TEXT DEFAULT 'CLIENTE'"),
    ]:
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {defn}")
            conn.commit()
        except:
            pass
    conn.close()

# ── FRONTEND ──────────────────────────────────────
@app.route('/')
def index():
    return send_from_directory(TMPL, 'index.html')

@app.route('/dashboard')
def dashboard():
    return send_from_directory(TMPL, 'dashboard_ventas.html')

@app.route('/dashboard_stock')
def dashboard_stock():
    return send_from_directory(TMPL, 'dashboard_stock.html')

MESES_ES = ['','Enero','Febrero','Marzo','Abril','Mayo','Junio',
            'Julio','Agosto','Septiembre','Octubre','Noviembre','Diciembre']

@app.route('/nota/<int:vid>')
def nota_venta(vid):
    conn = get_db()
    v = conn.execute("""
        SELECT vt.*, ve.marca, ve.modelo, ve.anio, ve.patente, ve.color, ve.kms,
               ve.chassis, ve.motor, ve.tipo,
               ve.precio_lista as veh_precio_lista,
               ve.precio_toma, ve.gastos, ve.origen, ve.fecha_ingreso,
               e.nombre as ejec_nom
        FROM ventas vt
        LEFT JOIN vehiculos ve ON vt.vehiculo_id=ve.id
        LEFT JOIN ejecutivos e ON vt.ejecutivo=e.codigo
        WHERE vt.id=?
    """, (vid,)).fetchone()
    if not v:
        conn.close()
        return "Nota no encontrada", 404
    data = dict(v)
    data['pagos'] = json.loads(data.get('pagos') or '[]')
    data['total_pagos'] = sum(float(p.get('monto',0)) for p in data['pagos'])
    data['vehiculo_pp'] = None
    if data.get('pp_vehiculo_id'):
        pp = conn.execute("SELECT * FROM vehiculos WHERE id=?", (data['pp_vehiculo_id'],)).fetchone()
        if pp:
            data['vehiculo_pp'] = dict(pp)
            # Monto de toma del PP viene del pago correspondiente
            for p in data['pagos']:
                if p.get('forma') == 'Parte de Pago':
                    data['vehiculo_pp']['monto_toma'] = float(p.get('monto', 0))
                    break
    conn.close()
    fv = data.get('fecha_venta','')
    if fv:
        try:
            dt = datetime.datetime.strptime(fv, '%Y-%m-%d')
            data['fecha_display'] = f"{dt.day:02d} - {MESES_ES[dt.month]} - {dt.year}"
        except:
            data['fecha_display'] = fv
    else:
        data['fecha_display'] = ''
    now = datetime.datetime.now()
    data['impreso'] = f"cristobal soler - {now.strftime('%d-%m-%Y')} - {now.strftime('%H:%M:%S')} - iD{vid}"
    return render_template('nota_venta.html', v=data)

# ── EJECUTIVOS ────────────────────────────────────
@app.route('/api/ejecutivos')
def get_ejecutivos():
    conn = get_db()
    rows = conn.execute("SELECT * FROM ejecutivos ORDER BY nombre").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/ejecutivos', methods=['POST'])
def add_ejecutivo():
    d = request.json
    conn = get_db()
    conn.execute("INSERT INTO ejecutivos(codigo,nombre) VALUES(?,?)",
                 (d['codigo'].upper(), d['nombre']))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

@app.route('/api/ejecutivos/<int:eid>', methods=['PUT'])
def update_ejecutivo(eid):
    d = request.json
    conn = get_db()
    conn.execute("UPDATE ejecutivos SET codigo=?, nombre=? WHERE id=?",
                 (d['codigo'].upper(), d['nombre'], eid))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

@app.route('/api/ejecutivos/<int:eid>', methods=['DELETE'])
def delete_ejecutivo(eid):
    conn = get_db()
    conn.execute("DELETE FROM ejecutivos WHERE id=?", (eid,))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

# ── VEHICULOS ─────────────────────────────────────
@app.route('/api/vehiculos')
def get_vehiculos():
    estado = request.args.get('estado', '')
    conn = get_db()
    q = "SELECT v.*, e.nombre as ejec_nom FROM vehiculos v LEFT JOIN ejecutivos e ON v.ejecutivo=e.codigo"
    params = []
    if estado:
        q += " WHERE v.estado=?"; params.append(estado)
    q += " ORDER BY v.created_at DESC"
    rows = conn.execute(q, params).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/vehiculos', methods=['POST'])
def add_vehiculo():
    d = request.json
    if not d.get('fecha_ingreso'):
        d['fecha_ingreso'] = datetime.date.today().isoformat()
    conn = get_db()
    cur = conn.execute("""
        INSERT INTO vehiculos(marca,modelo,anio,color,kms,patente,tipo,chassis,motor,
            origen,proveedor_nom,proveedor_rut,proveedor_tel,
            precio_toma,precio_lista,gastos,fecha_ingreso,ejecutivo,notas,como_llego,
            doc_rtv,doc_soap,doc_patente)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (d.get('marca',''), d.get('modelo',''), d.get('anio'), d.get('color',''),
          d.get('kms',0), d.get('patente',''), d.get('tipo','Auto'),
          d.get('chassis',''), d.get('motor',''),
          d.get('origen','CONSIG'),
          d.get('proveedor_nom',''), d.get('proveedor_rut',''), d.get('proveedor_tel',''),
          d.get('precio_toma',0), d.get('precio_lista',0), d.get('gastos',0),
          d['fecha_ingreso'], d.get('ejecutivo',''), d.get('notas',''), d.get('como_llego',''),
          d.get('doc_rtv',0), d.get('doc_soap',0), d.get('doc_patente',0)))
    conn.commit()
    vid = cur.lastrowid
    conn.close()
    return jsonify({'ok': True, 'id': vid})

@app.route('/api/vehiculos/<int:vid>', methods=['PUT'])
def update_vehiculo(vid):
    d = request.json
    conn = get_db()
    conn.execute("""
        UPDATE vehiculos SET marca=?,modelo=?,anio=?,color=?,kms=?,patente=?,tipo=?,
        chassis=?,motor=?,origen=?,proveedor_nom=?,proveedor_rut=?,proveedor_tel=?,
        precio_toma=?,precio_lista=?,gastos=?,fecha_ingreso=?,ejecutivo=?,notas=?,como_llego=?,
        doc_rtv=?,doc_soap=?,doc_patente=?
        WHERE id=?
    """, (d.get('marca',''), d.get('modelo',''), d.get('anio'), d.get('color',''),
          d.get('kms',0), d.get('patente',''), d.get('tipo','Auto'),
          d.get('chassis',''), d.get('motor',''),
          d.get('origen','CONSIG'),
          d.get('proveedor_nom',''), d.get('proveedor_rut',''), d.get('proveedor_tel',''),
          d.get('precio_toma',0), d.get('precio_lista',0), d.get('gastos',0),
          d.get('fecha_ingreso',''), d.get('ejecutivo',''), d.get('notas',''), d.get('como_llego',''),
          d.get('doc_rtv',0), d.get('doc_soap',0), d.get('doc_patente',0), vid))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

@app.route('/api/vehiculos/<int:vid>', methods=['DELETE'])
def delete_vehiculo(vid):
    conn = get_db()
    # Si el vehículo tiene venta asociada, anularla también
    v = conn.execute("SELECT id, pp_vehiculo_id FROM ventas WHERE vehiculo_id=?", (vid,)).fetchone()
    if v:
        if v['pp_vehiculo_id']:
            conn.execute("DELETE FROM vehiculos WHERE id=?", (v['pp_vehiculo_id'],))
        conn.execute("DELETE FROM ventas WHERE id=?", (v['id'],))
    conn.execute("DELETE FROM vehiculos WHERE id=?", (vid,))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

# ── VENTAS ────────────────────────────────────────
@app.route('/api/ventas')
def get_ventas():
    conn = get_db()
    rows = conn.execute("""
        SELECT vt.*, ve.marca, ve.modelo, ve.anio, ve.patente, ve.color, ve.kms,
               ve.chassis, ve.motor, ve.tipo, ve.precio_toma, ve.gastos,
               ve.origen, ve.proveedor_nom, ve.precio_lista as veh_precio_lista,
               ve.fecha_ingreso, e.nombre as ejec_nom
        FROM ventas vt
        LEFT JOIN vehiculos ve ON vt.vehiculo_id=ve.id
        LEFT JOIN ejecutivos e ON vt.ejecutivo=e.codigo
        ORDER BY vt.fecha_venta DESC
    """).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d['pagos'] = json.loads(d.get('pagos') or '[]')
        result.append(d)
    return jsonify(result)

@app.route('/api/ventas', methods=['POST'])
def add_venta():
    d = request.json
    if not d.get('fecha_venta'):
        d['fecha_venta'] = datetime.date.today().isoformat()
    conn = get_db()
    veh = conn.execute("SELECT precio_toma, gastos FROM vehiculos WHERE id=?",
                       (d['vehiculo_id'],)).fetchone()
    if not veh:
        conn.close()
        return jsonify({'error': 'Vehículo no encontrado'}), 404
    pv              = float(d.get('precio_venta', 0))
    desc            = float(d.get('descuento', 0))
    gastos_transf   = float(d.get('gastos_transf', 0))
    quien_paga      = d.get('quien_paga_transf', 'CLIENTE')
    # Transferencia solo baja el margen si AGD la absorbe
    transf_en_margen = gastos_transf if quien_paga == 'AGD' else 0
    contrib = pv - desc - float(veh['precio_toma']) - float(veh['gastos']) - transf_en_margen
    pagos_json = json.dumps(d.get('pagos', []), ensure_ascii=False)
    numero = conn.execute("SELECT COALESCE(MAX(numero),0)+1 FROM ventas").fetchone()[0]
    cur = conn.execute("""
        INSERT INTO ventas(vehiculo_id, cliente_nom, cliente_rut, cliente_tel, cliente_email,
            cliente_dir, cliente_ciudad, precio_venta, descuento, pagos,
            fecha_venta, ejecutivo, contribucion, notas, numero,
            gastos_transf, quien_paga_transf)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (d['vehiculo_id'], d.get('cliente_nom',''), d.get('cliente_rut',''),
          d.get('cliente_tel',''), d.get('cliente_email',''),
          d.get('cliente_dir',''), d.get('cliente_ciudad',''),
          pv, desc, pagos_json,
          d['fecha_venta'], d.get('ejecutivo',''), contrib, d.get('notas',''), numero,
          gastos_transf, quien_paga))
    conn.execute("UPDATE vehiculos SET estado='VENDIDO' WHERE id=?", (d['vehiculo_id'],))
    venta_id = cur.lastrowid
    # Crear vehículo parte de pago si aplica
    pp_vehiculo_id = None
    for pago in d.get('pagos', []):
        if pago.get('forma') == 'Parte de Pago' and pago.get('pp_marca'):
            pp_cur = conn.execute("""
                INSERT INTO vehiculos(marca,modelo,anio,color,kms,patente,tipo,
                    origen,precio_toma,precio_lista,gastos,fecha_ingreso,estado)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (pago.get('pp_marca',''), pago.get('pp_modelo',''),
                  pago.get('pp_anio'), pago.get('pp_color',''),
                  pago.get('pp_kms',0), pago.get('pp_patente',''),
                  pago.get('pp_tipo','Auto'), 'PP',
                  float(pago.get('monto',0)), float(pago.get('monto',0)), 0,
                  d['fecha_venta'], 'STOCK'))
            pp_vehiculo_id = pp_cur.lastrowid
            conn.execute("UPDATE ventas SET pp_vehiculo_id=? WHERE id=?",
                         (pp_vehiculo_id, venta_id))
            break
    conn.commit()
    conn.close()
    return jsonify({'ok': True, 'id': venta_id, 'contribucion': contrib})

@app.route('/api/ventas/<int:vid>', methods=['DELETE'])
def delete_venta(vid):
    conn = get_db()
    v = conn.execute("SELECT vehiculo_id, pp_vehiculo_id FROM ventas WHERE id=?", (vid,)).fetchone()
    if v:
        conn.execute("UPDATE vehiculos SET estado='STOCK' WHERE id=?", (v['vehiculo_id'],))
        if v['pp_vehiculo_id']:
            conn.execute("DELETE FROM vehiculos WHERE id=?", (v['pp_vehiculo_id'],))
    conn.execute("DELETE FROM ventas WHERE id=?", (vid,))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

# ── DASHBOARD API ─────────────────────────────────
@app.route('/api/dashboard')
def get_dashboard():
    conn = get_db()
    rows = conn.execute("""
        SELECT vt.id,
               ve.marca, ve.modelo, ve.anio as ano, ve.kms, ve.patente,
               ve.fecha_ingreso as fecha_toma,
               ve.precio_toma, ve.precio_lista, ve.gastos, ve.origen,
               vt.fecha_venta, vt.precio_venta, vt.contribucion,
               vt.ejecutivo as tomador,
               CAST(julianday(vt.fecha_venta) - julianday(ve.fecha_ingreso) AS INTEGER) as dias_stock
        FROM ventas vt
        LEFT JOIN vehiculos ve ON vt.vehiculo_id=ve.id
        ORDER BY vt.fecha_venta
    """).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        fv = d.get('fecha_venta','')
        d['año'] = d.pop('ano', None)
        if fv:
            try: d['mes'] = int(fv.split('-')[1])
            except: d['mes'] = 0
        d['dias_stock'] = max(0, d.get('dias_stock') or 0)
        result.append(d)
    return jsonify(result)

# ── STOCK DASHBOARD ───────────────────────────
@app.route('/api/stock_dashboard')
def get_stock_dashboard():
    conn = get_db()
    rows = conn.execute("""
        SELECT v.id, v.marca, v.modelo, v.anio, v.color, v.kms, v.patente, v.tipo,
               v.origen, v.precio_toma, v.precio_lista, v.gastos,
               v.fecha_ingreso, v.ejecutivo, v.notas,
               CAST(julianday('now','localtime') - julianday(v.fecha_ingreso) AS INTEGER) as dias_stock
        FROM vehiculos v
        WHERE v.estado='STOCK'
        ORDER BY v.fecha_ingreso DESC
    """).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

# ── STATS ─────────────────────────────────────────
@app.route('/api/stats')
def get_stats():
    conn = get_db()
    stock  = conn.execute("SELECT COUNT(*) as n FROM vehiculos WHERE estado='STOCK'").fetchone()['n']
    ventas = conn.execute(
        "SELECT COUNT(*) as n, COALESCE(SUM(precio_venta),0) as tv, COALESCE(SUM(contribucion),0) as tc FROM ventas"
    ).fetchone()
    conn.close()
    return jsonify({'stock': stock, 'unidades': ventas['n'],
                    'facturacion': ventas['tv'], 'contribucion': ventas['tc']})

# ── MAIN ──────────────────────────────────────────
if __name__ == '__main__':
    init_db()
    port = int(os.environ.get('PORT', 5050))
    app.run(host='0.0.0.0', port=port, debug=False)
