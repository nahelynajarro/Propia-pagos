// ===== Buscar cliente =====
function buscarCliente() {
    const doc = document.getElementById("documento").value.trim();
    if (!doc) return mostrarToast("Ingrese un documento.", true);

    fetch(`/buscar?documento=${encodeURIComponent(doc)}`)
        .then(res => res.json())
        .then(data => {
            const tbody = document.querySelector("#tablaCuentas tbody");
            tbody.innerHTML = "";

            if (!Array.isArray(data) || data.length === 0) return mostrarToast("No se encontraron resultados.", true);

            data.forEach(row => {
                const tr = document.createElement("tr");
                tr.innerHTML = `
                    <td>${row.segmento ?? ""}</td>
                    <td>${row.documento ?? ""}</td>
                    <td>${row.cliente ?? row.nombre ?? ""}</td>
                    <td>${row.cartera ?? ""}</td>
                    <td>${row.subcartera ?? ""}</td>
                    <td>${row.cuenta ?? ""}</td>
                    <td>${row.cuenta_origen ?? ""}</td>
                    <td>${row.capital ?? ""}</td>
                    <td>${row.UltimaFechaPago ?? row.ultima_fecha_pago ?? ""}</td>
                    <td>${row.UltimoMontoPagado ?? row.ultimo_monto_pago ?? ""}</td>
                `;
                tr.addEventListener("click", () => llenarFormulario(row));
                tbody.appendChild(tr);
            });
        })
        .catch(err => console.error("Error en /buscar:", err));
}

// ===== Llenar formulario =====
function llenarFormulario(datos) {
    const map = {
        "segmento": datos.segmento,
        "documento_cliente": datos.documento,
        "cliente": datos.cliente ?? datos.nombre,
        "cartera": datos.cartera,
        "subcartera": datos.subcartera,
        "cuenta": datos.cuenta,
        "cuenta_origen": datos.cuenta_origen,
        "capital": datos.capital,
        "gestor_call": datos.gestor_call ?? "Asignado por supervisor",
        // campos ocultos
        "doc_cliente": datos.documento,
        "nom_cliente": datos.cliente ?? datos.nombre,
        "cta_cliente": datos.cuenta,
        "cart_cliente": datos.cartera,
        "subcart_cliente": datos.subcartera,
        "cap_cliente": datos.capital
    };

    for (const id in map) {
        const el = document.getElementById(id);
        if (el) el.value = map[id] ?? "";
    }
}

// ===== Toast genérico =====
function mostrarToast(mensaje, error = false) {
    const toast = document.getElementById("toast");
    if (!toast) return alert(mensaje); // fallback
    toast.textContent = mensaje;
    toast.className = error ? "show error" : "show";
    setTimeout(() => toast.className = toast.className.replace("show", ""), 3000);
}

// ===== Guardar formulario =====
document.getElementById("formPago").addEventListener("submit", function(e) {
    e.preventDefault();
    const formData = new FormData(this);

    fetch("/guardar", { method: "POST", body: formData })
        .then(res => res.json())
        .then(data => {
            if (data.mensaje) {
                mostrarToast(data.mensaje);
                this.reset();
                document.querySelector("#fecha_pago")?.focus();
            } else if (data.error) {
                mostrarToast(data.error, true);
            }
        })
        .catch(err => mostrarToast("Error inesperado: " + err, true));
});

// ===== Cargar combo de gestores =====
document.addEventListener("DOMContentLoaded", () => {
    fetch("/gestores")
        .then(res => res.json())
        .then(data => {
            const select = document.getElementById("gestor_call");
            select.innerHTML = '<option value="">--Seleccione un gestor--</option>';
            data.forEach(g => {
                const opt = document.createElement("option");
                opt.value = g.documento;
                opt.textContent = g.nombre;
                opt.dataset.nombre = g.nombre;
                select.appendChild(opt);
            });

            select.addEventListener("change", () => {
                const sel = select.options[select.selectedIndex];
                const gestorCompleto = `${sel.value} - ${sel.dataset.nombre}`;
                console.log("Gestor a guardar:", gestorCompleto);

                fetch("/guardarGestor", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ gestor: gestorCompleto })
                })
                .then(res => res.json())
                .then(resp => mostrarToast(resp.success ? "Gestor guardado correctamente!" : "Error al guardar gestor.", !resp.success))
                .catch(err => console.error("Error guardando gestor:", err));
            });
        })
        .catch(err => console.error("Error cargando gestores:", err));
});

// ===== Limpiar controles =====
function limpiarControles() {
    document.querySelectorAll('input, select, textarea').forEach(ctrl => {
        if (!ctrl.closest('#tablaCuentas')) ctrl.value = '';
    });
}

// ===== Guardar datos genérico JSON =====
function guardarDatos() {
    const payload = {};
    document.querySelectorAll('input, select, textarea').forEach(ctrl => {
        if (!ctrl.closest('#tablaCuentas')) payload[ctrl.name || ctrl.id] = ctrl.value;
    });

    fetch('/guardar', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload)
    })
    .then(res => res.json())
    .then(data => {
        mostrarToast(data.status === "success" ? data.message : data.message, data.status !== "success");
        if (data.status === "success") limpiarControles();
    })
    .catch(() => mostrarToast("Error de conexión al guardar.", true));
}
