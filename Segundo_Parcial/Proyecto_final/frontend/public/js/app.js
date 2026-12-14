/* =========================================================================
   NovaPay · Lógica del panel (JS limpio, sin frameworks)
   - Login/refresh/logout contra Keycloak (OIDC direct grant)
   - Consumo de la API mediante /api (proxy Nginx)
   - Visualización de saldo, historial, comisiones y errores
   ========================================================================= */

"use strict";

// ---------------------------------------------------------------------------
// Configuración
// ---------------------------------------------------------------------------
const PARAMS = new URLSearchParams(window.location.search);
const KC_OVERRIDE = PARAMS.get("kc");
if (KC_OVERRIDE) {
  window.localStorage.setItem("novapay.kc", KC_OVERRIDE.replace(/\/+$/, ""));
}

const CONFIG = Object.freeze({
  keycloakBase: (PARAMS.get("kc") || window.localStorage.getItem("novapay.kc") || "http://localhost:8080").replace(/\/+$/, ""),
  realm: "fintech",
  clientId: "fintech-frontend",
  apiBase: "/api/v1",
  scope: "openid profile email",
});

const TOKEN_KEY = "novapay.tokens";
const TOKEN_URL = `${CONFIG.keycloakBase}/realms/${CONFIG.realm}/protocol/openid-connect/token`;
const LOGOUT_URL = `${CONFIG.keycloakBase}/realms/${CONFIG.realm}/protocol/openid-connect/logout`;
const LOGOUT_REDIRECT = window.location.origin + "/";

// ---------------------------------------------------------------------------
// Estado
// ---------------------------------------------------------------------------
const state = {
  tokens: leerTokensGuardados(),
  perfil: null,
  movimientos: [],
  cargando: false,
};

// ---------------------------------------------------------------------------
// Atajos DOM
// ---------------------------------------------------------------------------
const $ = (id) => document.getElementById(id);
const el = {
  viewLogin: $("view-login"),
  viewDashboard: $("view-dashboard"),
  loginForm: $("login-form"),
  loginBtn: $("login-btn"),
  loginError: $("login-error"),
  username: $("username"),
  password: $("password"),
  togglePassword: $("toggle-password"),
  kcStatus: $("kc-status"),
  clock: $("clock"),

  dashName: $("dash-name"),
  dashUsername: $("dash-username"),
  dashSaldo: $("dash-saldo"),
  dashCuenta: $("dash-cuenta"),
  dashMoneda: $("dash-moneda"),

  transferForm: $("transfer-form"),
  transferBtn: $("transfer-btn"),
  transferError: $("transfer-error"),
  tipo: $("tipo-transferencia"),
  cuentaDestino: $("cuenta-destino"),
  monto: $("monto"),
  descripcion: $("descripcion"),
  simularFallo: $("simular-fallo"),
  previewMonto: $("preview-monto"),
  previewComision: $("preview-comision"),
  previewTotal: $("preview-total"),

  movBody: $("movimientos-body"),
  movCount: $("mov-count"),

  consoleStatus: $("console-status"),
  consoleUrl: $("console-url"),
  consoleJson: $("console-json"),
  toastContainer: $("toast-container"),
};

// ---------------------------------------------------------------------------
// Utilidades
// ---------------------------------------------------------------------------
const money = (valor) =>
  new Intl.NumberFormat("es-EC", { style: "currency", currency: "USD" }).format(Number(valor) || 0);

const round2 = (n) => Math.round((Number(n) + Number.EPSILON) * 100) / 100;

