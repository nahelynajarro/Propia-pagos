// Buscar en el backend
function buscarCliente() {
    const doc = document.getElementById("documento").value.trim();
    if (!doc) {
        alert("Ingrese un documento.");
        return;
    }

    fetch(`/buscar?documento=${encodeURIComponent(doc)}`)
        .then(res => res.json())
        .then(data => {
            const tbody = document.querySelector("#tablaCuentas tbody");
            tbody.innerHTML = "";

            if (!Array.isArray(data) || data.length === 0) {
                alert("No se encontraron resultados.");
                return;
            }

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


function llenarFormulario(datos) {
    document.getElementById("segmento").value = datos.segmento || "";
    document.getElementById("documento_cliente").value = datos.documento || "";
    document.getElementById("cliente").value = datos.cliente || "";
    document.getElementById("cartera").value = datos.cartera || "";
    document.getElementById("subcartera").value = datos.subcartera || "";
    document.getElementById("cuenta").value = datos.cuenta || "";
    document.getElementById("cuenta_origen").value = datos.cuenta_origen || "";
    document.getElementById("capital").value = datos.capital || "";
    document.getElementById("gestor_call").value = datos.gestor_call || "Asignado por supervisor";

    // Estos son campos ocultos para /guardar
    document.getElementById("doc_cliente").value = datos.documento || "";
    document.getElementById("nom_cliente").value = datos.cliente || "";
    document.getElementById("cta_cliente").value = datos.cuenta || "";
    document.getElementById("cart_cliente").value = datos.cartera || "";
    document.getElementById("subcart_cliente").value = datos.subcartera || "";
    document.getElementById("cap_cliente").value = datos.capital || "";
}


// Enviar el formulario
document.getElementById("formPago").addEventListener("submit", function(e) {
    e.preventDefault();

    // DEBUG antes de enviar
    const dbg = {
        fecha_pago: this.fecha_pago.value,
        banco: this.banco.value,
        tipo_pago: this.tipo_pago.value,
        gestor_call: this.gestor_call.value,
        perfil_usuario: this.perfil_usuario.value,
        monto_pagado: this.monto_pagado.value,
        correo: this.correo.value,
        documento: document.getElementById("h_documento").value,
        cliente: document.getElementById("h_cliente").value,
        cuenta: document.getElementById("h_cuenta").value,
        cartera: document.getElementById("h_cartera").value,
        subcartera: document.getElementById("h_subcartera").value,
        capital: document.getElementById("h_capital").value
    };
    console.log(">> /guardar - datos a enviar:", dbg);

    const formData = new FormData(this); // incluye los inputs ocultos

    fetch("/guardar", { method: "POST", body: formData })
        .then(async res => {
            const txt = await res.text();
            try {
                const json = JSON.parse(txt);
                if (res.ok) {
                    alert(json.mensaje || "Guardado OK");
                    this.reset();
                    // No vaciamos los ocultos automáticamente por si quieres seguir viendo la selección
                } else {
                    alert(json.mensaje || "Error guardando");
                }
            } catch (e) {
                console.error("Respuesta no-JSON del servidor:", txt);
                alert("Error: Respuesta inesperada del servidor");
            }
        })
        .catch(err => {
            console.error("Error guardando datos:", err);
            alert("No se pudo guardar. Revisa la consola.");
        });
});

// Cargar el combo de gestores

document.addEventListener("DOMContentLoaded", () => {
    fetch("/gestores")
        .then(res => res.json())
        .then(data => {
            const select = document.getElementById("gestor_call");

            // Opción por defecto
            select.innerHTML = '<option value="">--Seleccione un gestor--</option>';

            data.forEach(g => {
                const option = document.createElement("option");
                option.value = g.documento;
                option.textContent = g.nombre;
                option.setAttribute("data-nombre", g.nombre); 
                select.appendChild(option);
            });

            // Evento al cambiar selección
            select.addEventListener("change", () => {
                const selectedOption = select.options[select.selectedIndex];
                const documento = selectedOption.value;
                const nombre = selectedOption.getAttribute("data-nombre");

                // Combinar documento + nombre
                const gestorCompleto = `${documento} - ${nombre}`;
                console.log("Gestor a guardar:", gestorCompleto);

                // Enviar al backend para guardar en SQL
                fetch("/guardarGestor", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ gestor: gestorCompleto })
                })
                .then(res => res.json())
                .then(resp => {
                    if(resp.success){
                        alert("Gestor guardado correctamente!");
                    } else {
                        alert("Error al guardar gestor.");
                    }
                })
                .catch(err => console.error("Error guardando gestor:", err));
            });

        })
        .catch(err => console.error("Error cargando gestores:", err));
});

