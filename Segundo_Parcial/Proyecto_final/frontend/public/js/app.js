/* =========================================================================
   NovaPay · Lógica del panel (JS limpio, sin frameworks)
   - Login / refresh / logout contra Keycloak (OIDC direct grant)
   - Consumo de la API mediante /api (proxy Nginx)
   - Interfaz bancaria limpia + Modo Demo para la defensa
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
  keycloakBase: (
    PARAMS.get("kc") ||
    window.localStorage.getItem("novapay.kc") ||
    "http://localhost:8080"
  ).replace(/\/+$/, ""),
  realm: "fintech",
  clientId: "fintech-frontend",
  apiBase: "/api/v1",
  scope: "openid profile email",
});

const TOKEN_KEY = "novapay.tokens";
const TOKEN_URL = `${CONFIG.keycloakBase}/realms/${CONFIG.realm}/protocol/openid-connect/token`;
const LOGOUT_URL = `${CONFIG.keycloakBase}/realms/${CONFIG.realm}/protocol/openid-connect/logout`;

const LIMITE_DIARIO = 5000;

// ---------------------------------------------------------------------------
// Estado
// ---------------------------------------------------------------------------
const state = {
  tokens: leerTokensGuardados(),
  perfil: null,
  movimientos: [],
  cargando: false,
  demoAbierto: false,
  rutas: [],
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

  demoToggle: $("demo-toggle"),
  demoAccounts: $("demo-accounts"),

  dashName: $("dash-name"),
  dashUsername: $("dash-username"),
  dashSaldo: $("dash-saldo"),
  dashCuenta: $("dash-cuenta"),
  dashMoneda: $("dash-moneda"),
  monthLabel: $("month-label"),
  statIngresos: $("stat-ingresos"),
  statEgresos: $("stat-egresos"),
  limitDisponible: $("limit-disponible"),
  limitBar: $("limit-bar"),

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

  btnDemoToggle: $("btn-demo-toggle"),
  demoPanel: $("demo-panel"),
  demoBackdrop: $("demo-backdrop"),
  demoClose: $("btn-demo-close"),

  consoleStatus: $("console-status"),
  consoleUrl: $("console-url"),
  consoleJson: $("console-json"),
  consoleRoutes: $("console-routes"),
  toastContainer: $("toast-container"),
};

// ---------------------------------------------------------------------------
// Utilidades
// ---------------------------------------------------------------------------
const money = (valor) =>
  new Intl.NumberFormat("es-EC", { style: "currency", currency: "USD" }).format(
    Number(valor) || 0
  );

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

function capitalizar(texto) {
  if (!texto) return "";
  return texto.charAt(0).toUpperCase() + texto.slice(1);
}

// [AUTENTICACIÓN] Solo decodifica el JWT para leer el username; la validación real es del backend.
function decodificarJwt(token) {
  try {
    const base64 = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const binario = atob(
      base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "=")
    );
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

// [AUTENTICACIÓN] Guarda los tokens en sessionStorage (se borran al cerrar la pestaña).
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

function setKcStatus(texto, tipo) {
  el.kcStatus.className = `pill pill-${tipo}`;
  el.kcStatus.innerHTML = `<span class="dot"></span> ${escapeHtml(texto)}`;
}

function setSessionStatus(activa) {
  if (activa) {
    setKcStatus("Sesión activa", "success");
  } else {
    setKcStatus("Desconectado", "muted");
  }
}

function limpiarSesion() {
  state.tokens = null;
  state.perfil = null;
  state.movimientos = [];
  state.rutas = [];
  window.sessionStorage.removeItem(TOKEN_KEY);

  el.viewDashboard.classList.add("hidden");
  el.viewLogin.classList.remove("hidden");
  el.password.value = "";
  el.loginError.classList.add("hidden");

  el.btnDemoToggle.classList.add("hidden");
  el.btnDemoToggle.setAttribute("aria-pressed", "false");
  cerrarDemo();

  setSessionStatus(false);
  el.movBody.innerHTML =
    '<tr><td colspan="6" class="empty">Inicia sesión para ver tus movimientos.</td></tr>';
  el.movCount.textContent = "0 movimientos";
  el.statIngresos.textContent = money(0);
  el.statEgresos.textContent = money(0);
  el.limitDisponible.textContent = money(LIMITE_DIARIO);
  el.limitBar.style.width = "0%";
  el.transferError.classList.add("hidden");
}

// Los botones son solo texto: se actualiza su etiqueta y estado deshabilitado.
function setBusy(boton, ocupado, etiqueta) {
  boton.disabled = ocupado;
  if (etiqueta) boton.textContent = etiqueta;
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
// Modo Demo (drawer)
// ---------------------------------------------------------------------------
function abrirDemo() {
  if (!state.tokens) return;
  state.demoAbierto = true;
  el.demoPanel.classList.add("open");
  el.demoBackdrop.classList.add("open");
  el.demoPanel.setAttribute("aria-hidden", "false");
  el.demoBackdrop.setAttribute("aria-hidden", "false");
  el.btnDemoToggle.setAttribute("aria-pressed", "true");
  el.demoClose.focus({ preventScroll: true });
}

function cerrarDemo() {
  if (!state.demoAbierto) return;
  state.demoAbierto = false;
  el.demoPanel.classList.remove("open");
  el.demoBackdrop.classList.remove("open");
  el.demoPanel.setAttribute("aria-hidden", "true");
  el.demoBackdrop.setAttribute("aria-hidden", "true");
  el.btnDemoToggle.setAttribute("aria-pressed", "false");
}

function alternarDemo() {
  if (state.demoAbierto) cerrarDemo();
  else abrirDemo();
}

function alternarCuentasDemo() {
  const abrir = el.demoAccounts.classList.contains("hidden");
  el.demoAccounts.classList.toggle("hidden", !abrir);
  el.demoToggle.setAttribute("aria-expanded", String(abrir));
}

// ---------------------------------------------------------------------------
// Keycloak
// ---------------------------------------------------------------------------
// [AUTENTICACIÓN] Password grant contra Keycloak (Direct Access Grants, solo demo local).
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
      "No pudimos conectar con el servicio de acceso. Inténtalo nuevamente en unos segundos."
    );
  }

  const data = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    if (respuesta.status === 401) throw new Error("Usuario o contraseña incorrectos.");
    if (data.error === "unauthorized_client") {
      throw new Error("El acceso para esta aplicación no está habilitado.");
    }
    throw new Error(
      data.error_description || data.error || `No se pudo iniciar sesión (${respuesta.status}).`
    );
  }

  guardarTokens(data, username);
}

// [AUTENTICACIÓN] Renueva el access token con el refresh token, sin pedir contraseña.
async function refrescarToken() {
  if (!state.tokens?.refresh_token) {
    throw new Error("La sesión expiró. Inicia sesión nuevamente.");
  }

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
    // [AUTENTICACIÓN] Adjunta el Bearer en cada llamada a la API.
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
      data: {
        error: "RED",
        mensaje: "No se pudo contactar al servicio. Verifica que el sistema esté disponible.",
      },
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

  return {
    ok: respuesta.ok,
    status: respuesta.status,
    data,
    url,
    headers: respuesta.headers,
  };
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
  setSessionStatus(true);
}

function actualizarResumen() {
  const ahora = new Date();
  const mismoMes = (valor) => {
    const f = new Date(valor);
    return (
      !Number.isNaN(f.getTime()) &&
      f.getMonth() === ahora.getMonth() &&
      f.getFullYear() === ahora.getFullYear()
    );
  };
  const mismoDia = (valor) => {
    const f = new Date(valor);
    return (
      !Number.isNaN(f.getTime()) &&
      f.getDate() === ahora.getDate() &&
      f.getMonth() === ahora.getMonth() &&
      f.getFullYear() === ahora.getFullYear()
    );
  };

  const delMes = state.movimientos.filter((mov) => mismoMes(mov.creado_en));
  const ingresos = delMes
    .filter((mov) => mov.tipo === "CREDITO")
    .reduce((total, mov) => total + Number(mov.monto || 0), 0);
  const egresos = delMes
    .filter((mov) => mov.tipo === "DEBITO")
    .reduce((total, mov) => total + Number(mov.monto || 0), 0);

  const egresosHoy = state.movimientos
    .filter((mov) => mov.tipo === "DEBITO" && mismoDia(mov.creado_en))
    .reduce((total, mov) => total + Number(mov.monto || 0), 0);
  const disponible = Math.max(0, LIMITE_DIARIO - egresosHoy);

  el.statIngresos.textContent = money(ingresos);
  el.statEgresos.textContent = money(egresos);
  el.limitDisponible.textContent = money(disponible);
  el.limitBar.style.width = `${Math.min(100, (egresosHoy / LIMITE_DIARIO) * 100)}%`;

  const etiquetaMes = new Intl.DateTimeFormat("es-EC", {
    month: "long",
    year: "numeric",
  }).format(ahora);
  el.monthLabel.textContent = capitalizar(etiquetaMes);
}

function renderMovimientos() {
  const movimientos = state.movimientos;
  el.movCount.textContent = `${movimientos.length} movimiento${
    movimientos.length === 1 ? "" : "s"
  }`;

  if (!movimientos.length) {
    el.movBody.innerHTML =
      '<tr><td colspan="6" class="empty">Todavía no hay movimientos registrados.</td></tr>';
    actualizarResumen();
    return;
  }

  el.movBody.innerHTML = movimientos
    .map((mov) => {
      const esCredito = mov.tipo === "CREDITO";
      const signo = esCredito ? "+" : "−";
      return `
        <tr>
          <td>${escapeHtml(fecha(mov.creado_en))}</td>
          <td><span class="badge ${esCredito ? "badge-credit" : "badge-debit"}">${escapeHtml(
            mov.tipo
          )}</span></td>
          <td>${escapeHtml(mov.descripcion)}</td>
          <td><span class="ref" title="${escapeHtml(mov.referencia)}">${escapeHtml(
            String(mov.referencia).slice(0, 13)
          )}…</span></td>
          <td class="right ${esCredito ? "amount-credit" : "amount-debit"}">${signo} ${money(
            mov.monto
          )}</td>
          <td class="right">${money(mov.saldo_resultante)}</td>
        </tr>`;
    })
    .join("");

  actualizarResumen();
}

function renderRutas() {
  if (!state.rutas.length) {
    el.consoleRoutes.innerHTML =
      '<li class="route-empty">Sin rutas ejecutadas.</li>';
    return;
  }

  el.consoleRoutes.innerHTML = state.rutas
    .map((ruta) => {
      const clase =
        ruta.status === 0 || ruta.status >= 500
          ? "error"
          : ruta.status >= 400
            ? "warn"
            : "ok";
      const etiqueta = ruta.status === 0 ? "RED" : String(ruta.status);
      return `
        <li>
          <span class="route-method">${escapeHtml(ruta.method)}</span>
          <code title="${escapeHtml(ruta.path)}">${escapeHtml(ruta.path)}</code>
          <span class="route-status ${clase}">${escapeHtml(etiqueta)}</span>
        </li>`;
    })
    .join("");
}

function mostrarConsola(resultado, method, cuerpoEnviado) {
  const status = resultado.status;
  const path = resultado.url.replace(window.location.origin, "");

  el.consoleStatus.className = `status-chip ${
    status === 0
      ? "status-error"
      : status >= 500
        ? "status-error"
        : status >= 400
          ? "status-warn"
          : "status-ok"
  }`;
  el.consoleStatus.textContent =
    status === 0
      ? "sin conexión"
      : `${status} ${status >= 200 && status < 300 ? "OK" : ""}`.trim();
  el.consoleUrl.textContent = `${method} ${path}`;

  const traceId =
    resultado.headers?.get?.("x-trace-id") || resultado.data?.trace_id || null;
  const payload = {
    request: { method, path, body: cuerpoEnviado ?? null },
    response: { status, body: resultado.data },
  };
  if (traceId) payload.trace_id = traceId;
  el.consoleJson.textContent = JSON.stringify(payload, null, 2);

  state.rutas.unshift({ method, path, status });
  state.rutas = state.rutas.slice(0, 6);
  renderRutas();
}

// ---------------------------------------------------------------------------
// Carga de datos
// ---------------------------------------------------------------------------
async function cargarDashboard(silencioso = false) {
  const perfil = await apiFetch("/auth/me");
  if (!perfil.ok) {
    const mensaje =
      perfil.data?.mensaje || perfil.data?.detail || "No se pudo cargar tu información.";
    throw new Error(mensaje);
  }
  state.perfil = perfil.data;
  renderPerfil();

  const movimientos = await apiFetch("/cuentas/mi-cuenta/movimientos?limite=25");
  if (movimientos.ok) {
    state.movimientos = movimientos.data;
    renderMovimientos();
  }

  if (!silencioso) {
    toast("Datos actualizados", "Tu saldo e historial están al día.", "success", 3000);
  }
}

async function iniciarSesionUI() {
  el.viewLogin.classList.add("hidden");
  el.viewDashboard.classList.remove("hidden");
  el.btnDemoToggle.classList.remove("hidden");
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

  setBusy(el.loginBtn, true, "Ingresando…");
  try {
    await loginKeycloak(username, password);
    await iniciarSesionUI();
    toast("Bienvenido a NovaPay", `Has iniciado sesión como @${username}.`, "success", 3500);
  } catch (error) {
    el.loginError.textContent = error.message;
    el.loginError.classList.remove("hidden");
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
  const ruta = `/transferencias?tipo_transferencia=${encodeURIComponent(
    el.tipo.value
  )}&formato_comprobante=digital`;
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
        `Enviaste ${money(comprobante.monto)} · folio ${comprobante.folio}`,
        "success",
        7000
      );
      el.monto.value = "";
      el.descripcion.value = "";
      el.simularFallo.checked = false;
      actualizarPreview();
      el.transferError.classList.add("hidden");
    } else {
      const mensaje =
        resultado.data?.mensaje || resultado.data?.detail || "La transferencia no se pudo completar.";
      el.transferError.textContent = `[${resultado.status}] ${mensaje}`;
      el.transferError.classList.remove("hidden");
      if (resultado.status === 500 && esFallo) {
        toast(
          "Fallo simulado",
          "La operación se revirtió. Verificando que el saldo siga intacto…",
          "warning",
          5000
        );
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
        intacto ? "ROLLBACK confirmado" : "Saldo modificado",
        intacto
          ? `El dinero regresó intacto: ${money(saldoAntes)} → ${money(saldoDespues)}.`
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
      "La petición sin token fue rechazada. Revisa el trace_id en la consola.",
      "warning",
      6500
    );
  } else {
    toast("Respuesta inesperada", `Se esperaba 401 y llegó ${resultado.status}.`, "error");
  }
}

// [AUTENTICACIÓN] Logout: limpia tokens locales y revoca la sesión en Keycloak.
async function cerrarSesion() {
  const refreshToken = state.tokens?.refresh_token;
  limpiarSesion();
  if (refreshToken) {
    try {
      await fetch(LOGOUT_URL, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({
          client_id: CONFIG.clientId,
          refresh_token: refreshToken,
        }),
      });
    } catch {
      /* logout local es suficiente para la demo */
    }
  }
  toast("Sesión cerrada", "Tu sesión se cerró correctamente.", "info", 4000);
}

