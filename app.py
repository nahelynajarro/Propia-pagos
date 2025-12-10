from flask import Flask, Response, render_template, request, redirect, url_for, flash, session, jsonify,send_file
from flask_wtf import FlaskForm
from wtforms import SelectField, PasswordField, SubmitField
from wtforms.validators import DataRequired, Length
from datetime import datetime, date
import pandas as pd
from io import BytesIO
import re
import io
import os
import pyodbc
import time
import webbrowser
import threading
from werkzeug.utils import secure_filename
from werkzeug.exceptions import RequestEntityTooLarge
from openpyxl.styles import PatternFill, Font
from openpyxl.utils import get_column_letter
# ---------------------------------------
# Configuración inicial de Flask
# ---------------------------------------
app = Flask(__name__)
app.secret_key = os.urandom(24)  # Mantengo tu forma de generarlo

# ---------------------------------------
# Configuración de la conexión a SQL Server
# ---------------------------------------
DB_CONFIG = {
    "server": "192.168.3.79",
    "database": "PROPIA",
    "username": "sa",
    "password": "Pr0pR3cu%",
}

def conectar_sql():
    conn_str = (
        f"DRIVER={{SQL Server}};"
        f"SERVER={DB_CONFIG['server']};"
        f"DATABASE={DB_CONFIG['database']};"
        f"UID={DB_CONFIG['username']};"
        f"PWD={DB_CONFIG['password']}"
    )
    return pyodbc.connect(conn_str)

# ---------------------------------------
# Formulario de Login con ComboBox
# ---------------------------------------
class LoginForm(FlaskForm):
    username = SelectField("Usuario", choices=[], validators=[DataRequired()])
    password = PasswordField("Contraseña", validators=[DataRequired(), Length(min=3, max=20)])
    submit = SubmitField("Ingresar")

