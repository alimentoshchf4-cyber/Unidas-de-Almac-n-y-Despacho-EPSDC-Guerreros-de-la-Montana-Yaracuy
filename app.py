from datetime import datetime, date
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import uuid
from fpdf import FPDF
import pandas as pd
import streamlit as st

# ==============================================================================
# 1. IDENTIDAD INSTITUCIONAL, LOGOS Y GOBERNANZA EPSDC
# ==============================================================================
st.set_page_config(
    page_title="EPSDC Guerreros de la Montaña de Yaracuy | Almacén, Recepción y Despacho",
    page_icon="🏔️",
    layout="wide",
)

BASE_DIR = Path(__file__).resolve().parent
ENTIDAD_NOMBRE = "EPSDC Guerreros de la Montaña de Yaracuy"
ENTIDAD_RIF = "RIF: 507789474"
ENTIDAD_SUBTITULO = (
    f"Empresa de Propiedad Social Directa Comunal · {ENTIDAD_RIF} · Yaracuy, Venezuela · "
    "Alianza: Torrefactora El Cafetal & Por Tu Café"
)
DB_PATH = str(BASE_DIR / "guerreros_montana_epsdc.db")

LOGOS_CONFIG = [
    {"archivo": "logo_elcafetal.jpg", "titulo": "Torrefactora El Cafetal"},
    {"archivo": "logo_portucafe.jpg", "titulo": "Por Tu Café"},
]


def resolver_ruta_logo(nombre_archivo: str) -> Path | None:
    """Busca el logo en la raíz del repositorio o en subcarpetas habituales."""
    candidatas = [
        BASE_DIR / nombre_archivo,
        BASE_DIR / "assets" / nombre_archivo,
        BASE_DIR / "logos" / nombre_archivo,
        BASE_DIR / "images" / nombre_archivo,
        BASE_DIR / "img" / nombre_archivo,
        Path(nombre_archivo),
    ]
    for ruta in candidatas:
        if ruta.exists() and ruta.is_file():
            return ruta
    return None


def renderizar_logos_aliados(ancho: int = 115, en_barra_lateral: bool = False) -> None:
    """Renderiza logo_elcafetal.jpg y logo_portucafe.jpg si están presentes."""
    contenedor = st.sidebar if en_barra_lateral else st
    cols = contenedor.columns(len(LOGOS_CONFIG))
    for col, logo in zip(cols, LOGOS_CONFIG):
        ruta = resolver_ruta_logo(logo["archivo"])
        with col:
            if ruta is not None:
                st.image(str(ruta), caption=logo["titulo"], width=ancho)
            else:
                st.caption(f"⚠️ {logo['titulo']} ({logo['archivo']} no encontrado)")


TIPOS_ITEM = [
    "Materia Prima",
    "Producto Terminado",
    "Insumos",
    "Materiales",
    "Suministros",
]

LINEAS_NEGOCIO = [
    "Agroalimentaria",
    "Agrotécnica y Ferretera",
]

ESTADOS_CALIDAD = ["Aprobado", "Cuarentena / Observado", "Rechazado"]
TIPOS_INGRESO = [
    "Compra / Acopio Agrícola (OC)",
    "Producción / Maquila El Cafetal",
    "Devolución / Reingreso de Ruta",
    "Suministro / Consumo Interno",
]
REGLAS_SALIDA = ["FEFO", "FIFO", "LIFO", "Directo / Sin Rotación"]
ESTADOS_DESPACHO = ["Preparado / Picking", "Cargado en Unidad", "Despachado"]


# ==============================================================================
# 2. GENERACIÓN DE DOCUMENTOS PDF OFICIALES (ACTAS Y GUÍAS DE DESPACHO)
# ==============================================================================
def _txt_pdf(valor: object) -> str:
    """Normaliza texto a Latin-1 seguro para FPDF estándar."""
    return str(valor or "").encode("latin-1", "replace").decode("latin-1")