function actualizarReloj() {
  el.clock.textContent = new Date().toLocaleTimeString("es-EC", { hour12: false });
}

function limpiarConsola() {
  state.rutas = [];
  el.consoleStatus.className = "status-chip status-idle";
  el.consoleStatus.textContent = "sin peticiones";
  el.consoleUrl.textContent = "—";
  el.consoleJson.textContent =
    '{\n  "tip": "Activa Modo Demo y ejecuta una petición para inspeccionar la respuesta."\n}';
  renderRutas();
}

// ---------------------------------------------------------------------------
// Eventos
// ---------------------------------------------------------------------------
el.loginForm.addEventListener("submit", manejarLogin);

el.togglePassword.addEventListener("click", () => {
  const esPassword = el.password.type === "password";
  el.password.type = esPassword ? "text" : "password";
  el.togglePassword.textContent = esPassword ? "Ocultar" : "Ver";
  el.togglePassword.setAttribute(
    "aria-label",
    esPassword ? "Ocultar contraseña" : "Mostrar contraseña"
  );
});

el.demoToggle.addEventListener("click", alternarCuentasDemo);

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
    toast("Datos actualizados", "Tu saldo e historial están al día.", "success", 3000);
  } catch (error) {
    toast("No se pudo actualizar", error.message, "error");
  }
});

$("btn-logout").addEventListener("click", cerrarSesion);

el.btnDemoToggle.addEventListener("click", alternarDemo);
el.demoClose.addEventListener("click", cerrarDemo);
el.demoBackdrop.addEventListener("click", cerrarDemo);
document.addEventListener("keydown", (evento) => {
  if (evento.key === "Escape" && state.demoAbierto) cerrarDemo();
});

$("btn-no-token").addEventListener("click", probarSinToken);
$("btn-clear-console").addEventListener("click", limpiarConsola);

// ---------------------------------------------------------------------------
// Arranque
// ---------------------------------------------------------------------------
actualizarReloj();
window.setInterval(actualizarReloj, 1000);
actualizarPreview();
actualizarResumen();
renderRutas();

if (state.tokens) {
  iniciarSesionUI().catch(() => {
    /* limpiarSesion ya se ejecutó dentro de iniciarSesionUI */
  });
}