# ---------------------------------------
# Ruta principal de login (/) 
# Muestra login.html y, si es correcto, redirige a /home
# ---------------------------------------
@app.route("/", methods=["GET", "POST"])
def login():
    form = LoginForm()

    # Llenar el combo con usuarios activos
    try:
        conn = conectar_sql()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT NombreSupervisor 
            FROM [PROPIA].[Indicador].[Usuarios_Score]
            WHERE EstadoAgente = 1
        """)
        usuarios = cursor.fetchall()
        form.username.choices = [(u.NombreSupervisor, u.NombreSupervisor) for u in usuarios]
    except Exception as e:
        flash(f"Error al cargar usuarios: {str(e)}", "danger")
    finally:
        try:
            conn.close()
        except:
            pass

    # Proceso de login
    if form.validate_on_submit():
        usuario = form.username.data
        clave = form.password.data

        try:
            conn = conectar_sql()
            cursor = conn.cursor()
            cursor.execute("EXEC [Sis].[Usp_Acceso] ?, ?", (usuario, clave))
            row = cursor.fetchone()

            if row:
                session["usuario"] = row.APENOM
                session["documento"] = row.CLAVE
                flash("Inicio de sesión exitoso", "success")
                # IMPORTANTE:
                # Aquí NO se llama a base.html directamente.
                # Se redirige a /home, que renderiza home.html,
                # y ese home.html debe extender base.html.
                return redirect(url_for("home"))
            else:
                flash("Contraseña incorrecta", "danger")

        except Exception as e:
            flash(f"Error de conexión: {str(e)}", "danger")
        finally:
            try:
                conn.close()
            except:
                pass

    return render_template("login.html", form=form)

# ---------------------------------------
# Búsqueda por documento (AJAX)
# ---------------------------------------
@app.route('/buscar')
def buscar():
    documento = request.args.get("documento")

    if not documento:
        return jsonify({"error": "Debe ingresar un número de documento"}), 400

    conn = conectar_sql()
    cursor = conn.cursor()
    cursor.execute("EXEC [dbo].[UP_Cliente_PRC_buscarCliente_2] ?", documento)
    rows = cursor.fetchall()
    conn.close()

    # Validar si no se encontró ningún registro
    if not rows:
        return jsonify({"error": f"El documento {documento} no existe"}), 404

    return jsonify([
        {
            "segmento": r[0],
            "documento": r[1],
            "cliente": r[2],
            "cartera": r[3],
            "subcartera": r[4],
            "cuenta": r[5],
            "cuenta_origen": r[6],
            "capital": r[7],
            "UltimaFechaPago": r[10],
            "UltimoMontoPagado": r[11],
            "gestor_call": ""
        }
        for r in rows
    ])

# ---------------------------------------
# Configuración de subida de archivos (Vouchers)
# ---------------------------------------
app.config['UPLOAD_FOLDER'] = 'Vouchers'
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5MB
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
EXTENSIONES_PERMITIDAS = {'jpg', 'jpeg', 'png', 'gif', 'webp'}

def extension_permitida(nombre):
    return '.' in nombre and nombre.rsplit('.', 1)[1].lower() in EXTENSIONES_PERMITIDAS

# ---------------------------------------
# Guardar pago + voucher
# ---------------------------------------
@app.route('/guardar', methods=['POST'])
def guardar():
    try:
        datos = request.form
        archivo = request.files.get('imagen_voucher')

        # Validar imagen
        if not archivo:
            return jsonify({"error": "Debe adjuntar una imagen"}), 400
        if not extension_permitida(archivo.filename):
            return jsonify({"error": "Formato de imagen no permitido"}), 400

        # Construir nombre con fecha_pago (YYYYMMDD) + cuenta + documento + operacion
        extension = archivo.filename.rsplit('.', 1)[1].lower()
        fecha_pago_fmt = datetime.strptime(datos['fecha_pago'], "%Y-%m-%d").strftime("%Y%m%d")  # <-- usar variable formateada
        nombre_archivo = f"{fecha_pago_fmt}_{datos['cuenta']}_{datos['documento']}_{datos['operacion']}.{extension}"

        # Evitar sobrescritura si ya existe el archivo
        ruta_relativa = os.path.join('Vouchers', nombre_archivo)
        ruta_absoluta = os.path.join(app.config['UPLOAD_FOLDER'], nombre_archivo)
        contador = 1
        while os.path.exists(ruta_absoluta):
            nombre_archivo = f"{fecha_pago_fmt}_{datos['cuenta']}_{datos['documento']}_{datos['operacion']}_{contador}.{extension}"  # <-- consistente
            ruta_relativa = os.path.join('Vouchers', nombre_archivo)
            ruta_absoluta = os.path.join(app.config['UPLOAD_FOLDER'], nombre_archivo)
            contador += 1

        # Guardar imagen en carpeta
        archivo.save(ruta_absoluta)

        # Capturar supervisor
        nombre_supervisor = session.get("usuario", "Desconocido")

        # ⚠ CORREGIR requeridos (y alinear nombres con el HTML)
        campos_requeridos = [
            'fecha_pago', 'documento', 'cliente', 'cuenta',
            'cartera', 'subcartera', 'capital',
            'banco', 'tipo_pago', 'MedioPago', 'recuperaSelect', 'tipo_segmento',  # <-- MedioPago + coma después de tipo_segmento
            'gestor_call', 'perfil_usuario', 'monto_pagado', 'operacion'
        ]

        # Verificar faltantes
        faltantes = [campo for campo in campos_requeridos if not datos.get(campo)]
        if faltantes:
            return jsonify({"error": f"Faltan datos: {', '.join(faltantes)}"}), 400

        # Validación servidor: correo obligatorio para EXCEPCION/POLITICA
        if datos.get('tipo_pago') in ('EXCEPCION', 'POLITICA') and not datos.get('correo_e'):
            return jsonify({"error": "Debe ingresar un correo electrónico para este tipo de pago."}), 400

        # Guardar en SQL
        conn = conectar_sql()
        cursor = conn.cursor()
        cursor.execute("""
            EXEC [Sis].[sp_GuardarPago] 
                @FechaPago = ?, 
                @Documento = ?, 
                @Cliente = ?, 
                @Cuenta = ?, 
                @Cartera = ?, 
                @Subcartera = ?, 
                @Capital = ?, 
                @Activo = ?, 
                @Banco = ?, 
                @MedioPago = ?,
                @PagoServicio = ?,
                @TipoPago = ?, 
                @Gestor = ?, 
                @Segmento = ?,
                @PerfilUsuario = ?, 
                @MontoPagado = ?, 
                @NombreSupervisor = ?, 
                @NroVoucher = ?, 
                @RutaVoucher = ?, 
                @Correo_e = ?
        """, [
            datos['fecha_pago'],
            datos['documento'],
            datos['cliente'],
            datos['cuenta'],
            datos['cartera'],
            datos['subcartera'],
            datos['capital'],
            'CUENTA ACTIVA',
            datos['banco'],
            datos['MedioPago'],        # <-- antes decías datos['tipoPago']
            datos['recuperaSelect'],
            datos['tipo_pago'],
            datos['gestor_call'],
            datos['tipo_segmento'],
            datos['perfil_usuario'],
            datos['monto_pagado'],
            nombre_supervisor,
            datos['operacion'],
            ruta_relativa,
            datos.get('correo_e')
        ])
        conn.commit()
        return jsonify({"mensaje": "Pago guardado correctamente"})

    except Exception as e:
        # Opcional: si usas pyodbc, puedes inspeccionar e.args
        return jsonify({"error": str(e)}), 500
    
# ---------------------------------------
# Listado de gestores (para el select)
# ---------------------------------------
@app.route("/gestores", methods=["GET"])
def obtener_gestores():
    supervisor = session.get("usuario")
    conn = conectar_sql()
    cursor = conn.cursor()
    cursor.execute("""
        EXEC [Sis].[Sp_BuscarSupervisorPropia] @nombresupervisor=?
    """, (supervisor,))
    rows = cursor.fetchall()
    conn.close()

    return jsonify([
        {"documento": r.DocumentoAgente, "nombre": r.Agente}
        for r in rows
    ])


@app.route("/descargarpagos", methods=["GET", "POST"])
def descargarpagos():
    if "usuario" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        fecha_inicio = request.form.get("fecha_inicio", "")
        fecha_fin = request.form.get("fecha_fin", "")
        usuario = session["usuario"]

        # Validar que las fechas no estén vacías
        if not fecha_inicio or not fecha_fin:
            mensaje = "Por favor, ingrese ambas fechas para descargar el reporte."
            return render_template("descargarpagos.html", usuario=usuario, mensaje=mensaje)

        # Convertir fechas al formato YYYYMMDD
        fi = datetime.strptime(fecha_inicio, "%Y-%m-%d").strftime("%Y%m%d")
        ff = datetime.strptime(fecha_fin, "%Y-%m-%d").strftime("%Y%m%d")

        # Ejecutar el SP con usuario
        conn = conectar_sql()
        query = "EXEC [Sis].[Sp_DescargarReportePagos] ?,?,?"
        df = pd.read_sql(query, conn, params=[fi, ff, usuario])
        conn.close()

        if df.empty:
            mensaje = f"El usuario '{usuario}' no tiene pagos a descargar en el periodo {fecha_inicio} al {fecha_fin}."
            return render_template("descargarpagos.html", usuario=usuario, mensaje=mensaje)

        output = BytesIO()
        with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
            df.to_excel(writer, index=False, sheet_name="Pagos")
        output.seek(0)

        filename = f"Pagos_{fi}_al_{ff}_{usuario}.xlsx"

        return send_file(
            output,
            as_attachment=True,
            download_name=filename,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

    return render_template("descargarpagos.html", usuario=session["usuario"], mensaje=None)

#pakil

# Página principal de la grilla
@app.route("/pagos")
def pagos():
    return render_template("Grillapagos.html")


# 🔹 Guardar (INSERT)
@app.route("/guardar_pago", methods=["POST"])
def guardar_pago():  
    try:
        data = request.json
        conn = conectar_sql()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO [PROPIA].[Proceso].[PagosBanco_2] 
            (Empresa, Fecha, FechaValuta, DescripcionOperacion, Monto, 
            SucursalAgencia, OperacionNumero, Operacionhora, Usuario, UTC, 
            Referencia_2, Periodo, Archivo, FechaProceso)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data.get("Empresa"), data.get("Fecha"), data.get("FechaValuta"),
            data.get("DescripcionOperacion"), data.get("Monto"),
            data.get("SucursalAgencia"), data.get("OperacionNumero"),
            data.get("Operacionhora"), data.get("Usuario"), data.get("UTC"),
            data.get("Referencia_2"), data.get("Periodo"),
            data.get("Archivo"), data.get("FechaProceso")
        ))

        conn.commit()
        return jsonify({"status": "ok", "msg": "Registro guardado"})
    except Exception as e:
        return jsonify({"status": "error", "msg": str(e)})
    finally:
        conn.close()


# 🔹 Actualizar (UPDATE
@app.route("/actualizar_pago", methods=["POST"])
def actualizar_pago():  
    try:
        data = request.json
        conn = conectar_sql()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE [PROPIA].[Proceso].[PagosBanco_2]
            SET Empresa=?, Fecha=?, FechaValuta=?, DescripcionOperacion=?, Monto=?, 
                SucursalAgencia=?, Operacionhora=?, Usuario=?, UTC=?, 
                Referencia_2=?, Periodo=?, Archivo=?, FechaProceso=?
            WHERE OperacionNumero=?   
        """, (
            data.get("Empresa"), data.get("Fecha"), data.get("FechaValuta"),
            data.get("DescripcionOperacion"), data.get("Monto"),
            data.get("SucursalAgencia"), data.get("Operacionhora"),
            data.get("Usuario"), data.get("UTC"), data.get("Referencia_2"),
            data.get("Periodo"), data.get("Archivo"), data.get("FechaProceso"),
            data.get("OperacionNumero")
        ))

        conn.commit()
        return jsonify({"status": "ok", "msg": "Registro actualizado"})
    except Exception as e:
        return jsonify({"status": "error", "msg": str(e)})
    finally:
        conn.close()


