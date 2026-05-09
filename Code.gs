// ══════════════════════════════════════════════════════════════════════════
// ERP AGDchile — Google Apps Script Backend
// Publicar como: Ejecutar como "Yo" | Acceso "Cualquier persona"
// ══════════════════════════════════════════════════════════════════════════

const SHEET_ID = 'TU_SHEET_ID_AQUI'; // ← reemplaza con el ID de tu Google Sheet

// Columnas de cada hoja (el orden importa — coincide con las cabeceras del Sheet)
const SCHEMAS = {
  Vehiculos: [
    'id','marca','modelo','anio','color','kms','patente','tipo','chassis','motor',
    'origen','ejecutivo','proveedor_nom','proveedor_rut','proveedor_tel',
    'precio_toma','precio_lista','gastos','fecha_ingreso',
    'notas','como_llego','doc_rtv','doc_soap','doc_patente',
    'estado','fecha_venta'
  ],
  Ventas: [
    'id','numero','vehiculo_id','marca','modelo','patente','origen',
    'anio','color','kms','chassis','motor','tipo','precio_lista','precio_toma_vh','gastos_vh',
    'cliente_nom','cliente_rut','cliente_tel','cliente_email','cliente_dir','cliente_ciudad',
    'precio_venta','descuento','contribucion','fecha_venta',
    'ejecutivo','notas','gastos_transf','quien_paga_transf','pagos_json'
  ],
  Ejecutivos: ['id','codigo','nombre']
};

// ── Punto de entrada GET ──────────────────────────────────────────────────
function doGet(e) {
  const action = e.parameter.action || 'ping';
  try {
    const ss = SpreadsheetApp.openById(SHEET_ID);
    let result;
    if      (action === 'getVehiculos')  result = sheetToObjects(ss, 'Vehiculos');
    else if (action === 'getVentas')     result = sheetToObjects(ss, 'Ventas');
    else if (action === 'getEjecutivos') result = sheetToObjects(ss, 'Ejecutivos');
    else if (action === 'getStats')      result = calcStats(ss);
    else                                 result = { ok: true, version: '1.0', ts: Date.now() };
    return jsonOk(result);
  } catch (err) {
    return jsonErr(err.message);
  }
}

// ── Punto de entrada POST ─────────────────────────────────────────────────
// Body esperado: { action: 'add'|'update'|'delete', sheet: 'Vehiculos'|..., data: {}, id: any }
function doPost(e) {
  try {
    const body   = JSON.parse(e.postData.contents);
    const { action, sheet, data, id } = body;
    const ss = SpreadsheetApp.openById(SHEET_ID);
    let result;
    if      (action === 'add')    result = addRow(ss, sheet, data);
    else if (action === 'update') result = updateRow(ss, sheet, id, data);
    else if (action === 'delete') result = deleteRow(ss, sheet, id);
    else throw new Error('Acción desconocida: ' + action);
    return jsonOk(result);
  } catch (err) {
    return jsonErr(err.message);
  }
}

// ── Leer hoja → array de objetos ─────────────────────────────────────────
function sheetToObjects(ss, name) {
  initSheet(ss, name);
  const sh  = ss.getSheetByName(name);
  const all = sh.getDataRange().getValues();
  if (all.length < 2) return [];
  const hdrs = all[0];
  return all.slice(1).map(row => {
    const obj = {};
    hdrs.forEach((h, i) => { obj[h] = (row[i] === '' || row[i] === null) ? null : row[i]; });
    return obj;
  });
}

// ── Agregar fila ──────────────────────────────────────────────────────────
function addRow(ss, name, data) {
  initSheet(ss, name);
  const sh   = ss.getSheetByName(name);
  const hdrs = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0];
  const row  = hdrs.map(h => (h in data ? data[h] : ''));
  sh.appendRow(row);
  return { ok: true, id: data.id };
}

// ── Actualizar fila por ID ────────────────────────────────────────────────
function updateRow(ss, name, id, data) {
  initSheet(ss, name);
  const sh   = ss.getSheetByName(name);
  const all  = sh.getDataRange().getValues();
  const hdrs = all[0];
  const rIdx = all.findIndex((row, i) => i > 0 && String(row[0]) === String(id));
  if (rIdx === -1) throw new Error('Fila no encontrada con id=' + id);
  hdrs.forEach((h, c) => {
    if (h in data) sh.getRange(rIdx + 1, c + 1).setValue(data[h]);
  });
  return { ok: true };
}

// ── Eliminar fila por ID ──────────────────────────────────────────────────
function deleteRow(ss, name, id) {
  initSheet(ss, name);
  const sh  = ss.getSheetByName(name);
  const all = sh.getDataRange().getValues();
  const rIdx = all.findIndex((row, i) => i > 0 && String(row[0]) === String(id));
  if (rIdx === -1) throw new Error('Fila no encontrada con id=' + id);
  sh.deleteRow(rIdx + 1);
  return { ok: true };
}

// ── Estadísticas globales ─────────────────────────────────────────────────
function calcStats(ss) {
  const vehs   = sheetToObjects(ss, 'Vehiculos');
  const ventas = sheetToObjects(ss, 'Ventas');
  return {
    stock:        vehs.filter(v => v.estado === 'STOCK').length,
    unidades:     ventas.length,
    facturacion:  ventas.reduce((s, v) => s + (parseFloat(v.precio_venta) || 0), 0),
    contribucion: ventas.reduce((s, v) => s + (parseFloat(v.contribucion) || 0), 0)
  };
}

// ── Crear hoja con cabeceras si no existe ─────────────────────────────────
function initSheet(ss, name) {
  if (ss.getSheetByName(name)) return;
  const sh   = ss.insertSheet(name);
  const cols = SCHEMAS[name];
  if (cols) {
    sh.getRange(1, 1, 1, cols.length).setValues([cols]);
    sh.getRange(1, 1, 1, cols.length).setFontWeight('bold').setBackground('#d0d0d0');
    sh.setFrozenRows(1);
  }
}

// ── Respuestas JSON ───────────────────────────────────────────────────────
function jsonOk(data) {
  return ContentService.createTextOutput(JSON.stringify(data))
    .setMimeType(ContentService.MimeType.JSON);
}

function jsonErr(msg) {
  return ContentService.createTextOutput(JSON.stringify({ ok: false, error: msg }))
    .setMimeType(ContentService.MimeType.JSON);
}

// ── Utilidad: inicializar todas las hojas manualmente ────────────────────
// Ejecuta esta función UNA vez desde el editor de Apps Script para crear las hojas.
function setupSheets() {
  const ss = SpreadsheetApp.openById(SHEET_ID);
  Object.keys(SCHEMAS).forEach(name => initSheet(ss, name));
  Logger.log('Hojas creadas: ' + Object.keys(SCHEMAS).join(', '));
}