function fecha(valor) {
  if (!valor) return "—";
  const fechaObj = new Date(valor);
  if (Number.isNaN(fechaObj.getTime())) return "—";
  return fechaObj.toLocaleString("es-EC", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function escapeHtml(texto) {
  return String(texto ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function decodificarJwt(token) {
  try {
    const base64 = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const binario = atob(base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "="));
    const json = decodeURIComponent(
      Array.from(binario)
        .map((caracter) => "%" + caracter.charCodeAt(0).toString(16).padStart(2, "0"))
        .join("")
    );
    return JSON.parse(json);
  } catch {
    return {};
  }
}

function leerTokensGuardados() {
  try {
    const tokens = JSON.parse(window.sessionStorage.getItem(TOKEN_KEY) || "null");
    if (!tokens || !tokens.access_token) return null;
    return tokens;
  } catch {
    return null;
  }
}

function guardarTokens(data, username) {
  const payload = decodificarJwt(data.access_token);
  const tokens = {
    access_token: data.access_token,
    refresh_token: data.refresh_token || state.tokens?.refresh_token || null,
    expires_at: Date.now() + (Number(data.expires_in) || 300) * 1000,
    username: username || payload.preferred_username || state.tokens?.username || "",
  };
  state.tokens = tokens;
  window.sessionStorage.setItem(TOKEN_KEY, JSON.stringify(tokens));
}

function limpiarSesion() {
  state.tokens = null;
  state.perfil = null;
  state.movimientos = [];
  window.sessionStorage.removeItem(TOKEN_KEY);
  el.viewDashboard.classList.add("hidden");
  el.viewLogin.classList.remove("hidden");
  el.password.value = "";
  el.loginError.classList.add("hidden");
  setKcStatus("Keycloak: sin sesión", "muted");
  el.movBody.innerHTML =
    '<tr><td colspan="6" class="empty">Inicia sesión para ver tus movimientos.</td></tr>';
  el.movCount.textContent = "0 movimientos";
}

function setKcStatus(texto, tipo) {
  el.kcStatus.className = `pill pill-${tipo}`;
  el.kcStatus.innerHTML = `<span class="dot"></span> ${escapeHtml(texto)}`;
}

function setBusy(boton, ocupado, etiqueta) {
  boton.disabled = ocupado;
  const spinner = boton.querySelector(".spinner");
  const label = boton.querySelector(".btn-label");
  if (spinner) spinner.classList.toggle("hidden", !ocupado);
  if (label && etiqueta) label.textContent = etiqueta;
}

function toast(titulo, mensaje, tipo = "info", duracion = 6000) {
  const div = document.createElement("div");
  div.className = `toast toast-${tipo}`;
  const strong = document.createElement("strong");
  strong.textContent = titulo;
  const span = document.createElement("span");
  span.textContent = mensaje;
  div.append(strong, span);
  el.toastContainer.appendChild(div);
  window.setTimeout(() => {
    div.style.opacity = "0";
    div.style.transform = "translateX(16px)";
    div.style.transition = "opacity .25s ease, transform .25s ease";
    window.setTimeout(() => div.remove(), 260);
  }, duracion);
}

// ---------------------------------------------------------------------------
// Keycloak
// ---------------------------------------------------------------------------
async function loginKeycloak(username, password) {
  const cuerpo = new URLSearchParams({
    grant_type: "password",
    client_id: CONFIG.clientId,
    username,
    password,
    scope: CONFIG.scope,
  });

  let respuesta;
  try {
    respuesta = await fetch(TOKEN_URL, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: cuerpo,
    });
  } catch {
    throw new Error(
      `No se pudo conectar con Keycloak en ${CONFIG.keycloakBase}. Verifica que el contenedor esté arriba.`
    );
  }

  const data = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    if (respuesta.status === 401) throw new Error("Usuario o contraseña incorrectos.");
    if (data.error === "unauthorized_client") {
      throw new Error("El cliente no tiene habilitado Direct Access Grants.");
    }
    throw new Error(data.error_description || data.error || `Error ${respuesta.status} al autenticar.`);
  }

  guardarTokens(data, username);
}

async function refrescarToken() {
  if (!state.tokens?.refresh_token) throw new Error("La sesión expiró. Inicia sesión nuevamente.");

  const respuesta = await fetch(TOKEN_URL, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "refresh_token",
      client_id: CONFIG.clientId,
      refresh_token: state.tokens.refresh_token,
    }),
  });

  if (!respuesta.ok) throw new Error("La sesión expiró. Inicia sesión nuevamente.");
  const data = await respuesta.json();
  guardarTokens(data, state.tokens.username);
}

async function asegurarToken() {
  if (!state.tokens) throw new Error("No hay una sesión activa.");
  if (Date.now() > state.tokens.expires_at - 20_000) {
    await refrescarToken();
  }
}