#COMENTARIO DE PRUEBA 

# esto para listar
@app.route("/listar_pagos", methods=["GET"])
def listar_pagos():
    try:
        operacion = request.args.get("operacion", "")

        # calcular el periodo actual en formato YYYYMM
        periodo_actual = datetime.now().strftime("%Y%m")

        conn = conectar_sql()
        cursor = conn.cursor()

        query_base = """
            SELECT Empresa,
            Fecha,
            FechaValuta,
            DescripcionOperacion,
            Monto,
            SucursalAgencia,
            OperacionNumero,
            Operacionhora,
            Usuario,
            UTC,
            Referencia_2,
            Periodo,
            Archivo,
            FechaProceso
            FROM [PROPIA].[Proceso].[PagosBanco_2]
            WHERE Periodo = ?
        """
        params = (periodo_actual,)   # 👈 debe ser tupla

        if operacion:
            query_base += " AND OperacionNumero LIKE ?"
            params = (periodo_actual, f"%{operacion}%")

        cursor.execute(query_base, params)

        columns = [col[0] for col in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        return jsonify(rows)
    except Exception as e:
        return jsonify({"status": "error", "msg": str(e)})
    finally:
        conn.close()


# 🔹 Obtener un pago específico por OperacionNumero y del periodo actual
@app.route("/obtener_pagosbcp", methods=["GET"])
def obtener_pagosbcp():
    conn = None  
    try:
        fecha_inicial = request.args.get("fechaini")
        fecha_final = request.args.get("fechafin")

        if not fecha_inicial or not fecha_final:
            flash("Debe ingresar ambas fechas", "danger")
            return redirect(url_for("pagos"))  

        conn = conectar_sql()
        cursor = conn.cursor()

        # Ejecutar SP
        cursor.execute("""
            EXEC [Sis].[Sp_DescargarReportePagosBCP] @FechaInicial=?, @FechaFinal=?
        """, (fecha_inicial, fecha_final))

        rows = cursor.fetchall()
        if not rows:
            return "No hay datos para el rango seleccionado", 404

        columns = [col[0] for col in cursor.description]
        df = pd.DataFrame.from_records(rows, columns=columns)

        # Guardar en memoria como Excel
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="PagosBCP", index=False)

            # 🔹 Aplicar formato al header
            ws = writer.sheets["PagosBCP"]
            header_fill = PatternFill(start_color="808080", end_color="808080", fill_type="solid")
            header_font = Font(color="FFFFFF", bold=True)

            for col_num, col_name in enumerate(df.columns, 1):
                cell = ws[f"{get_column_letter(col_num)}1"]
                cell.fill = header_fill
                cell.font = header_font
                # Ajustar ancho de columnas
                ws.column_dimensions[get_column_letter(col_num)].width = max(15, len(col_name) + 2)

        output.seek(0)

        # Nombre dinámico
        filename = f"PagosBCP_{fecha_inicial}_{fecha_final}.xlsx"

        return send_file(
            output,
            download_name=filename,
            as_attachment=True,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

    except Exception as e:
        return str(e), 500
    finally:
        if conn:  
            conn.close()



# AQUI PONDRE LOS CNA DE LA CARGA DE PAGOS.
# ---------------------------------------
# Rutas
# ---------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "Vouchers")
ALLOWED_EXTENSIONS = {"eml"}
MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

# Crear carpeta si no existe
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

# ---------------------------------------
# Rutas
# ---------------------------------------
@app.route("/cna", methods=["GET"])
def cna():
    return render_template("GrillaCNA.html", resultados=None, columnas=None)

@app.route("/procesar_consulta", methods=["POST"])
def procesar_consulta():
    resultados, columnas = [], []
    fecha_inicio = request.form.get("fecha_inicio")
    fecha_fin = request.form.get("fecha_fin")

    if not fecha_inicio or not fecha_fin:
        flash("Debes ingresar ambas fechas", "danger")
        return redirect(url_for("cna"))

    try:
        conn = conectar_sql()
        cursor = conn.cursor()
        query = "EXEC [Sis].[Sp_ConsultarCNA] @FecIni = ?, @FecFin = ?"
        cursor.execute(query, (fecha_inicio, fecha_fin))

        if cursor.description:
            columnas = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
            resultados = [dict(zip(columnas, row)) for row in rows]

    except Exception as e:
        flash(f"Error en consulta: {str(e)}", "danger")
    finally:
        cursor.close()
        conn.close()

    return render_template("GrillaCNA.html", resultados=resultados, columnas=columnas)

@app.route("/procesar_guardado", methods=["POST"])
def procesar_guardado():
    # ------------------ DATOS ------------------
    data = request.get_json()  

    if not data:
        return jsonify(success=False, error="No se recibieron datos"), 400

    # ------------------ ARCHIVO ------------------
    archivo = request.files.get("campo_nuevo3")
    if archivo and archivo.filename:
        if allowed_file(archivo.filename):
            filename = secure_filename(f"{int(time.time())}_{archivo.filename}")
            ruta_archivo_guardada = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            try:
                archivo.save(ruta_archivo_guardada)
            except Exception as e:
                return jsonify(success=False, error=f"No se pudo guardar el archivo: {str(e)}"), 400
            data["Sustento"] = ruta_archivo_guardada
        else:
            return jsonify(success=False, error="Solo se permiten archivos .eml de máximo 5MB"), 400

    # ------------------ Validación de campos obligatorios ------------------
    for key in ["Documento","Cliente"]:
        if key not in data or not data[key]:
            return jsonify(success=False, error=f"El campo {key} es obligatorio"), 400

    # ------------------ Guardar en SQL ------------------
    campos = ["IDRegistro","Documento","Cliente","Cuenta","Cartera","FechaPago",
            "MontoPago","Correo","CodigoCNA","FechaEmisionCNA","FechaEntregaCNA","Sustento"]

    try:
        conn = conectar_sql()
        cursor = conn.cursor()
        valores = [data.get(campo) for campo in campos]
        query = """
            EXEC [Sis].[sp_GuardarCNA] 
                @IDRegistro=?, @Documento=?, @Cliente=?, @Cuenta=?, @Cartera=?, 
                @FechaPago=?, @MontoPago=?, @Correo=?, @CodigoCNA=?, 
                @FechaEmisionCNA=?, @FechaEntregaCNA=?, @Sustento=?
        """
        cursor.execute(query, tuple(valores))
        conn.commit()
        return jsonify(success=True, message="Registro guardado correctamente"), 200

    except Exception as e:
        return jsonify(success=False, error=f"Error al guardar: {str(e)}"), 500
    finally:
        cursor.close()
        conn.close()


# aqui programao para marcar cancelados --- he  modificado para marcar cancelados.
@app.route("/marcar_cancelados", methods=["GET", "POST"])
def marcar_cancelados():
    if request.method == "POST":
        fecha_inicio = request.form.get("fecha_inicio")  
        fecha_fin = request.form.get("fecha_fin")        
        marcar = request.form.get("marcar_cancelados")  
        usuario = session.get("usuario")  # usuario logueado en la sesión
        # usuario = session["usuario"]
        if not fecha_inicio or not fecha_fin:
            flash("Debe ingresar ambas fechas.", "warning")
            return redirect(url_for("marcar_cancelados"))

        if marcar:
            conn = None
            cursor = None
            try:
                conn = conectar_sql()
                cursor = conn.cursor()
                # Convertir a YYYYMMDD
                fecha_inicio_fmt = fecha_inicio.replace("-", "")
                fecha_fin_fmt = fecha_fin.replace("-", "")

                cursor.execute("EXEC dbo.Usp_MarcarEstado_ClientesCancelados ?, ?, ?", (str(usuario), fecha_inicio_fmt, fecha_fin_fmt))                
                resultado = cursor.fetchone()
                registros_afectados = resultado[0] if resultado else 0
                conn.commit()
                flash(f" {registros_afectados} clientes fueron actualizados como cancelados entre {fecha_inicio} y {fecha_fin}.", "success")
                
            except Exception as e:
                if "No tiene permiso" in str(e):
                    flash(f" No tiene permiso para ejecutar este Proceso.", "danger")
                else:
                    flash(f" Error al ejecutar el procedimiento: {str(e)}", "danger")
            finally:
                if cursor:
                    cursor.close()
                if conn:
                    conn.close()
        else:
            flash("No se marcó la opción de cancelados.", "info")
        return redirect(url_for("marcar_cancelados"))
    # Renderizar formulario
    return render_template("FrmCancelados.html")


# ---------------------------------------------------------------------
# ----- Reporte RAC -----
def usuario_tiene_permiso(documento: str) -> bool:
    if not documento:
        return False
    try:
        with conectar_sql() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT 1
                FROM [PROPIA].[dbo].[UsuariosPermisos]
                WHERE Documento = ?
            """, (documento,))
            return cur.fetchone() is not None
    except:
        return False

@app.context_processor
def inject_auth():
    u = session.get("usuario")
    documento = session.get("documento")
    # OJO: esto hace 1 consulta a BD por render si usas la opción A
    return dict(
        usuario_actual=u,
        puede_descargar_rac=usuario_tiene_permiso(documento) if documento else False
    )

def rac_periodo(sp_info: dict, periodo_yyyymm: str):
    """
    Ejecuta EXEC <SP> <param>=? y produce filas en streaming.
    Avanza por result sets hasta encontrar uno con columnas (cursor.description).
    """
    conn = None
    cursor = None
    try:
        conn = conectar_sql()
        cursor = conn.cursor()
        cursor.execute("SET NOCOUNT ON;")

        query = f"EXEC {sp_info['name']} {sp_info['param']} = ?"
        cursor.execute(query, (periodo_yyyymm,))

        # Avanzar hasta el primer result set con columnas
        while cursor.description is None:
            if not cursor.nextset():
                return  # no hay datos

        # Stream de resultados (soporta múltiples result sets con datos)
        while True:
            rows = cursor.fetchmany(1000)
            if not rows:
                if cursor.nextset() and cursor.description is not None:
                    continue
                break
            for r in rows:
                yield r

    except Exception as e:
        print(f"[rac_periodo] Error en {sp_info['name']}({sp_info['param']}='{periodo_yyyymm}'): {e}")
        raise
    finally:
        try:
            if cursor: cursor.close()
            if conn: conn.close()
        except:
            pass


def ultimos_6_calendario():
    hoy = date.today()
    y, m = hoy.year, hoy.month
    out = []
    for _ in range(6):
        out.append(f"{y:04d}{m:02d}")
        m -= 1
        if m == 0:
            m = 12; y -= 1
    return out

def ultimos_6_periodos():
    table_3part = "[PROPIA].[dbo].[PeriodoRAC]"  # <-- ajusta si es otra BD/Esquema

    with conectar_sql() as conn:
        cur = conn.cursor()
        cur.execute(f"""
            SELECT 
                RIGHT(CONVERT(varchar(6), PERIODO), 6) AS P
            FROM {table_3part}
            WHERE ESTADO = 0
            ORDER BY RIGHT(CONVERT(varchar(6), PERIODO), 6) DESC
        """)
        rows = cur.fetchall()

    periodos = [str(r[0]) for r in rows if r and r[0]]

    periodos = [p for p in periodos if re.fullmatch(r"\d{6}", p)]

    if not periodos:
        periodos = ultimos_6_calendario()

    return periodos

def normalizar_rac_periodo(valor: str) -> str:
    if not valor:
        raise ValueError("Periodo requerido.")
    valor = valor.strip()
    if not re.fullmatch(r"\d{6}", valor):
        raise ValueError("Periodo inválido. Use formato YYYYMM.")
    yyyy = int(valor[:4]); mm = int(valor[4:])
    if not (1 <= mm <= 12):
        raise ValueError("Mes inválido en periodo.")
    return f"{yyyy:04d}{mm:02d}"

SP_MAP = {
    "efectiva1": {"name": "[PROPIA].[dbo].[USP_SEL_RAC_EFECTIVA1]", "param": "@PER"},
    "efectiva2": {"name": "[PROPIA].[dbo].[USP_SEL_RAC_EFECTIVA2]", "param": "@PER"},
    "finanty":   {"name": "[PROPIA].[dbo].[USP_SEL_RAC_FINANTY]",   "param": "@PER"},  
}

@app.route("/descargarRAC", methods=["GET", "POST"])
def descargarRAC():

    documento = session.get("documento")
    if not documento:
        flash("Debes iniciar sesión primero.", "warning")
        return redirect(url_for("login"))

    # --- Debe tener permiso para descargar ---
    if not usuario_tiene_permiso(documento):
        flash("Usuario sin permisos suficientes para descargar este reporte.", "danger")
        return render_template("descargarRAC.html", periodos=ultimos_6_periodos()), 403










    periodos_permitidos = ultimos_6_periodos()

    if request.method == "GET":
        return render_template("descargarRAC.html", periodos=periodos_permitidos)

    tipo = (request.form.get("tipo_reporte") or "").lower()
    periodo_raw = request.form.get("periodo") or ""

    if tipo not in SP_MAP:
        return "Tipo de reporte inválido.", 400

    try:
        periodo = normalizar_rac_periodo(periodo_raw)
    except Exception as e:
        return f"Error en periodo: {e}", 400

    if periodo not in periodos_permitidos:
        return "Periodo no permitido. Solo los últimos 6 períodos habilitados.", 400

    sp_info = SP_MAP[tipo]

    # --- Prefetch: ejecuta el SP, toma una fila para validar y luego stream ---
    def generar_txt():
        gen = rac_periodo(sp_info, periodo)

        # Trae la primera fila (si hay error, ocurre aquí ANTES de mandar headers)
        try:
            first = next(gen, None)
        except StopIteration:
            first = None

        if first is None:
            # Sin datos → pon una línea vacía o un mensaje si prefieres
            # yield "SIN_DATOS\r\n"
            return

        # Primera fila
        yield "|".join("" if v is None else str(v) for v in first) + "\r\n"

        # Resto
        for fila in gen:
            yield "|".join("" if v is None else str(v) for v in fila) + "\r\n"

    filename = f"{tipo.upper()}_{periodo}.txt"
    return Response(
        generar_txt(),
        mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


# ---------------------------------------------------------------------

@app.route("/busqueda_documento", methods=["POST"])
def busqueda_documento():
    doc = request.form.get("doc_cliente", "").strip()
    if not doc:
        return render_template(
            "descargarpagos.html",
            mensaje_busqueda="Ingresa un documento para buscar.",
            doc_cliente=doc
        )

    try:
        conn = conectar_sql()
        cur = conn.cursor()

        sql = """
            SELECT DISTINCT * FROM (
            SELECT 
            ROW_NUMBER() OVER(ORDER BY DNI_CLIENTE) AS ID,
            DNI_CLIENTE, 
            CONVERT(DATE,FECHA_PAGO)FECHA_PAGO,
            MONTO_PAGO,
            NUM_PRODUCTO,
            TIPO_PAGO,
            BANCO,
            CARTERA,
            DNI_ASESOR,
            CONVERT(DATE,FECHA_CARGA)FECHA_CARGA
            FROM [Indicador].[Pagos]
            where DNI_CLIENTE = ?

            UNION ALL

            SELECT 
            ID_PAGO,
            C.NU_DOCU,
            CONVERT(DATE,FE_PAGO)FECHA_PAGO,
            IM_TOTA, 
            P.NU_OPER,
            CONVERT(VARCHAR(8),TI_PAGO)TI_PAGO,
            '' CARTERA,
            CONVERT(VARCHAR(8),P.ID_SUB_CAR) ID_SUB_CAR,
            CONVERT(VARCHAR(8),ID_GEST) ID_GEST,
            CONVERT(DATE,FE_USUA_CREA)FECHA_CARGA
            FROM [CRM].[BasePagos] P
            LEFT JOIN CRM.BaseCartera C on P.ID_CLIE = C.ID_CLIE
            WHERE C.NU_DOCU = ?

            UNION ALL

            SELECT
            IdRegistro,
            Documento, 
            CONVERT(DATE,FechaPago)FECHA_CARGA,
            MontoPagado, 
            Cuenta, 
            Tipopago,
            Cartera,
            Subcartera,
            Gestor,
            CONVERT(DATE,FechaRegistro)FECHA_CARGA
            FROM [Sis].[Pagos]
            WHERE Documento = ?
            )
            TX
            ORDER BY TX.FECHA_PAGO ASC
        """
        cur.execute(sql, (doc, doc, doc))
        rows = cur.fetchall()
        colnames = [d[0] for d in cur.description]
        resultados = [dict(zip(colnames, r)) for r in rows]

        cur.close()
        conn.close()

        if not resultados:
            return render_template(
                "descargarpagos.html",
                mensaje_busqueda="No se encontraron registros para el documento ingresado.",
                doc_cliente=doc
            )

        # === Crear Excel ===
        df = pd.DataFrame(resultados)
        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Pagos')
        output.seek(0)

        # === Enviar archivo para descargar ===
        nombre_archivo = f"HistorialPagos_{doc}.xlsx"
        return send_file(
            output,
            as_attachment=True,
            download_name=nombre_archivo,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )

    except Exception as e:
        return render_template(
            "descargarpagos.html",
            mensaje_busqueda=f"Ocurrió un error: {str(e)}",
            doc_cliente=doc
        )
# ---------------------------------------
# Página protegida (Home)
# Aquí se renderiza home.html, el cual DEBE extender base.html
# ---------------------------------------
@app.route("/home")
def home():
    if "usuario" not in session:
        flash("Debe iniciar sesión primero", "warning")
        return redirect(url_for("login"))
    return render_template("home.html", usuario=session["usuario"], documento=session["documento"])

# ---------------------------------------
# Cerrar sesión
# ---------------------------------------
@app.route("/logout")
def logout():
    session.clear()
    flash("Sesión cerrada", "info")
    return redirect(url_for("login"))

# ---------------------------------------
# Abrir en Chrome automáticamente
# ---------------------------------------
def abrir_chrome():
    chrome_path = r'"C:\Program Files\Google\Chrome\Application\chrome.exe" %s'
    webbrowser.get(chrome_path).open("http://127.0.0.1:5000/")

# ---------------------------------------
# Main
# ---------------------------------------
if __name__ == "__main__":
    threading.Timer(1, abrir_chrome).start()
    app.run(debug=True, use_reloader=False)