function mostrarMensaje(texto, tipo = "exito") {
    let msgBox = document.getElementById("mensajeNotificacion");
    msgBox.innerText = texto;
    msgBox.style.backgroundColor = (tipo === "error") ? "#f44336" : "#4CAF50";
    msgBox.style.display = "block";

    // Ocultar después de 4 segundos
    setTimeout(() => {
        msgBox.style.display = "none";
    }, 4000);
}

document.getElementById("formPago").addEventListener("submit", function (e) {
    e.preventDefault(); // Evitar recarga de página

    let formData = new FormData(this);

    fetch("/guardar", {
        method: "POST",
        body: formData
    })
    .then(response => response.json())
    .then(data => {
        if (data.mensaje) {
            mostrarMensaje(data.mensaje, "exito");

            // 🔹 Limpiar el formulario pero no la grilla
            document.getElementById("formPago").reset();

            // 🔹 Foco al primer campo
            document.querySelector("#fecha_pago").focus();

        } else if (data.error) {
            mostrarMensaje("Error: " + data.error, "error");
        }
    })
    .catch(err => {
        mostrarMensaje("Error inesperado: " + err, "error");
    });
});


function limpiarControles() {
    document.querySelectorAll('input, select, textarea').forEach(ctrl => {
        if (!ctrl.closest('#tablaCuentas')) {
            ctrl.value = '';
        }
    });
}

function mostrarToast(mensaje, error = false) {
    const toast = document.getElementById("toast");
    toast.textContent = mensaje;
    toast.className = error ? "show error" : "show";
    setTimeout(() => {
        toast.className = toast.className.replace("show", "");
    }, 3000);
}

function guardarDatos() {
    const payload = {};
    document.querySelectorAll('input, select, textarea').forEach(ctrl => {
        if (!ctrl.closest('#tablaCuentas')) {
            payload[ctrl.name || ctrl.id] = ctrl.value;
        }
    });

    fetch('/guardar', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload)
    })
    .then(res => res.json())
    .then(data => {
        if (data.status === "success") {
            mostrarToast(data.message);
            limpiarControles();
        } else {
            mostrarToast(data.message, true);
        }
    })
    .catch(err => {
        mostrarToast(" Error de conexión al guardar.", true);
    });
}
// Función para mostrar mensaje tipo toast
function mostrarToast(mensaje, esExito = true) {
    const toast = document.getElementById('toast');
    toast.textContent = mensaje;
    toast.style.backgroundColor = esExito ? '#28a745' : '#dc3545';
    toast.style.opacity = '1';

    setTimeout(() => {
        toast.style.opacity = '0';
    }, 3000);
}

// Manejar el envío del formulario
document.getElementById('miFormulario').addEventListener('submit', async function (event) {
    event.preventDefault(); // Evita recarga de página

    const formData = new FormData(this);

    try {
        const response = await fetch('/guardar', {
            method: 'POST',
            body: formData
        });

        if (response.ok) {
            mostrarToast(' Datos guardados correctamente', true);

            // Limpiar controles excepto la grilla
            const formulario = document.getElementById('miFormulario');
            formulario.querySelectorAll('input, textarea, select').forEach(ctrl => {
                if (!document.getElementById('miGrilla').contains(ctrl)) {
                    if (ctrl.type !== 'hidden' && ctrl.type !== 'button' && ctrl.type !== 'submit') {
                        ctrl.value = '';
                    }
                }
            });

        } else {
            mostrarToast('No se pudo guardar los datos', false);
        }

    } catch (error) {
        mostrarToast('Error de conexión al guardar', false);
    }
});