// ---------------------------------------------------------------------------
// Cliente API
// ---------------------------------------------------------------------------
async function apiFetch(ruta, opciones = {}) {
  const { method = "GET", body, auth = true, reintentar = true } = opciones;
  const headers = { Accept: "application/json" };

  if (auth) {
    await asegurarToken();
    headers.Authorization = `Bearer ${state.tokens.access_token}`;
  }
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const url = `${CONFIG.apiBase}${ruta}`;
  let respuesta;
  try {
    respuesta = await fetch(url, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    return {
      ok: false,
      status: 0,
      data: { error: "RED", mensaje: "No se pudo contactar al backend. ¿Está arriba el contenedor?" },
      url,
      headers: new Headers(),
    };
  }

  const texto = await respuesta.text();
  let data;
  try {
    data = texto ? JSON.parse(texto) : null;
  } catch {
    data = { crudo: texto };
  }

  // Token vencido/invalidado: un refresh silencioso y reintento único.
  if (respuesta.status === 401 && auth && reintentar && state.tokens?.refresh_token) {
    try {
      await refrescarToken();
      return apiFetch(ruta, { ...opciones, reintentar: false });
    } catch {
      /* cae al retorno 401 */
    }
  }

  return { ok: respuesta.ok, status: respuesta.status, data, url, headers: respuesta.headers };
}

// ---------------------------------------------------------------------------
// Render
// ---------------------------------------------------------------------------
function renderPerfil() {
  const { usuario, cuenta } = state.perfil;
  el.dashName.textContent = usuario.nombre || usuario.username;
  el.dashUsername.textContent = `@${usuario.username}`;
  el.dashSaldo.textContent = money(cuenta.saldo);
  el.dashCuenta.textContent = cuenta.numero_cuenta;
  el.dashMoneda.textContent = cuenta.moneda;
  setKcStatus("Keycloak: sesión activa", "success");
}

function renderMovimientos() {
  const movimientos = state.movimientos;
  el.movCount.textContent = `${movimientos.length} movimiento${movimientos.length === 1 ? "" : "s"}`;

  if (!movimientos.length) {
    el.movBody.innerHTML =
      '<tr><td colspan="6" class="empty">Todavía no hay movimientos registrados.</td></tr>';
    return;
  }

  el.movBody.innerHTML = movimientos
    .map((mov) => {
      const esCredito = mov.tipo === "CREDITO";
      const signo = esCredito ? "+" : "−";
      return `
        <tr>
          <td>${escapeHtml(fecha(mov.creado_en))}</td>
          <td><span class="badge ${esCredito ? "badge-credit" : "badge-debit"}">${escapeHtml(mov.tipo)}</span></td>
          <td>${escapeHtml(mov.descripcion)}</td>
          <td><span class="ref" title="${escapeHtml(mov.referencia)}">${escapeHtml(String(mov.referencia).slice(0, 13))}…</span></td>
          <td class="right ${esCredito ? "amount-credit" : "amount-debit"}">${signo} ${money(mov.monto)}</td>
          <td class="right">${money(mov.saldo_resultante)}</td>
        </tr>`;
    })
    .join("");
}

function mostrarConsola(resultado, method, cuerpoEnviado) {
  const status = resultado.status;
  el.consoleStatus.className = `status-chip ${
    status === 0 ? "status-error" : status >= 500 ? "status-error" : status >= 400 ? "status-warn" : "status-ok"
  }`;
  el.consoleStatus.textContent = status === 0 ? "sin conexión" : `${status} ${status >= 200 && status < 300 ? "OK" : ""}`.trim();
  el.consoleUrl.textContent = `${method} ${resultado.url.replace(window.location.origin, "")}`;

  const traceId = resultado.headers?.get?.("x-trace-id") || resultado.data?.trace_id || null;
  const payload = {
    request: { method, path: resultado.url.replace(window.location.origin, ""), body: cuerpoEnviado ?? null },
    response: { status, body: resultado.data },
  };
  if (traceId) payload.trace_id = traceId;
  el.consoleJson.textContent = JSON.stringify(payload, null, 2);
}

// ---------------------------------------------------------------------------
// Carga de datos
// ---------------------------------------------------------------------------
async function cargarDashboard(silencioso = false) {
  const perfil = await apiFetch("/auth/me");
  if (!perfil.ok) {
    const mensaje = perfil.data?.mensaje || perfil.data?.detail || "No se pudo cargar el perfil.";
    throw new Error(mensaje);
  }
  state.perfil = perfil.data;
  renderPerfil();

  const movimientos = await apiFetch("/cuentas/mi-cuenta/movimientos?limite=25");
  if (movimientos.ok) {
    state.movimientos = movimientos.data;
    renderMovimientos();
  }

  if (!silencioso) toast("Datos actualizados", "Saldo e historial sincronizados.", "success", 3000);
}

async function iniciarSesionUI() {
  el.viewLogin.classList.add("hidden");
  el.viewDashboard.classList.remove("hidden");
  try {
    await cargarDashboard(true);
  } catch (error) {
    limpiarSesion();
    toast("Sesión no válida", error.message, "error");
    throw error;
  }
}

// ---------------------------------------------------------------------------
// Handlers
// ---------------------------------------------------------------------------
async function manejarLogin(evento) {
  evento.preventDefault();
  el.loginError.classList.add("hidden");

  const username = el.username.value.trim();
  const password = el.password.value;
  if (!username || !password) {
    el.loginError.textContent = "Ingresa usuario y contraseña.";
    el.loginError.classList.remove("hidden");
    return;
  }

  setBusy(el.loginBtn, true, "Autenticando…");
  try {
    await loginKeycloak(username, password);
    await iniciarSesionUI();
    toast("Bienvenido", `Sesión iniciada como ${username}.`, "success", 3500);
  } catch (error) {
    el.loginError.textContent = error.message;
    el.loginError.classList.remove("hidden");
    setKcStatus("Keycloak: error de autenticación", "danger");
  } finally {
    setBusy(el.loginBtn, false, "Entrar a mi cuenta");
  }
}

function actualizarPreview() {
  const monto = Number(el.monto.value) || 0;
  const esInterbancaria = el.tipo.value === "INTERBANCARIA";
  const comision = esInterbancaria && monto > 0 ? round2(monto * 0.015 + 0.5) : 0;
  el.previewMonto.textContent = money(monto);
  el.previewComision.textContent = money(comision);
  el.previewTotal.textContent = money(round2(monto + comision));
}

async function manejarTransferencia(evento) {
  evento.preventDefault();
  el.transferError.classList.add("hidden");

  const monto = Number(el.monto.value);
  if (!Number.isFinite(monto) || monto <= 0) {
    el.transferError.textContent = "El monto debe ser mayor a cero.";
    el.transferError.classList.remove("hidden");
    return;
  }

  const esFallo = el.simularFallo.checked;
  const saldoAntes = Number(state.perfil?.cuenta?.saldo || 0);
  const ruta = `/transferencias?tipo_transferencia=${encodeURIComponent(el.tipo.value)}&formato_comprobante=digital`;
  const body = {
    cuenta_destino: el.cuentaDestino.value.trim().toUpperCase(),
    monto: monto.toFixed(2),
    descripcion: el.descripcion.value.trim(),
    simular_fallo_destino: esFallo,
  };

  setBusy(el.transferBtn, true, "Procesando…");
  try {
    const resultado = await apiFetch(ruta, { method: "POST", body });
    mostrarConsola(resultado, "POST", body);

    if (resultado.ok) {
      const comprobante = resultado.data;
      toast(
        "Transferencia exitosa",
        `Folio ${comprobante.folio} · comisión ${money(comprobante.comision)} · saldo ${money(comprobante.saldo_origen_resultante)}`,
        "success",
        7000
      );
      el.monto.value = "";
      el.descripcion.value = "";
      el.simularFallo.checked = false;
      actualizarPreview();
      el.transferError.classList.add("hidden");
    } else {
      const mensaje = resultado.data?.mensaje || resultado.data?.detail || "La transferencia falló.";
      el.transferError.textContent = `[${resultado.status}] ${mensaje}`;
      el.transferError.classList.remove("hidden");
      if (resultado.status === 500 && esFallo) {
        toast("Fallo simulado (ACID)", "El backend revirtió la transacción. Verificando saldo…", "warning", 5000);
      } else {
        toast("Transferencia rechazada", mensaje, "error");
      }
    }

    // Siempre se refresca: en el caso de fallo demuestra el ROLLBACK.
    await cargarDashboard(true);

    if (esFallo && resultado.status >= 500) {
      const saldoDespues = Number(state.perfil?.cuenta?.saldo || 0);
      const intacto = Math.abs(saldoDespues - saldoAntes) < 0.001;
      toast(
        intacto ? "ROLLBACK confirmado ✅" : "Saldo modificado ⚠️",
        intacto
          ? `El dinero regresó intacto: ${money(saldoAntes)} → ${money(saldoDespues)}. PostgreSQL revirtió todo el bloque.`
          : `Saldo antes ${money(saldoAntes)} y después ${money(saldoDespues)}. Revisa la transacción.`,
        intacto ? "success" : "error",
        9000
      );
    }
  } catch (error) {
    el.transferError.textContent = error.message;
    el.transferError.classList.remove("hidden");
    toast("Error inesperado", error.message, "error");
  } finally {
    setBusy(el.transferBtn, false, "Transferir ahora");
  }
}

async function probarSinToken() {
  const resultado = await apiFetch("/cuentas/mi-cuenta", { auth: false });
  mostrarConsola(resultado, "GET", null);
  if (resultado.status === 401) {
    toast(
      "401 Unauthorized",
      "La API rechazó la petición sin Bearer token. Revisa el trace_id en Loki/Tempo.",
      "warning",
      6500
    );
  } else {
    toast("Respuesta inesperada", `Se esperaba 401 y llegó ${resultado.status}.`, "error");
  }
}

async function cerrarSesion() {
  const refreshToken = state.tokens?.refresh_token;
  limpiarSesion();
  if (refreshToken) {
    try {
      await fetch(LOGOUT_URL, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({ client_id: CONFIG.clientId, refresh_token: refreshToken }),
      });
    } catch {
      /* logout local es suficiente para la demo */
    }
  }
  toast("Sesión cerrada", "El token local fue eliminado y Keycloak invalidó la sesión.", "info", 4000);
}

