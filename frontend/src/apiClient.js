const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

export function getToken() {
  return localStorage.getItem("token");
}

export function logout() {
  localStorage.removeItem("token");
}

export async function login(email, password) {
  const cuerpo = new URLSearchParams();
  cuerpo.append("username", email);
  cuerpo.append("password", password);

  const respuesta = await fetch(`${API_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: cuerpo,
  });

  if (!respuesta.ok) {
    const error = new Error("Login failed");
    error.status = respuesta.status;
    throw error;
  }
  const datos = await respuesta.json();
  localStorage.setItem("token", datos.access_token);
}

export async function apiFetch(ruta, opciones = {}) {
  const respuesta = await fetch(`${API_URL}${ruta}`, {
    ...opciones,
    headers: {
      ...opciones.headers,
      Authorization: `Bearer ${getToken()}`,
    },
  });

  if (respuesta.status === 401) {
    logout();
    window.location.reload();
    return null;
  }

  if (!respuesta.ok) {
    const error = new Error(`Error ${respuesta.status} llamando a ${ruta}`);
    error.status = respuesta.status;
    // FastAPI devuelve el motivo en `detail`: una lista de campos inválidos (422 de Pydantic)
    // o {codigo, mensaje} para los errores de negocio (conflicto de agenda, paciente de baja…).
    try {
      error.detail = (await respuesta.json()).detail;
    } catch {
      error.detail = null;
    }
    throw error;
  }

  return respuesta.json();
}

/** Envía un cuerpo JSON (POST, PUT o PATCH). */
export function apiSend(ruta, method, datos = {}) {
  return apiFetch(ruta, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(datos),
  });
}

/**
 * Campos con error en una respuesta 422: { nombre_del_campo: "required" | "invalid" }.
 * Se devuelve un tipo y no el texto de Pydantic (en inglés) para mostrarlo traducido.
 */
export function fieldErrors(error) {
  if (error?.status !== 422 || !Array.isArray(error.detail)) return {};
  return Object.fromEntries(error.detail.map((item) => {
    const loc = item.loc ?? [];
    // ["body", "lineas", 0, "concepto"] → "lineas" (el formulario marca el bloque entero)
    const field = loc.length > 1 ? String(loc[1]) : "form";
    const empty = item.input === null || item.input === undefined || item.input === "";
    return [field, item.type === "missing" || empty ? "required" : "invalid"];
  }));
}