class DocumentoEPSDCPDF(FPDF):
    def __init__(self, titulo_doc: str, codigo_doc: str):
        super().__init__(orientation="P", unit="mm", format="Letter")
        self.titulo_doc = titulo_doc
        self.codigo_doc = codigo_doc
        self.set_auto_page_break(auto=True, margin=18)

    def header(self):
        logo_izq = resolver_ruta_logo("logo_elcafetal.jpg")
        logo_der = resolver_ruta_logo("logo_portucafe.jpg")

        if logo_izq is not None:
            try:
                self.image(str(logo_izq), x=12, y=10, w=22)
            except Exception:
                pass
        if logo_der is not None:
            try:
                self.image(str(logo_der), x=182, y=10, w=22)
            except Exception:
                pass

        self.set_xy(36, 11)
        self.set_font("Helvetica", "B", 11)
        self.cell(142, 5, _txt_pdf(ENTIDAD_NOMBRE.upper()), align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_x(36)
        self.set_font("Helvetica", "", 8.5)
        self.cell(
            142,
            4.5,
            _txt_pdf(f"{ENTIDAD_RIF} · Unidad de Almacén, Recepción y Despacho · Yaracuy, Venezuela"),
            align="C",
            new_x="LMARGIN",
            new_y="NEXT",
        )
        self.set_x(36)
        self.set_font("Helvetica", "B", 10)
        self.cell(
            142,
            6,
            _txt_pdf(f"{self.titulo_doc} — Nro. {self.codigo_doc}"),
            align="C",
            new_x="LMARGIN",
            new_y="NEXT",
        )
        self.ln(4)
        self.set_draw_color(60, 60, 60)
        self.line(12, self.get_y(), 204, self.get_y())
        self.ln(4)

    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", "I", 7.5)
        self.set_text_color(90, 90, 90)
        self.cell(
            0,
            5,
            _txt_pdf(
                f"Documento emitido por Sistema Operativo {ENTIDAD_NOMBRE} ({ENTIDAD_RIF}) · "
                f"Impreso: {datetime.now().strftime('%Y-%m-%d %H:%M')} · Página {self.page_no()}"
            ),
            align="C",
        )


def generar_pdf_acta_recepcion(acta: dict) -> bytes:
    """Genera un Acta de Recepción y Pesaje oficial en formato PDF descargable."""
    pdf = DocumentoEPSDCPDF("ACTA DE RECEPCIÓN Y CERTIFICACIÓN DE CALIDAD", acta["acta_id"])
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_fill_color(235, 240, 235)
    pdf.cell(
        192,
        6.5,
        _txt_pdf("1. IDENTIFICACIÓN DEL INGRESO Y PRE-ARRIBO"),
        border=1,
        fill=True,
        new_x="LMARGIN",
        new_y="NEXT",
    )

    filas_id = [
        ("Código de Acta:", acta["acta_id"], "Fecha / Hora Registro:", acta["fecha_registro"]),
        ("Tipo de Ingreso:", acta["tipo_ingreso"], "Doc. Pre-Arribo Ref.:", acta["doc_referencia"]),
        (
            "Línea de Negocio:",
            acta.get("linea_negocio", "Agroalimentaria"),
            "Centro de Costo:",
            acta["centro_costo"],
        ),
    ]
    for k1, v1, k2, v2 in filas_id:
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(38, 6, _txt_pdf(k1), border=1)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(58, 6, _txt_pdf(v1), border=1)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(38, 6, _txt_pdf(k2), border=1)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(58, 6, _txt_pdf(v2), border=1, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(
        192,
        6.5,
        _txt_pdf("2. VERIFICACIÓN FÍSICA, PESAJE Y CONTROL DE CALIDAD"),
        border=1,
        fill=True,
        new_x="LMARGIN",
        new_y="NEXT",
    )

    filas_item = [
        ("SKU / Código:", acta["sku"], "Clasificación:", acta["tipo_item"]),
        ("Descripción:", acta["nombre"], "Lote / Serie:", acta["lote"]),
        (
            "Cantidad Recibida:",
            f"{acta['cantidad_base']:g} {acta['unidad_base']}",
            "Cantidad Esperada:",
            f"{acta['esperado_base']:g} {acta['unidad_base']}" if acta["esperado_base"] > 0 else "Ingreso Directo",
        ),
        (
            "Diferencia:",
            f"{acta['diferencia']:+g} {acta['unidad_base']}",
            "Saldo Disponible:",
            f"{acta['saldo_disponible']:g} {acta['unidad_base']}",
        ),
        ("Peso Bruto (kg):", f"{acta['peso_bruto']:g} kg", "Peso Neto (kg):", f"{acta['peso_neto']:g} kg"),
        (
            "Estado Empaque:",
            acta["estado_empaque"],
            "Conservación / Hum.:",
            acta.get("condicion_conservacion", "N/A"),
        ),
        ("Fecha Vencimiento:", acta["fecha_vencimiento"] or "No Aplica", "Regla Rotación:", acta["regla_salida"]),
        ("Estatus Calidad:", acta["estado_calidad"].upper(), "Ubicación Asignada:", acta["ubicacion"]),
    ]
    for k1, v1, k2, v2 in filas_item:
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(38, 6, _txt_pdf(k1), border=1)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(58, 6, _txt_pdf(v1), border=1)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(38, 6, _txt_pdf(k2), border=1)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(58, 6, _txt_pdf(v2), border=1, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)

    costo_total = round(float(acta["cantidad_base"]) * float(acta["costo_unitario"]), 2)
    total_con_flete = round(costo_total + float(acta["gasto_adicional"]), 2)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(
        192,
        6.5,
        _txt_pdf("3. VALORACIÓN DE ENTRADA (SOPORTE CONTABLE FINANZAS)"),
        border=1,
        fill=True,
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_font("Helvetica", "", 8.5)
    pdf.cell(
        192,
        6.5,
        _txt_pdf(
            f"Costo Unitario: ${acta['costo_unitario']:,.2f} / {acta['unidad_base']}   |   "
            f"Subtotal Mercancía: ${costo_total:,.2f}   |   "
            f"Flete / Gasto Adic.: ${acta['gasto_adicional']:,.2f}   |   "
            f"Total Causado: ${total_con_flete:,.2f}"
        ),
        border=1,
        new_x="LMARGIN",
        new_y="NEXT",
    )

    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(192, 6, _txt_pdf("Observaciones / Novedades de Recepción y Calidad:"), border="LTR", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8.5)
    obs_txt = acta["motivo_novedad"] or "Sin novedades reportadas durante descarga y verificación física."
    if acta.get("tiene_evidencia"):
        obs_txt += " [Evidencia fotográfica adjunta en sistema]."
    pdf.multi_cell(192, 5.5, _txt_pdf(obs_txt), border="LBR")

    pdf.ln(14)
    pdf.set_font("Helvetica", "", 8)
    anchos_firma = [64, 64, 64]
    etiquetas = [
        "Entregado por (Proveedor / Productor)",
        "Recibido y Pesado (Coord. Almacén)",
        "Certificación Calidad / Contraloría",
    ]
    for w in anchos_firma:
        pdf.cell(w - 4, 5, "_______________________________", align="C")
        pdf.cell(4, 5, "")
    pdf.ln(4.5)
    for w, et in zip(anchos_firma, etiquetas):
        pdf.cell(w - 4, 4.5, _txt_pdf(et), align="C")
        pdf.cell(4, 4.5, "")
    pdf.ln(4)
    for w in anchos_firma:
        pdf.cell(w - 4, 4, _txt_pdf("Nombre, C.I., Firma y Sello"), align="C")
        pdf.cell(4, 4, "")

    return bytes(pdf.output())


def generar_pdf_guia_despacho(guia: dict) -> bytes:
    """Genera una Guía de Despacho / Nota de Entrega oficial en PDF descargable."""
    pdf = DocumentoEPSDCPDF("GUÍA DE DESPACHO Y MOVILIZACIÓN DE MERCANCÍA", guia["guia_id"])
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_fill_color(235, 240, 235)
    pdf.cell(
        192,
        6.5,
        _txt_pdf("1. DATOS DE ORDEN DE SALIDA, DESTINO Y TRANSPORTE"),
        border=1,
        fill=True,
        new_x="LMARGIN",
        new_y="NEXT",
    )

    filas_guia = [
        ("Nro. Guía:", guia["guia_id"], "Fecha / Hora Emisión:", guia["fecha_hora"]),
        ("Tipo de Salida:", guia["tipo_salida"], "Estatus Despacho:", guia["estado_despacho"]),
        (
            "Destino / Cliente:",
            guia["destino_comunal_cliente"],
            "Transporte / Unidad:",
            guia["transporte"] or "Por asignar",
        ),
        ("SKU / Ítem:", f"{guia['sku']} - {guia['nombre']}", "Regla Rotación:", guia["regla_salida"]),
        (
            "Cantidad Total:",
            f"{guia['cantidad_solicitada']:g} {guia['unidad_base']}",
            "Doble Conteo Físico:",
            "VALIDADO OK" if guia.get("doble_conteo_validado") else "Pendiente",
        ),
        (
            "Costo Lote Salida:",
            f"${guia['costo_total_salida']:,.2f}",
            "Valor Ref. Colocación:",
            f"${guia['ingreso_estimado_venta']:,.2f}",
        ),
    ]
    for k1, v1, k2, v2 in filas_guia:
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(36, 6, _txt_pdf(k1), border=1)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(60, 6, _txt_pdf(v1), border=1)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(38, 6, _txt_pdf(k2), border=1)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(58, 6, _txt_pdf(v2), border=1, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(
        192,
        6.5,
        _txt_pdf(f"2. TRAZABILIDAD DE LOTES DESPACHADOS (PICKING {guia['regla_salida']})"),
        border=1,
        fill=True,
        new_x="LMARGIN",
        new_y="NEXT",
    )

    headers = ["Acta Origen", "Lote", "Ubicación", "Vencimiento", "Cant. Despachada", "Costo Unit. ($)"]
    widths = [34, 38, 32, 28, 32, 28]
    pdf.set_font("Helvetica", "B", 8)
    for h, w in zip(headers, widths):
        pdf.cell(w, 6, _txt_pdf(h), border=1, align="C")
    pdf.ln()

    pdf.set_font("Helvetica", "", 8)
    for c in guia.get("lotes_consumidos", []):
        vals = [
            c.get("acta_origen", ""),
            c.get("lote", ""),
            c.get("ubicacion", ""),
            c.get("fecha_vencimiento", "N/A"),
            f"{c.get('cantidad_despachada', 0):g} {guia['unidad_base']}",
            f"${float(c.get('costo_unitario', 0)):,.2f}",
        ]
        for v, w in zip(vals, widths):
            pdf.cell(w, 6, _txt_pdf(v), border=1, align="C")
        pdf.ln()

    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(192, 6, _txt_pdf("Observaciones / Factura / Referencia de Entrega:"), border="LTR", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8.5)
    pdf.multi_cell(
        192,
        5.5,
        _txt_pdf(guia["observacion"] or "Mercancía verificada y embalada conforme para su entrega certificada."),
        border="LBR",
    )

    pdf.ln(14)
    pdf.set_font("Helvetica", "", 8)
    anchos_firma = [64, 64, 64]
    etiquetas = [
        "Despachado por (Almacén EPSDC)",
        "Transportista / Conductor (Doble Conteo)",
        "Recibido Conforme (Cliente / Comuna)",
    ]
    for w in anchos_firma:
        pdf.cell(w - 4, 5, "_______________________________", align="C")
        pdf.cell(4, 5, "")
    pdf.ln(4.5)
    for w, et in zip(anchos_firma, etiquetas):
        pdf.cell(w - 4, 4.5, _txt_pdf(et), align="C")
        pdf.cell(4, 4.5, "")
    pdf.ln(4)
    for w in anchos_firma:
        pdf.cell(w - 4, 4, _txt_pdf("Nombre, C.I., Firma y Sello"), align="C")
        pdf.cell(4, 4, "")

    return bytes(pdf.output())


# ==============================================================================
# 3. CAPA DE PERSISTENCIA Y MIGRACIÓN SEGURA (SQLITE)
# ==============================================================================
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _asegurar_columnas(conn: sqlite3.Connection, tabla: str, columnas_def: dict[str, str]) -> None:
    """Agrega columnas nuevas a tablas SQLite existentes sin perder datos."""
    existentes = {row[1] for row in conn.execute(f"PRAGMA table_info({tabla})").fetchall()}
    for col_nombre, col_sql in columnas_def.items():
        if col_nombre not in existentes:
            conn.execute(f"ALTER TABLE {tabla} ADD COLUMN {col_nombre} {col_sql}")


def init_db() -> None:
    """Inicializa el esquema relacional de la EPSDC y migra columnas faltantes."""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS catalogo (
                sku TEXT PRIMARY KEY,
                nombre TEXT NOT NULL,
                tipo TEXT NOT NULL,
                linea_negocio TEXT NOT NULL DEFAULT 'Agroalimentaria',
                unidad_base TEXT NOT NULL,
                factor_conversion REAL NOT NULL,
                unidad_empaque TEXT NOT NULL,
                stock_minimo REAL NOT NULL,
                regla_salida TEXT NOT NULL,
                zona_sugerida TEXT NOT NULL,
                costo_referencia REAL NOT NULL,
                precio_venta_ref REAL NOT NULL DEFAULT 0.0
            );

            CREATE TABLE IF NOT EXISTS documentos_prearribo (
                doc_id TEXT PRIMARY KEY,
                tipo_doc TEXT NOT NULL DEFAULT 'Orden de Compra (OC)',
                sku TEXT NOT NULL,
                esperado_base REAL NOT NULL,
                origen_proveedor TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS actas (
                acta_id TEXT PRIMARY KEY,
                fecha_registro TEXT NOT NULL,
                tipo_ingreso TEXT NOT NULL,
                doc_referencia TEXT NOT NULL,
                sku TEXT NOT NULL,
                nombre TEXT NOT NULL,
                tipo_item TEXT NOT NULL,
                linea_negocio TEXT NOT NULL DEFAULT 'Agroalimentaria',
                unidad_base TEXT NOT NULL,
                cantidad_base REAL NOT NULL,
                saldo_disponible REAL NOT NULL,
                esperado_base REAL NOT NULL,
                diferencia REAL NOT NULL,
                lote TEXT NOT NULL,
                estado_empaque TEXT NOT NULL,
                condicion_conservacion TEXT NOT NULL DEFAULT 'N/A',
                fecha_vencimiento TEXT,
                peso_bruto REAL NOT NULL,
                peso_neto REAL NOT NULL,
                centro_costo TEXT NOT NULL,
                costo_unitario REAL NOT NULL,
                gasto_adicional REAL NOT NULL,
                regla_salida TEXT NOT NULL,
                estado_calidad TEXT NOT NULL,
                ubicacion TEXT NOT NULL,
                motivo_novedad TEXT NOT NULL,
                tiene_evidencia INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS despachos (
                guia_id TEXT PRIMARY KEY,
                fecha_hora TEXT NOT NULL,
                tipo_salida TEXT NOT NULL,
                sku TEXT NOT NULL,
                nombre TEXT NOT NULL,
                tipo_item TEXT NOT NULL,
                unidad_base TEXT NOT NULL,
                cantidad_solicitada REAL NOT NULL,
                regla_salida TEXT NOT NULL,
                destino_comunal_cliente TEXT NOT NULL,
                transporte TEXT NOT NULL,
                doble_conteo_validado INTEGER NOT NULL DEFAULT 1,
                estado_despacho TEXT NOT NULL,
                costo_total_salida REAL NOT NULL,
                ingreso_estimado_venta REAL NOT NULL DEFAULT 0.0,
                observacion TEXT NOT NULL,
                lotes_consumidos_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS pedidos_ventas (
                pedido_id TEXT PRIMARY KEY,
                fecha_registro TEXT NOT NULL,
                cliente_o_consejo TEXT NOT NULL,
                sku TEXT NOT NULL,
                nombre TEXT NOT NULL,
                cantidad REAL NOT NULL,
                unidad_base TEXT NOT NULL,
                monto_total REAL NOT NULL,
                estado_pedido TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS eventos_areas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha_hora TEXT NOT NULL,
                referencia TEXT NOT NULL,
                area TEXT NOT NULL,
                prioridad TEXT NOT NULL,
                mensaje TEXT NOT NULL
            );
            """
        )

        _asegurar_columnas(
            conn,
            "catalogo",
            {
                "linea_negocio": "TEXT NOT NULL DEFAULT 'Agroalimentaria'",
                "precio_venta_ref": "REAL NOT NULL DEFAULT 0.0",
            },
        )
        _asegurar_columnas(
            conn,
            "documentos_prearribo",
            {
                "tipo_doc": "TEXT NOT NULL DEFAULT 'Orden de Compra (OC)'",
            },
        )
        _asegurar_columnas(
            conn,
            "actas",
            {
                "linea_negocio": "TEXT NOT NULL DEFAULT 'Agroalimentaria'",
                "condicion_conservacion": "TEXT NOT NULL DEFAULT 'N/A'",
            },
        )
        _asegurar_columnas(
            conn,
            "despachos",
            {
                "doble_conteo_validado": "INTEGER NOT NULL DEFAULT 1",
                "ingreso_estimado_venta": "REAL NOT NULL DEFAULT 0.0",
            },
        )

        if conn.execute("SELECT COUNT(*) FROM catalogo").fetchone()[0] == 0:
            items_iniciales = [
                ("MP-CAFE-01", "Café Verde de Acopio Agrícola", "Materia Prima", "Agroalimentaria", "kg", 46.0, "Quintal", 500.0, "FIFO", "ZONA-MP-A1", 2.80, 0.0),
                ("MP-ARROZ-01", "Arroz Paddy de Producción Regional", "Materia Prima", "Agroalimentaria", "kg", 50.0, "Saco", 1000.0, "FEFO", "ZONA-MP-A2", 0.65, 0.0),
                ("PT-PTC-50", "Por Tu Café Molido Empaque 50g", "Producto Terminado", "Agroalimentaria", "und", 40.0, "Bulto", 400.0, "FEFO", "ZONA-PT-B1", 0.55, 0.85),
                ("PT-PTC-100", "Por Tu Café Molido Empaque 100g", "Producto Terminado", "Agroalimentaria", "und", 24.0, "Caja", 300.0, "FEFO", "ZONA-PT-B1", 1.00, 1.50),
                ("PT-PTC-200", "Por Tu Café Molido Empaque 200g", "Producto Terminado", "Agroalimentaria", "und", 12.0, "Caja", 240.0, "FEFO", "ZONA-PT-B2", 1.90, 2.85),
                ("INS-EMP-01", "Empaque Laminado / Etiqueta Por Tu Café", "Insumos", "Agroalimentaria", "rollo", 1.0, "Rollo", 30.0, "FIFO", "ZONA-INS-C1", 22.00, 0.0),
                ("MAT-FERR-01", "Herramienta Menor / Repuesto Agrícola", "Materiales", "Agrotécnica y Ferretera", "und", 1.0, "Unidad", 15.0, "FIFO", "ZONA-MAT-D1", 18.00, 0.0),
                ("SUM-BIO-01", "Bioinsumo / Limpieza y EPP Operativo", "Suministros", "Agrotécnica y Ferretera", "und", 12.0, "Bulto", 25.0, "FEFO", "ZONA-SUM-E1", 7.50, 0.0),
            ]
            conn.executemany(
                """
                INSERT INTO catalogo (
                    sku, nombre, tipo, linea_negocio, unidad_base, factor_conversion,
                    unidad_empaque, stock_minimo, regla_salida, zona_sugerida,
                    costo_referencia, precio_venta_ref
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                items_iniciales,
            )

        if conn.execute("SELECT COUNT(*) FROM documentos_prearribo").fetchone()[0] == 0:
            docs_iniciales = [
                ("OC-GMY-001", "Orden de Compra (OC)", "MP-CAFE-01", 920.0, "Pequeños Agricultores - Yaracuy / Lara"),
                ("OP-MAQ-004", "Orden de Maquila / Traslado", "PT-PTC-100", 720.0, "Torrefactora El Cafetal"),
                ("OC-GMY-009", "Orden de Compra (OC)", "INS-EMP-01", 40.0, "Proveedor de Empaques Nacional"),
                ("DEV-RUTA-02", "Nota de Devolución / Reingreso", "PT-PTC-100", 24.0, "Ruta Comercial San Felipe"),
            ]
            conn.executemany(
                "INSERT INTO documentos_prearribo (doc_id, tipo_doc, sku, esperado_base, origen_proveedor) VALUES (?, ?, ?, ?, ?)",
                docs_iniciales,
            )


def load_catalogo() -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM catalogo ORDER BY sku").fetchall()]


def load_prearribo() -> dict:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM documentos_prearribo ORDER BY doc_id").fetchall()
        return {r["doc_id"]: dict(r) for r in rows}


def load_actas() -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM actas ORDER BY fecha_registro DESC").fetchall()]


def load_despachos() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM despachos ORDER BY fecha_hora DESC").fetchall()
        res = []
        for r in rows:
            d = dict(r)
            d["lotes_consumidos"] = json.loads(d["lotes_consumidos_json"])
            res.append(d)
        return res


def load_pedidos() -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM pedidos_ventas ORDER BY fecha_registro DESC").fetchall()]


def load_eventos() -> list[dict]:
    with get_conn() as conn:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT fecha_hora, referencia, area, prioridad, mensaje FROM eventos_areas ORDER BY id DESC"
            ).fetchall()
        ]


def get_item(sku: str, catalogo: list[dict]) -> dict:
    for item in catalogo:
        if item["sku"] == sku:
            return item
    return catalogo[0]


# ==============================================================================
# 4. MOTOR DE EVENTOS TRANSVERSALES Y PICKING
# ==============================================================================
def registrar_evento(conn: sqlite3.Connection, area: str, referencia: str, mensaje: str, prioridad: str) -> None:
    conn.execute(
        """
        INSERT INTO eventos_areas (fecha_hora, referencia, area, prioridad, mensaje)
        VALUES (?, ?, ?, ?, ?)
        """,
        (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), referencia, area, prioridad, mensaje),
    )


def propagar_eventos_recepcion(conn: sqlite3.Connection, acta: dict) -> None:
    """Etapa 5 de Recepción: dispara eventos automáticos a Ventas, Despacho y Finanzas."""
    tipo = acta["tipo_item"]
    linea = acta.get("linea_negocio", "Agroalimentaria")
    estado = acta["estado_calidad"]
    cant_base = acta["cantidad_base"]
    costo_total = round(cant_base * acta["costo_unitario"], 2)

    if estado == "Aprobado" and tipo == "Producto Terminado":
        registrar_evento(
            conn,
            "Ventas",
            acta["acta_id"],
            f"STOCK VENDIBLE LIBERADO: +{cant_base:g} {acta['unidad_base']} de {acta['nombre']} "
            f"(Lote: {acta['lote']}) disponibles para comercialización y preventa.",
            "Alta",
        )
    elif estado != "Aprobado" and tipo == "Producto Terminado":
        registrar_evento(
            conn,
            "Ventas",
            acta["acta_id"],
            f"STOCK BLOQUEADO ({estado.upper()}): {cant_base:g} {acta['unidad_base']} de "
            f"{acta['nombre']} (Lote: {acta['lote']}) excluidos de stock vendible.",
            "Preventiva",
        )
    else:
        registrar_evento(
            conn,
            "Ventas",
            acta["acta_id"],
            f"ABASTECIMIENTO ({linea}): Ingreso de {tipo} ({acta['nombre']}) en estatus {estado}.",
            "Informativa",
        )

    if acta["tipo_ingreso"] == "Devolución / Reingreso de Ruta":
        registrar_evento(
            conn,
            "Despacho",
            acta["acta_id"],
            f"RETORNO DE RUTA ({estado}): {acta['doc_referencia']} | Lote {acta['lote']} -> "
            f"{'Apto para reventa/salida' if estado == 'Aprobado' else 'Retenido / No apto para reventa'}.",
            "Operativa",
        )
    else:
        registrar_evento(
            conn,
            "Despacho",
            acta["acta_id"],
            f"UBICACIÓN Y ROTACIÓN ({acta['regla_salida']}): +{cant_base:g} {acta['unidad_base']} "
            f"en {acta['ubicacion']} | Lote {acta['lote']} | Venc.: {acta['fecha_vencimiento'] or 'N/A'}.",
            "Operativa",
        )

    if tipo == "Suministros":
        imputacion = f"GASTO OPERATIVO / SUMINISTRO (Centro de Costo: {acta['centro_costo'] or 'Operaciones'})"
    elif tipo == "Materiales":
        imputacion = f"ACTIVO / HERRAMIENTA-MANTENIMIENTO (Centro de Costo: {acta['centro_costo'] or 'Planta'})"
    else:
        imputacion = f"INVENTARIO / ACOPIO-MAQUILA ({tipo} · {linea})"

    novedad_fin = (
        f" | Conciliar diferencia ({acta['diferencia']:+g} {acta['unidad_base']}) o liquidación/nota de crédito."
        if acta["diferencia"] != 0 or estado != "Aprobado"
        else ""
    )
    registrar_evento(
        conn,
        "Finanzas",
        acta["acta_id"],
        f"{imputacion} | Doc {acta['doc_referencia']} | Costo entrada: ${costo_total:,.2f} "
        f"(Flete/Adic.: ${acta['gasto_adicional']:,.2f}){novedad_fin}",
        "Contable" if estado == "Aprobado" else "Revisión",
    )


def obtener_lotes_disponibles(sku: str, regla: str) -> list[dict]:
    """Devuelve lotes aprobados con saldo > 0 ordenados según regla FEFO/FIFO/LIFO."""
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM actas
            WHERE sku = ? AND estado_calidad = 'Aprobado' AND saldo_disponible > 0
            """,
            (sku,),
        ).fetchall()
    candidatos = [dict(r) for r in rows]

    if regla == "FEFO":
        candidatos.sort(
            key=lambda x: (
                x["fecha_vencimiento"] is None,
                x["fecha_vencimiento"] or "9999-12-31",
                x["fecha_registro"],
            )
        )
    elif regla == "LIFO":
        candidatos.sort(key=lambda x: x["fecha_registro"], reverse=True)
    else:
        candidatos.sort(key=lambda x: x["fecha_registro"])
    return candidatos


def ejecutar_picking_y_despacho(
    sku: str,
    catalogo: list[dict],
    cantidad_requerida: float,
    tipo_salida: str,
    destino_comunal_cliente: str,
    transporte: str,
    doble_conteo_validado: bool,
    estado_despacho: str,
    observacion: str,
) -> tuple[bool, str]:
    """Descuenta saldo aprobado según regla FEFO/FIFO/LIFO en SQLite y propaga eventos."""
    item = get_item(sku, catalogo)
    regla = item["regla_salida"]
    lotes = obtener_lotes_disponibles(sku, regla)
    stock_total_aprobado = sum(l["saldo_disponible"] for l in lotes)

    if not doble_conteo_validado:
        return False, "Candado de control: confirme el doble conteo entre almacenista y conductor/receptor."
    if cantidad_requerida <= 0:
        return False, "La cantidad a despachar debe ser mayor a cero."
    if cantidad_requerida > stock_total_aprobado:
        return (
            False,
            f"Stock aprobado insuficiente para {sku}. Disponible: {stock_total_aprobado:g} {item['unidad_base']}, "
            f"solicitado: {cantidad_requerida:g} {item['unidad_base']}.",
        )

    restante = round(cantidad_requerida, 4)
    consumos = []
    costo_salida = 0.0

    with get_conn() as conn:
        for lote_acta in lotes:
            if restante <= 0:
                break
            tomar = min(lote_acta["saldo_disponible"], restante)
            nuevo_saldo = round(lote_acta["saldo_disponible"] - tomar, 4)
            restante = round(restante - tomar, 4)
            costo_lote = round(tomar * lote_acta["costo_unitario"], 2)
            costo_salida = round(costo_salida + costo_lote, 2)

            conn.execute(
                "UPDATE actas SET saldo_disponible = ? WHERE acta_id = ?",
                (nuevo_saldo, lote_acta["acta_id"]),
            )
            consumos.append(
                {
                    "acta_origen": lote_acta["acta_id"],
                    "lote": lote_acta["lote"],
                    "ubicacion": lote_acta["ubicacion"],
                    "fecha_vencimiento": lote_acta["fecha_vencimiento"] or "N/A",
                    "cantidad_despachada": tomar,
                    "costo_unitario": lote_acta["costo_unitario"],
                }
            )

        guia_id = f"DESP-{datetime.now().strftime('%Y%m%d')}-{str(uuid.uuid4())[:4].upper()}"
        fecha_hora = datetime.now().strftime("%Y-%m-%d %H:%M")
        destino_limpio = destino_comunal_cliente.strip() or "Consejo Comunal / Cliente"
        transporte_limpio = transporte.strip()
        ingreso_venta = round(cantidad_requerida * float(item.get("precio_venta_ref", 0.0)), 2)

        conn.execute(
            """
            INSERT INTO despachos (
                guia_id, fecha_hora, tipo_salida, sku, nombre, tipo_item, unidad_base,
                cantidad_solicitada, regla_salida, destino_comunal_cliente, transporte,
                doble_conteo_validado, estado_despacho, costo_total_salida,
                ingreso_estimado_venta, observacion, lotes_consumidos_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                guia_id,
                fecha_hora,
                tipo_salida,
                sku,
                item["nombre"],
                item["tipo"],
                item["unidad_base"],
                cantidad_requerida,
                regla,
                destino_limpio,
                transporte_limpio,
                1 if doble_conteo_validado else 0,
                estado_despacho,
                costo_salida,
                ingreso_venta,
                observacion.strip(),
                json.dumps(consumos, ensure_ascii=False),
            ),
        )

        detalle_lotes = ", ".join(
            [f"{c['lote']} ({c['cantidad_despachada']:g} {item['unidad_base']} @ {c['ubicacion']})" for c in consumos]
        )
        registrar_evento(
            conn,
            "Ventas",
            guia_id,
            f"DESPACHO EJECUTADO ({destino_limpio}): -{cantidad_requerida:g} {item['unidad_base']} "
            f"de {sku} - {item['nombre']} | Valor ref.: ${ingreso_venta:,.2f} [{estado_despacho}].",
            "Alta",
        )
        registrar_evento(
            conn,
            "Finanzas",
            guia_id,
            f"COSTO DE SALIDA ({tipo_salida}): -{cantidad_requerida:g} {item['unidad_base']} "
            f"de {sku} | Costo lote: ${costo_salida:,.2f} | Destino: {destino_limpio}.",
            "Contable",
        )
        registrar_evento(
            conn,
            "Despacho",
            guia_id,
            f"PICKING {regla} + DOBLE CONTEO OK: {detalle_lotes} | Transporte: {transporte_limpio or 'Por asignar'}.",
            "Operativa",
        )

    return True, f"Guía **{guia_id}** emitida y saldo descontado bajo regla **{regla}**."


def construir_dataframe_stock(actas: list[dict]) -> pd.DataFrame:
    if not actas:
        return pd.DataFrame(
            columns=[
                "Acta",
                "SKU",
                "Producto / Ítem",
                "Tipo",
                "Línea",
                "Lote",
                "Vencimiento",
                "Ubicación",
                "Regla Salida",
                "Estado Calidad",
                "Recibido Inicial",
                "Disponible Actual",
                "Cuarentena",
                "Rechazado",
                "Unidad",
                "Valor Saldo ($)",
            ]
        )

    filas = []
    for a in actas:
        disp = a["saldo_disponible"] if a["estado_calidad"] == "Aprobado" else 0.0
        cuar = a["saldo_disponible"] if a["estado_calidad"] == "Cuarentena / Observado" else 0.0
        rech = a["saldo_disponible"] if a["estado_calidad"] == "Rechazado" else 0.0
        filas.append(
            {
                "Acta": a["acta_id"],
                "SKU": a["sku"],
                "Producto / Ítem": a["nombre"],
                "Tipo": a["tipo_item"],
                "Línea": a.get("linea_negocio", "Agroalimentaria"),
                "Lote": a["lote"],
                "Vencimiento": a["fecha_vencimiento"] or "N/A",
                "Ubicación": a["ubicacion"],
                "Regla Salida": a["regla_salida"],
                "Estado Calidad": a["estado_calidad"],
                "Recibido Inicial": a["cantidad_base"],
                "Disponible Actual": disp,
                "Cuarentena": cuar,
                "Rechazado": rech,
                "Unidad": a["unidad_base"],
                "Valor Saldo ($)": round(disp * a["costo_unitario"], 2),
            }
        )
    return pd.DataFrame(filas)


def generar_excel_consolidado(
    df_stock: pd.DataFrame,
    actas: list[dict],
    despachos: list[dict],
    pedidos: list[dict],
    eventos: list[dict],
) -> bytes:
    buffer = BytesIO()
    df_actas = pd.DataFrame(actas) if actas else pd.DataFrame([{"info": "Sin actas registradas"}])
    df_desp = (
        pd.DataFrame([{k: v for k, v in d.items() if k != "lotes_consumidos"} for d in despachos])
        if despachos
        else pd.DataFrame([{"info": "Sin despachos registrados"}])
    )
    df_ped = pd.DataFrame(pedidos) if pedidos else pd.DataFrame([{"info": "Sin pedidos registrados"}])
    df_ev = pd.DataFrame(eventos) if eventos else pd.DataFrame([{"info": "Sin eventos registrados"}])

    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df_stock.to_excel(writer, sheet_name="Inventario_Actual", index=False)
        df_actas.to_excel(writer, sheet_name="Actas_Recepcion", index=False)
        df_desp.to_excel(writer, sheet_name="Guias_Despacho", index=False)
        df_ped.to_excel(writer, sheet_name="Pedidos_Ventas", index=False)
        df_ev.to_excel(writer, sheet_name="Eventos_Areas", index=False)

    return buffer.getvalue()


# ==============================================================================
# 5. ENCABEZADO INSTITUCIONAL, LOGOS Y NAVEGACIÓN PRINCIPAL
# ==============================================================================
init_db()
catalogo = load_catalogo()
docs_prearribo = load_prearribo()
actas = load_actas()
despachos = load_despachos()
pedidos = load_pedidos()
eventos = load_eventos()

col_enc_txt, col_enc_logos = st.columns([3.1, 1.4], vertical_alignment="center")
with col_enc_txt:
    st.title(f"🏔️ {ENTIDAD_NOMBRE}")
    st.caption(ENTIDAD_SUBTITULO)
with col_enc_logos:
    renderizar_logos_aliados(ancho=115, en_barra_lateral=False)

with st.sidebar:
    renderizar_logos_aliados(ancho=105, en_barra_lateral=True)
    st.divider()
    st.header("Unidades y Módulos")
    modulo = st.radio(
        "Seleccione un módulo:",
        [
            "1. Almacén: Recepción Rápida (5 Etapas)",
            "2. Almacén: Calidad y Novedades",
            "3. Almacén y Despacho (Picking / Salidas)",
            "4. Almacén: Disponibilidad, Actas y Trazabilidad",
            "5. Unidad de Ventas y Colocación",
            "6. Unidad de Finanzas y Control",
            "7. Catálogo Maestro y Pre-Arribo",
        ],
    )
    st.divider()
    st.markdown("**Control Operativo (SQLite)**")
    st.write(f"• Actas de recepción: **{len(actas)}**")
    st.write(f"• Guías de despacho: **{len(despachos)}**")
    st.write(f"• Pedidos de venta: **{len(pedidos)}**")
    st.write(f"• Eventos a áreas: **{len(eventos)}**")

    df_stock_global = construir_dataframe_stock(actas)
    excel_bytes = generar_excel_consolidado(df_stock_global, actas, despachos, pedidos, eventos)
    st.download_button(
        label="📥 Exportar Consolidado (.xlsx)",
        data=excel_bytes,
        file_name=f"guerreros_montana_epsdc_{date.today().strftime('%Y%m%d')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )


# ==============================================================================
# MÓDULO 1: RECEPCIÓN RÁPIDA (ETAPAS 1 A 5 + DESCARGA DE ACTA PDF)
# ==============================================================================
if modulo == "1. Almacén: Recepción Rápida (5 Etapas)":
    st.subheader("Módulo 1 — Recepción Rápida (Etapas 1 a 5)")

    col_pre1, col_pre2, col_pre3 = st.columns([1.2, 1.3, 1.5])
    with col_pre1:
        tipo_ingreso = st.selectbox("Etapa 1 · Tipo de Ingreso", TIPOS_INGRESO)
    with col_pre2:
        docs_disponibles = ["SIN PRE-ARRIBO / MANUAL"] + list(docs_prearribo.keys())
        doc_sel = st.selectbox("Pre-Arribo: OC / Maquila / Devolución", docs_disponibles)

    doc_info = docs_prearribo.get(doc_sel)
    sku_defecto = doc_info["sku"] if doc_info else catalogo[0]["sku"]
    skus_lista = [c["sku"] for c in catalogo]

    with col_pre3:
        sku_sel = st.selectbox(
            "Ítem / SKU a Recibir",
            skus_lista,
            index=skus_lista.index(sku_defecto) if sku_defecto in skus_lista else 0,
            format_func=lambda s: f"{s} — {get_item(s, catalogo)['nombre']} ({get_item(s, catalogo)['tipo']})",
        )

    item = get_item(sku_sel, catalogo)
    tipo_item = item["tipo"]
    linea_negocio = item.get("linea_negocio", "Agroalimentaria")
    esperado_base = float(doc_info["esperado_base"]) if doc_info else 0.0

    st.info(
        f"**Clasificación Unificada — {tipo_item}** (*Línea: {linea_negocio}*): "
        f"Unidad base: **{item['unidad_base']}** | Empaque: **{item['unidad_empaque']}** "
        f"({item['factor_conversion']:g} {item['unidad_base']}/{item['unidad_empaque']}) | "
        f"Rotación: **{item['regla_salida']}** | Zona sugerida: **{item['zona_sugerida']}**"
    )

    with st.form("form_recepcion_rapida"):
        st.markdown("#### Etapa 2: Descarga, Verificación Física y Datos Adaptados por Tipo de Ítem")
        c1, c2, c3, c4 = st.columns(4)

        with c1:
            cant_empaque = st.number_input(
                f"Cantidad en {item['unidad_empaque']}(s)",
                min_value=0.0,
                step=1.0,
                value=1.0,
            )
            cant_suelta = st.number_input(
                f"Unidades/Fracción adicional ({item['unidad_base']})",
                min_value=0.0,
                step=1.0,
                value=0.0,
            )
            cantidad_base = round(cant_empaque * item["factor_conversion"] + cant_suelta, 4)
            st.metric("Total Calculado", f"{cantidad_base:g} {item['unidad_base']}")

        with c2:
            lote = st.text_input(
                "Lote / Serie / Remisión *",
                value=f"LOT-{date.today().strftime('%Y%m%d')}-{sku_sel}",
            )
            estado_empaque = st.selectbox(
                "Estado de Empaque / Seguridad",
                ["Íntegro / Conforme", "Húmedo / Golpeado", "Sello Alterado", "Derrame / Avería"],
            )
            condicion_conservacion = st.text_input(
                "Humedad / Temp. / Serie / Estado",
                placeholder="Ej. Humedad 11.5% / 20°C / Nuevo",
            )

        with c3:
            aplica_venc = tipo_item in ["Materia Prima", "Producto Terminado", "Insumos"]
            fecha_venc = st.date_input(
                "Fecha de Vencimiento",
                value=date.today(),
                disabled=not aplica_venc,
            )
            peso_bruto = st.number_input("Peso Bruto (kg)", min_value=0.0, step=0.5, value=0.0)
            peso_neto = st.number_input("Peso Neto (kg)", min_value=0.0, step=0.5, value=0.0)

        with c4:
            centro_costo = st.text_input(
                "Centro de Costo / Destino Operativo",
                value="Producción / Maquila"
                if tipo_item in ["Materia Prima", "Insumos"]
                else "Comercialización / Ventas"
                if tipo_item == "Producto Terminado"
                else "Mantenimiento / Consumo Interno",
            )
            costo_unitario = st.number_input(
                f"Costo Unitario Ref. ($/{item['unidad_base']})",
                min_value=0.0,
                step=0.05,
                value=float(item["costo_referencia"]),
            )
            gasto_adicional = st.number_input("Flete / Gasto Asociado ($)", min_value=0.0, step=1.0, value=0.0)

        diferencia = round(cantidad_base - esperado_base, 4) if esperado_base > 0 else 0.0
        if esperado_base > 0:
            if diferencia == 0:
                st.success(f"Cruce OK: Cantidad recibida coincide con lo esperado ({esperado_base:g} {item['unidad_base']}).")
            else:
                st.warning(
                    f"ALERTA DE DISCREPANCIA: Esperado {esperado_base:g} {item['unidad_base']} vs. "
                    f"Recibido {cantidad_base:g} {item['unidad_base']} (Diferencia: {diferencia:+g} {item['unidad_base']})."
                )

        st.markdown("#### Etapas 3 y 4: Control de Calidad, Registro de Acta y Ubicación")
        q1, q2, q3, q4 = st.columns(4)
        with q1:
            estado_calidad = st.selectbox("Etapa 3 · Estatus de Calidad *", ESTADOS_CALIDAD)
        with q2:
            ubicacion = st.text_input("Etapa 4 · Ubicación (Zona-Rack-Estante)", value=item["zona_sugerida"])
        with q3:
            motivo_novedad = st.text_input("Observación / Motivo de Novedad", placeholder="Faltante, humedad, avería...")
        with q4:
            evidencia_foto = st.file_uploader("Evidencia Fotográfica (opcional)", type=["png", "jpg", "jpeg", "webp"])

        guardar = st.form_submit_button(
            "✅ Emitir Acta (Etapa 4) y Propagar a Ventas, Despacho y Finanzas (Etapa 5)",
            type="primary",
            use_container_width=True,
        )

        if guardar:
            if cantidad_base <= 0 or not lote.strip() or not ubicacion.strip():
                st.error("Complete cantidad mayor a 0, lote y ubicación asignada.")
            else:
                acta_id = f"ACTA-{datetime.now().strftime('%Y%m%d')}-{str(uuid.uuid4())[:4].upper()}"
                nueva_acta = {
                    "acta_id": acta_id,
                    "fecha_registro": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "tipo_ingreso": tipo_ingreso,
                    "doc_referencia": doc_sel,
                    "sku": sku_sel,
                    "nombre": item["nombre"],
                    "tipo_item": tipo_item,
                    "linea_negocio": linea_negocio,
                    "unidad_base": item["unidad_base"],
                    "cantidad_base": cantidad_base,
                    "saldo_disponible": cantidad_base,
                    "esperado_base": esperado_base,
                    "diferencia": diferencia,
                    "lote": lote.strip(),
                    "estado_empaque": estado_empaque,
                    "condicion_conservacion": condicion_conservacion.strip() or "N/A",
                    "fecha_vencimiento": str(fecha_venc) if aplica_venc else None,
                    "peso_bruto": peso_bruto,
                    "peso_neto": peso_neto,
                    "centro_costo": centro_costo.strip(),
                    "costo_unitario": costo_unitario,
                    "gasto_adicional": gasto_adicional,
                    "regla_salida": item["regla_salida"],
                    "estado_calidad": estado_calidad,
                    "ubicacion": ubicacion.strip().upper(),
                    "motivo_novedad": motivo_novedad.strip(),
                    "tiene_evidencia": 1 if evidencia_foto is not None else 0,
                }
                with get_conn() as conn:
                    conn.execute(
                        """
                        INSERT INTO actas (
                            acta_id, fecha_registro, tipo_ingreso, doc_referencia, sku, nombre,
                            tipo_item, linea_negocio, unidad_base, cantidad_base, saldo_disponible,
                            esperado_base, diferencia, lote, estado_empaque, condicion_conservacion,
                            fecha_vencimiento, peso_bruto, peso_neto, centro_costo, costo_unitario,
                            gasto_adicional, regla_salida, estado_calidad, ubicacion, motivo_novedad,
                            tiene_evidencia
                        ) VALUES (
                            :acta_id, :fecha_registro, :tipo_ingreso, :doc_referencia, :sku, :nombre,
                            :tipo_item, :linea_negocio, :unidad_base, :cantidad_base, :saldo_disponible,
                            :esperado_base, :diferencia, :lote, :estado_empaque, :condicion_conservacion,
                            :fecha_vencimiento, :peso_bruto, :peso_neto, :centro_costo, :costo_unitario,
                            :gasto_adicional, :regla_salida, :estado_calidad, :ubicacion, :motivo_novedad,
                            :tiene_evidencia
                        )
                        """,
                        nueva_acta,
                    )
                    propagar_eventos_recepcion(conn, nueva_acta)
                st.session_state["ultimo_acta_pdf"] = nueva_acta
                st.rerun()

    if "ultimo_acta_pdf" in st.session_state:
        acta_reciente = st.session_state["ultimo_acta_pdf"]
        st.success(f"Acta **{acta_reciente['acta_id']}** emitida y propagada correctamente.")
        st.download_button(
            label=f"🖨️ Descargar Acta de Recepción en PDF ({acta_reciente['acta_id']}.pdf)",
            data=generar_pdf_acta_recepcion(acta_reciente),
            file_name=f"{acta_reciente['acta_id']}.pdf",
            mime="application/pdf",
            type="primary",
        )


# ==============================================================================
# MÓDULO 2: CALIDAD Y NOVEDADES (INSPECTOR / SUPERVISOR)
# ==============================================================================
elif modulo == "2. Almacén: Calidad y Novedades":
    st.subheader("Módulo 2 — Calidad, Cuarentena y Novedades")

    actas_novedad = [
        a for a in actas
        if a["estado_calidad"] != "Aprobado"
        or a["diferencia"] != 0
        or a["estado_empaque"] != "Íntegro / Conforme"
    ]

    if not actas_novedad:
        st.info("No hay lotes en cuarentena, rechazados ni discrepancias pendientes.")
    else:
        for a in actas_novedad:
            with st.expander(
                f"{a['acta_id']} | {a['sku']} - {a['nombre']} | Lote: {a['lote']} | "
                f"Calidad: {a['estado_calidad']} | Saldo: {a['saldo_disponible']:g} {a['unidad_base']}"
            ):
                c1, c2 = st.columns(2)
                with c1:
                    st.write(f"**Tipo:** {a['tipo_item']} | **Ingreso:** {a['tipo_ingreso']}")
                    st.write(f"**Cantidad recibida:** {a['cantidad_base']:g} {a['unidad_base']}")
                    st.write(f"**Empaque:** {a['estado_empaque']} | **Ubicación:** {a['ubicacion']}")
                    st.write(f"**Observación:** {a['motivo_novedad'] or 'Sin detalle'}")
                    st.download_button(
                        label=f"📄 Descargar Acta PDF ({a['acta_id']})",
                        data=generar_pdf_acta_recepcion(a),
                        file_name=f"{a['acta_id']}.pdf",
                        mime="application/pdf",
                        key=f"pdf_nov_{a['acta_id']}",
                    )
                with c2:
                    nuevo_estado = st.selectbox(
                        "Actualizar dictamen de calidad",
                        ESTADOS_CALIDAD,
                        index=ESTADOS_CALIDAD.index(a["estado_calidad"]),
                        key=f"cal_{a['acta_id']}",
                    )
                    dictamen_nota = st.text_input(
                        "Resolución / Motivo de liberación o devolución",
                        value=a["motivo_novedad"],
                        key=f"nota_{a['acta_id']}",
                    )
                    if st.button("Aplicar Dictamen", key=f"btn_{a['acta_id']}"):
                        with get_conn() as conn:
                            conn.execute(
                                "UPDATE actas SET estado_calidad = ?, motivo_novedad = ? WHERE acta_id = ?",
                                (nuevo_estado, dictamen_nota, a["acta_id"]),
                            )
                            acta_act = dict(a)
                            acta_act["estado_calidad"] = nuevo_estado
                            acta_act["motivo_novedad"] = dictamen_nota
                            propagar_eventos_recepcion(conn, acta_act)
                        st.success(f"Dictamen aplicado en {a['acta_id']}: {nuevo_estado}.")
                        st.rerun()


# ==============================================================================
# MÓDULO 3: ALMACÉN Y DESPACHO (PICKING / SALIDAS / DESCARGA GUÍA PDF)
# ==============================================================================
elif modulo == "3. Almacén y Despacho (Picking / Salidas)":
    st.subheader("Módulo 3 — Almacén y Despacho (Picking FEFO/FIFO/LIFO y Guías PDF)")

    skus_lista = [c["sku"] for c in catalogo]
    sku_desp = st.selectbox(
        "Seleccione el Ítem / SKU para Picking o Salida",
        skus_lista,
        format_func=lambda s: f"{s} — {get_item(s, catalogo)['nombre']} (Regla: {get_item(s, catalogo)['regla_salida']})",
    )
    item_d = get_item(sku_desp, catalogo)
    lotes_disp = obtener_lotes_disponibles(sku_desp, item_d["regla_salida"])
    total_disp = sum(l["saldo_disponible"] for l in lotes_disp)

    m1, m2, m3 = st.columns(3)
    m1.metric("Stock Aprobado Disponible", f"{total_disp:g} {item_d['unidad_base']}")
    m2.metric("Regla de Salida Activa", item_d["regla_salida"])
    m3.metric("Stock Mínimo / Reorden", f"{item_d['stock_minimo']:g} {item_d['unidad_base']}")

    if lotes_disp:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Acta": l["acta_id"],
                        "Lote": l["lote"],
                        "Ubicación": l["ubicacion"],
                        "Vencimiento": l["fecha_vencimiento"] or "N/A",
                        "Disponible": l["saldo_disponible"],
                        "Unidad": l["unidad_base"],
                        "Costo Unit. ($)": l["costo_unitario"],
                    }
                    for l in lotes_disp
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.warning("No hay saldo aprobado disponible para este SKU.")

    with st.form("form_despacho"):
        d1, d2, d3 = st.columns(3)
        with d1:
            tipo_salida = st.selectbox(
                "Tipo de Salida",
                [
                    "Despacho a Cliente / Consejo Comunal",
                    "Entrega a Producción / Maquila",
                    "Entrega a Mantenimiento / Área Interna",
                    "Devolución / Rechazo a Proveedor",
                ],
            )
            cant_despachar = st.number_input(
                f"Cantidad a Despachar ({item_d['unidad_base']})",
                min_value=0.0,
                step=1.0,
                value=1.0,
            )
        with d2:
            destino_comunal = st.text_input(
                "Destino / Cliente / Consejo Comunal *",
                placeholder="Ej. Consejo Comunal Montaña Alta / Punto San Felipe",
            )
            transporte = st.text_input("Unidad / Vehículo / Conductor", placeholder="Ej. Unidad Comunal 02")
        with d3:
            estado_despacho = st.selectbox("Estatus de Despacho", ESTADOS_DESPACHO)
            obs_despacho = st.text_input("Observación / Guía / Referencia")

        doble_conteo = st.checkbox(
            "Candado de Control: Confirmo doble conteo físico entre almacenista y conductor/receptor."
        )

        if st.form_submit_button("🚚 Confirmar Picking y Emitir Guía", type="primary", use_container_width=True):
            ok, msg = ejecutar_picking_y_despacho(
                sku=sku_desp,
                catalogo=catalogo,
                cantidad_requerida=cant_despachar,
                tipo_salida=tipo_salida,
                destino_comunal_cliente=destino_comunal,
                transporte=transporte,
                doble_conteo_validado=doble_conteo,
                estado_despacho=estado_despacho,
                observacion=obs_despacho,
            )
            if ok:
                st.session_state["ultima_guia_msg"] = msg
                st.rerun()
            else:
                st.error(msg)

    if "ultima_guia_msg" in st.session_state and despachos:
        st.success(st.session_state["ultima_guia_msg"])
        guia_reciente = despachos[0]
        st.download_button(
            label=f"🖨️ Descargar Guía de Despacho en PDF ({guia_reciente['guia_id']}.pdf)",
            data=generar_pdf_guia_despacho(guia_reciente),
            file_name=f"{guia_reciente['guia_id']}.pdf",
            mime="application/pdf",
            type="primary",
        )

    st.divider()
    st.markdown("#### Historial y Descarga de Guías de Despacho (PDF)")
    if not despachos:
        st.caption("Aún no se han emitido guías de despacho.")
    else:
        for g in despachos:
            with st.expander(
                f"{g['guia_id']} | {g['fecha_hora']} | {g['sku']} - {g['nombre']} | "
                f"-{g['cantidad_solicitada']:g} {g['unidad_base']} | {g['estado_despacho']}"
            ):
                col_g1, col_g2 = st.columns([3, 1])
                with col_g1:
                    st.write(f"**Destino:** {g['destino_comunal_cliente']} | **Tipo:** {g['tipo_salida']}")
                    st.write(f"**Transporte:** {g['transporte'] or 'N/A'} | **Costo salida:** ${g['costo_total_salida']:,.2f}")
                with col_g2:
                    st.download_button(
                        label="🖨️ Descargar Guía PDF",
                        data=generar_pdf_guia_despacho(g),
                        file_name=f"{g['guia_id']}.pdf",
                        mime="application/pdf",
                        key=f"pdf_guia_{g['guia_id']}",
                        use_container_width=True,
                    )
                st.dataframe(pd.DataFrame(g["lotes_consumidos"]), use_container_width=True, hide_index=True)


# ==============================================================================
# MÓDULO 4: DISPONIBILIDAD, REIMPRESIÓN DE ACTAS PDF Y TRAZABILIDAD
# ==============================================================================
elif modulo == "4. Almacén: Disponibilidad, Actas y Trazabilidad":
    st.subheader("Módulo 4 — Disponibilidad, Centro de Impresión de Actas PDF y Trazabilidad")

    f1, f2, f3 = st.columns(3)
    with f1:
        filtro_tipo = st.multiselect("Filtrar por Tipo de Ítem", TIPOS_ITEM)
    with f2:
        filtro_estado = st.multiselect("Filtrar por Estado de Calidad", ESTADOS_CALIDAD)
    with f3:
        busqueda = st.text_input("Buscar por SKU, nombre, lote o ubicación").strip().lower()

    df_view = df_stock_global.copy()
    if filtro_tipo:
        df_view = df_view[df_view["Tipo"].isin(filtro_tipo)]
    if filtro_estado:
        df_view = df_view[df_view["Estado Calidad"].isin(filtro_estado)]
    if busqueda and not df_view.empty:
        mask = df_view.apply(
            lambda r: busqueda in str(r["SKU"]).lower()
            or busqueda in str(r["Producto / Ítem"]).lower()
            or busqueda in str(r["Lote"]).lower()
            or busqueda in str(r["Ubicación"]).lower(),
            axis=1,
        )
        df_view = df_view[mask]

    st.dataframe(df_view, use_container_width=True, hide_index=True)
    if not df_view.empty:
        st.download_button(
            "📄 Descargar Inventario Filtrado (.csv)",
            data=df_view.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"stock_almacen_{date.today().strftime('%Y%m%d')}.csv",
            mime="text/csv",
        )

    st.divider()
    st.markdown("### Centro de Descarga / Reimpresión de Actas de Recepción (PDF)")
    if not actas:
        st.caption("No hay actas registradas aún.")
    else:
        mapa_actas = {
            f"{a['acta_id']} | {a['fecha_registro'][:10]} | {a['sku']} - {a['nombre']} (Lote: {a['lote']}) [{a['estado_calidad']}]": a
            for a in actas
        }
        sel_acta_lbl = st.selectbox("Seleccione un Acta de Recepción para descargar en PDF:", list(mapa_actas.keys()))
        acta_seleccionada = mapa_actas[sel_acta_lbl]
        st.download_button(
            label=f"🖨️ Descargar Acta Oficial en PDF ({acta_seleccionada['acta_id']}.pdf)",
            data=generar_pdf_acta_recepcion(acta_seleccionada),
            file_name=f"{acta_seleccionada['acta_id']}.pdf",
            mime="application/pdf",
            type="primary",
        )

    st.divider()
    st.markdown("### Propagación Automática hacia Ventas, Despacho y Finanzas")
    tab_v, tab_d, tab_f = st.tabs(["📈 Ventas", "🚚 Despacho", "💼 Finanzas"])
    for tab, nombre_area in [(tab_v, "Ventas"), (tab_d, "Despacho"), (tab_f, "Finanzas")]:
        with tab:
            ev_area = [e for e in eventos if e["area"] == nombre_area]
            if not ev_area:
                st.caption(f"Sin eventos para {nombre_area}.")
            else:
                st.dataframe(pd.DataFrame(ev_area), use_container_width=True, hide_index=True)


# ==============================================================================
# MÓDULO 5: UNIDAD DE VENTAS Y COLOCACIÓN
# ==============================================================================
elif modulo == "5. Unidad de Ventas y Colocación":
    st.subheader("Unidad de Ventas — Stock Vendible y Pedidos")

    df_pt = df_stock_global[
        (df_stock_global["Tipo"] == "Producto Terminado") & (df_stock_global["Disponible Actual"] > 0)
    ]
    st.markdown("#### Producto Terminado Aprobado y Disponible para Venta")
    if df_pt.empty:
        st.info("No hay producto terminado aprobado disponible en este momento.")
    else:
        st.dataframe(df_pt, use_container_width=True, hide_index=True)

    pts_lista = [c["sku"] for c in catalogo if c["tipo"] == "Producto Terminado"]
    if pts_lista:
        with st.form("form_pedido_venta"):
            st.markdown("#### Registrar Pedido / Asignación Comunal")
            p1, p2, p3, p4 = st.columns(4)
            with p1:
                p_cliente = st.text_input("Cliente / Consejo Comunal / Punto *", placeholder="Ej. Clap / Consejo Comunal")
            with p2:
                p_sku = st.selectbox(
                    "Producto Terminado",
                    pts_lista,
                    format_func=lambda s: f"{s} — {get_item(s, catalogo)['nombre']}",
                )
            with p3:
                p_cant = st.number_input("Cantidad", min_value=0.1, step=1.0, value=24.0)
            with p4:
                item_p = get_item(p_sku, catalogo)
                monto_p = round(p_cant * float(item_p.get("precio_venta_ref", 0.0)), 2)
                st.metric("Monto Referencial ($)", f"${monto_p:,.2f}")

            if st.form_submit_button("Registrar Pedido de Venta"):
                if not p_cliente.strip():
                    st.error("Indique el cliente o consejo comunal.")
                else:
                    pedido_id = f"PED-{datetime.now().strftime('%Y%m%d')}-{str(uuid.uuid4())[:4].upper()}"
                    with get_conn() as conn:
                        conn.execute(
                            """
                            INSERT INTO pedidos_ventas (
                                pedido_id, fecha_registro, cliente_o_consejo, sku, nombre,
                                cantidad, unidad_base, monto_total, estado_pedido
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                pedido_id,
                                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                p_cliente.strip(),
                                p_sku,
                                item_p["nombre"],
                                p_cant,
                                item_p["unidad_base"],
                                monto_p,
                                "Registrado / Pendiente Despacho",
                            ),
                        )
                        registrar_evento(
                            conn,
                            "Despacho",
                            pedido_id,
                            f"NUEVO PEDIDO DE VENTA: {p_cant:g} {item_p['unidad_base']} de {p_sku} para {p_cliente.strip()}.",
                            "Operativa",
                        )
                    st.success(f"Pedido **{pedido_id}** registrado.")
                    st.rerun()

    st.divider()
    st.markdown("#### Pedidos Registrados")
    st.dataframe(pd.DataFrame(pedidos) if pedidos else pd.DataFrame([{"info": "Sin pedidos"}]), use_container_width=True, hide_index=True)


# ==============================================================================
# MÓDULO 6: UNIDAD DE FINANZAS Y CONTROL
# ==============================================================================
elif modulo == "6. Unidad de Finanzas y Control":
    st.subheader("Unidad de Finanzas y Control — Costos de Entrada, Salidas y Conciliación")

    valor_inv = float(df_stock_global["Valor Saldo ($)"].sum()) if not df_stock_global.empty else 0.0
    costo_salidas = sum(float(d["costo_total_salida"]) for d in despachos)
    ingresos_ref = sum(float(d["ingreso_estimado_venta"]) for d in despachos)
    actas_con_novedad = [a for a in actas if a["diferencia"] != 0 or a["estado_calidad"] != "Aprobado"]

    f_m1, f_m2, f_m3, f_m4 = st.columns(4)
    f_m1.metric("Valor Inventario Aprobado ($)", f"${valor_inv:,.2f}")
    f_m2.metric("Costo Acumulado Salidas ($)", f"${costo_salidas:,.2f}")
    f_m3.metric("Valor Ref. Despachado ($)", f"${ingresos_ref:,.2f}")
    f_m4.metric("Actas p/ Conciliar", len(actas_con_novedad))

    st.markdown("#### Eventos Contables y de Control")
    ev_fin = [e for e in eventos if e["area"] == "Finanzas"]
    st.dataframe(pd.DataFrame(ev_fin) if ev_fin else pd.DataFrame([{"info": "Sin eventos financieros"}]), use_container_width=True, hide_index=True)

    st.markdown("#### Actas con Discrepancia o Novedad de Calidad")
    if actas_con_novedad:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Acta": a["acta_id"],
                        "Doc Ref.": a["doc_referencia"],
                        "SKU": a["sku"],
                        "Diferencia": a["diferencia"],
                        "Unidad": a["unidad_base"],
                        "Estado Calidad": a["estado_calidad"],
                        "Costo Unit. ($)": a["costo_unitario"],
                        "Gasto Adic. ($)": a["gasto_adicional"],
                    }
                    for a in actas_con_novedad
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No hay discrepancias ni novedades pendientes de conciliación.")


# ==============================================================================
# MÓDULO 7: CONFIGURACIÓN, CATÁLOGO MAESTRO Y PRE-ARRIBO
# ==============================================================================
else:
    st.subheader("Configuración — Catálogo Maestro y Órdenes de Pre-Arribo")
    st.dataframe(pd.DataFrame(catalogo), use_container_width=True, hide_index=True)

    col_cat, col_doc = st.columns(2)
    with col_cat:
        st.markdown("#### Nuevo Ítem en Catálogo")
        with st.form("form_catalogo"):
            n_sku = st.text_input("Código / SKU *", placeholder="PT-PTC-500")
            n_nombre = st.text_input("Nombre del Ítem *", placeholder="Por Tu Café 500g")
            n_tipo = st.selectbox("Tipo de Ítem", TIPOS_ITEM)
            n_linea = st.selectbox("Línea de Negocio", LINEAS_NEGOCIO)
            n_unidad = st.text_input("Unidad Base", value="und")
            n_empaque = st.text_input("Unidad de Empaque", value="Caja")
            n_factor = st.number_input("Unidades por Empaque", min_value=0.01, value=12.0)
            n_regla = st.selectbox("Regla de Salida", REGLAS_SALIDA)
            n_zona = st.text_input("Zona Sugerida", value="ZONA-PT-B2")
            n_costo = st.number_input("Costo Ref. ($)", min_value=0.0, value=1.0, step=0.05)
            n_precio = st.number_input("Precio Venta Ref. ($)", min_value=0.0, value=1.5, step=0.05)

            if st.form_submit_button("Guardar Ítem"):
                sku_limpio = n_sku.strip().upper()
                if not sku_limpio or not n_nombre.strip():
                    st.error("SKU y Nombre son obligatorios.")
                elif any(x["sku"] == sku_limpio for x in catalogo):
                    st.error("Ese SKU ya existe.")
                else:
                    with get_conn() as conn:
                        conn.execute(
                            """
                            INSERT INTO catalogo (
                                sku, nombre, tipo, linea_negocio, unidad_base, factor_conversion,
                                unidad_empaque, stock_minimo, regla_salida, zona_sugerida,
                                costo_referencia, precio_venta_ref
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                sku_limpio,
                                n_nombre.strip(),
                                n_tipo,
                                n_linea,
                                n_unidad.strip() or "und",
                                float(n_factor),
                                n_empaque.strip() or "Bulto",
                                50.0,
                                n_regla,
                                n_zona.strip().upper() or "ZONA-GEN",
                                float(n_costo),
                                float(n_precio),
                            ),
                        )
                    st.success(f"Ítem {sku_limpio} registrado.")
                    st.rerun()

    with col_doc:
        st.markdown("#### Registrar Orden de Pre-Arribo (OC / Maquila / Devolución)")
        st.dataframe(pd.DataFrame(list(docs_prearribo.values())), use_container_width=True, hide_index=True)
        with st.form("form_prearribo"):
            d_id = st.text_input("Código Documento *", placeholder="OC-GMY-025")
            d_tipo = st.selectbox(
                "Tipo de Documento",
                ["Orden de Compra (OC)", "Orden de Maquila / Traslado", "Nota de Devolución / Reingreso"],
            )
            d_sku = st.selectbox(
                "SKU Esperado",
                [c["sku"] for c in catalogo],
                format_func=lambda s: f"{s} — {get_item(s, catalogo)['nombre']}",
            )
            d_cant = st.number_input("Cantidad Esperada (Unidad Base)", min_value=0.01, value=100.0)
            d_prov = st.text_input("Productor / Maquilador / Origen *", placeholder="Torrefactora El Cafetal / Productor")

            if st.form_submit_button("Guardar Pre-Arribo"):
                doc_limpio = d_id.strip().upper()
                if not doc_limpio or not d_prov.strip():
                    st.error("Código y origen/proveedor son obligatorios.")
                elif doc_limpio in docs_prearribo:
                    st.error("Ese código de documento ya existe.")
                else:
                    with get_conn() as conn:
                        conn.execute(
                            "INSERT INTO documentos_prearribo (doc_id, tipo_doc, sku, esperado_base, origen_proveedor) VALUES (?, ?, ?, ?, ?)",
                            (doc_limpio, d_tipo, d_sku, float(d_cant), d_prov.strip()),
                        )
                    st.success(f"Documento {doc_limpio} registrado.")
                    st.rerun()