function actualizarReloj() {
  el.clock.textContent = new Date().toLocaleTimeString("es-EC", { hour12: false });
}

// ---------------------------------------------------------------------------
// Eventos
// ---------------------------------------------------------------------------
el.loginForm.addEventListener("submit", manejarLogin);

el.togglePassword.addEventListener("click", () => {
  const esPassword = el.password.type === "password";
  el.password.type = esPassword ? "text" : "password";
  el.togglePassword.textContent = esPassword ? "Ocultar" : "Ver";
});

document.querySelectorAll(".credential").forEach((boton) => {
  boton.addEventListener("click", () => {
    el.username.value = boton.dataset.user || "";
    el.password.value = boton.dataset.pass || "";
    el.loginError.classList.add("hidden");
    el.password.focus();
  });
});

el.transferForm.addEventListener("submit", manejarTransferencia);
el.tipo.addEventListener("change", actualizarPreview);
el.monto.addEventListener("input", actualizarPreview);

$("btn-refresh").addEventListener("click", async () => {
  try {
    await cargarDashboard(true);
    toast("Datos actualizados", "Saldo e historial consultados de nuevo.", "success", 3000);
  } catch (error) {
    toast("No se pudo actualizar", error.message, "error");
  }
});

$("btn-no-token").addEventListener("click", probarSinToken);
$("btn-logout").addEventListener("click", cerrarSesion);
$("btn-clear-console").addEventListener("click", () => {
  el.consoleStatus.className = "status-chip status-idle";
  el.consoleStatus.textContent = "sin peticiones";
  el.consoleUrl.textContent = "—";
  el.consoleJson.textContent = '{\n  "tip": "Ejecuta una transferencia o el botón 401 para ver la respuesta."\n}';
});

// ---------------------------------------------------------------------------
// Arranque
// ---------------------------------------------------------------------------
actualizarReloj();
window.setInterval(actualizarReloj, 1000);
actualizarPreview();

if (state.tokens) {
  iniciarSesionUI().catch(() => {
    /* limpiarSesion ya se ejecutó dentro de iniciarSesionUI */
  });
}
