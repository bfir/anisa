// Fechas en hora local. La API usa texto: "AAAA-MM-DD" y "AAAA-MM-DD HH:MM".
export const pad = (n) => String(n).padStart(2, "0");
export const dateKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const toApiDateTime = (d) => `${dateKey(d)} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
export const parseApi = (s) => new Date(s.length === 10 ? `${s}T00:00:00` : s.slice(0, 16).replace(" ", "T"));
export const toInputDateTime = (s) => (s ? s.slice(0, 16).replace(" ", "T") : "");
export const todayKey = () => dateKey(new Date());
export function addDays(d, n) {
  const x = new Date(d);
  x.setDate(x.getDate() + n);
  return x;
}
/** Lunes de la semana de `d` (la semana empieza en lunes en todos los idiomas de la app). */
export function startOfWeek(d) {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  return addDays(x, -((x.getDay() + 6) % 7));
}
/** Próxima hora en punto, en formato de <input type="datetime-local">. */
export function nextHourInput() {
  const d = new Date();
  d.setHours(d.getHours() + 1, 0, 0, 0);
  return toInputDateTime(toApiDateTime(d));
}

/** Hora propuesta para una cita nueva el día `key` (AAAA-MM-DD): las 9:00 si aún no han pasado; si no, la próxima hora en punto. */
export function defaultSlotInput(key) {
  const nine = `${key}T09:00`;
  return new Date(nine) > new Date() ? nine : nextHourInput();
}
