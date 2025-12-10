from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_wtf import FlaskForm
from wtforms import SelectField, PasswordField, SubmitField
from wtforms.validators import DataRequired, Length
import os
import os
from flask import Flask, request, jsonify, session
import pyodbc
import webbrowser
import threading

# Configuración inicial de Flask
app = Flask(__name__)
app.secret_key = os.urandom(24)

# Configuración de la conexión a SQL Server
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

# Formulario de Login con ComboBox
class LoginForm(FlaskForm):
    username = SelectField("Usuario", choices=[], validators=[DataRequired()])
    password = PasswordField("Contraseña", validators=[DataRequired(), Length(min=3, max=20)])
    submit = SubmitField("Ingresar")

# Ruta principal de login
@app.route("/", methods=["GET", "POST"])
def login():
    form = LoginForm()

    # Llenar el combo con usuarios activos
    try:
        conn = conectar_sql()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT distinct NombreSupervisor 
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

app.config['UPLOAD_FOLDER'] = 'Vouchers'
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
EXTENSIONES_PERMITIDAS = {'jpg', 'jpeg', 'png', 'gif', 'webp'}

def extension_permitida(nombre):
    return '.' in nombre and nombre.rsplit('.', 1)[1].lower() in EXTENSIONES_PERMITIDAS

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

        # Construir nombre con cuenta - documento - operacion
        extension = archivo.filename.rsplit('.', 1)[1].lower()
        nombre_archivo = f"{datos['cuenta']}_{datos['documento']}_{datos['operacion']}.{extension}"

        # Evitar sobrescritura si ya existe el archivo
        ruta_relativa = os.path.join('Vouchers', nombre_archivo)
        ruta_absoluta = os.path.join(app.config['UPLOAD_FOLDER'], nombre_archivo)
        contador = 1
        while os.path.exists(ruta_absoluta):
            nombre_archivo = f"{datos['cuenta']}_{datos['documento']}_{datos['operacion']}_{contador}.{extension}"
            ruta_relativa = os.path.join('Vouchers', nombre_archivo)
            ruta_absoluta = os.path.join(app.config['UPLOAD_FOLDER'], nombre_archivo)
            contador += 1

        # Guardar imagen en carpeta
        archivo.save(ruta_absoluta)

        # Capturar supervisor
        nombre_supervisor = session.get("usuario", "Desconocido")
        
        # Campos obligatorios para validar desde el formulario
        campos_requeridos = [
            'fecha_pago', 'documento', 'cliente', 'cuenta', 
            'cartera', 'subcartera', 'capital', 
            'banco', 'tipo_pago', 'gestor_call', 
            'perfil_usuario', 'monto_pagado','operacion'
        ]

        # Verificar faltantes
        faltantes = [campo for campo in campos_requeridos if not datos.get(campo)]
        if faltantes:
            return jsonify({"error": f"Faltan datos: {', '.join(faltantes)}"}), 400

        # Guardar en SQL
        conn = conectar_sql()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO [PROPIA].[Indicador].[demopagos] (
                FechaPago, Documento, Cliente, Cuenta, Cartera, Subcartera, capital,
                Activo, Banco, Tipopago, Gestor, Perfilusuario, MontoPagado,
                NombreSupervisor, nrovoucher, rutavoucher, correo_e, FechaRegistro
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, GETDATE())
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
            datos['tipo_pago'],
            datos['gestor_call'],            
            datos['perfil_usuario'],
            datos['monto_pagado'],
            nombre_supervisor,
            datos['operacion'],
            ruta_relativa,  # Ruta relativa en la BD
            datos.get('correo_e')
        ])
        conn.commit()
        return jsonify({"mensaje": "Pago guardado correctamente"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    



# finaliza el boton de guardar a la tabla sql 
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

# Página protegida
@app.route("/home")
def home():
    if "usuario" not in session:
        flash("Debe iniciar sesión primero", "warning")
        return redirect(url_for("login"))
    return render_template("home.html", usuario=session["usuario"], documento=session["documento"])

# Cerrar sesión
@app.route("/logout")
def logout():
    session.clear()
    flash("Sesión cerrada", "info")
    return redirect(url_for("login"))

# Abrir en Chrome automáticamente
def abrir_chrome():
    chrome_path = r'"C:\Program Files\Google\Chrome\Application\chrome.exe" %s'
    webbrowser.get(chrome_path).open("http://127.0.0.1:5000/")

if __name__ == "__main__":
    threading.Timer(1, abrir_chrome).start()
    app.run(debug=True)
