import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CalendarPlus, ChevronLeft, ChevronRight, Plus, Video } from "lucide-react";
import { apiFetch, apiSend } from "./apiClient";
import { addDays, dateKey, defaultSlotInput, startOfWeek } from "./dates";
import { useLocale } from "./localeContext";
import { patientLanguages } from "./translations";
import { useResource } from "./useResource";
import { AppointmentForm } from "./Formularios";
import { Modal, Notice, PageHeading, ResourceState, StatusBadge } from "./Ui";
import { errorText, useCanEdit } from "./permisos";

const HOUR_START = 7;
const HOUR_END = 21;
const SLOT_MINUTES = 30;
const SLOT_HEIGHT = 30; // px por franja de 30 minutos
const ACTIVE = ["pendiente", "confirmada"];
const STATUSES = ["pendiente", "confirmada", "cancelada", "completada"];
const STATUS_KEYS = { pendiente: "pending", confirmada: "confirmed", cancelada: "cancelled", completada: "completed" };
const VIEW_KEY = "anisa-calendar-view";

function minutesOf(fecha) {
  return Number(fecha.slice(11, 13)) * 60 + Number(fecha.slice(14, 16));
}

/** Coloca las citas de un día en carriles para que las que se solapan queden lado a lado. */
function layoutDay(events) {
  const items = events
    .map((ev) => ({ ev, start: minutesOf(ev.fecha), end: minutesOf(ev.fecha) + (ev.duracion_min || 30) }))
    .sort((a, b) => a.start - b.start || b.end - a.end);
  const result = [];
  let cluster = [];
  let clusterEnd = -1;
  const flush = () => {
    const laneEnds = [];
    for (const item of cluster) {
      let lane = laneEnds.findIndex((end) => end <= item.start);
      if (lane < 0) { lane = laneEnds.length; laneEnds.push(item.end); } else laneEnds[lane] = item.end;
      item.lane = lane;
    }
    for (const item of cluster) result.push({ ...item, lanes: laneEnds.length });
    cluster = [];
  };
  for (const item of items) {
    if (cluster.length && item.start >= clusterEnd) flush();
    cluster.push(item);
    clusterEnd = cluster.length === 1 ? item.end : Math.max(clusterEnd, item.end);
  }
  if (cluster.length) flush();
  return result;
}

function readView() {
  try {
    const saved = localStorage.getItem(VIEW_KEY);
    if (["month", "week", "day"].includes(saved)) return saved;
  } catch { /* sin almacenamiento: vista por defecto */ }
  return window.innerWidth < 700 ? "day" : "week";
}

export default function Calendario() {
  const { t, locale } = useLocale();
  const canEdit = useCanEdit();
  const [view, setViewState] = useState(readView);
  const [cursor, setCursor] = useState(() => new Date());
  const [medico, setMedico] = useState("");
  const [estado, setEstado] = useState("");
  const [modal, setModal] = useState(null);
  const [notice, setNotice] = useState(null);
  const dragged = useRef(null);

  function setView(next) {
    setViewState(next);
    try { localStorage.setItem(VIEW_KEY, next); } catch { /* no pasa nada */ }
  }

  let start;
  let length;
  if (view === "month") { start = startOfWeek(new Date(cursor.getFullYear(), cursor.getMonth(), 1)); length = 42; }
  else if (view === "week") { start = startOfWeek(cursor); length = 7; }
  else { start = new Date(cursor.getFullYear(), cursor.getMonth(), cursor.getDate()); length = 1; }
  const days = Array.from({ length }, (_, i) => addDays(start, i));

  const params = new URLSearchParams({ desde: dateKey(days[0]), hasta: dateKey(days[days.length - 1]) });
  if (medico) params.set("medico", medico);
  if (estado) params.set("estado", estado);
  const resource = useResource([`/citas?${params}`, "/citas/medicos"]);
  const data = resource.data ?? (resource.error ? null : resource.previous);
  const appointments = data?.[0] ?? [];
  const medicos = data?.[1] ?? [];
  const byDay = appointments.reduce((map, a) => ({ ...map, [a.fecha.slice(0, 10)]: [...(map[a.fecha.slice(0, 10)] ?? []), a] }), {});

  function shift(direction) {
    setCursor((current) => {
      if (view === "month") return new Date(current.getFullYear(), current.getMonth() + direction, 1);
      return addDays(current, direction * (view === "week" ? 7 : 1));
    });
  }

  async function move(appointment, fecha) {
    if (!appointment || appointment.fecha.slice(0, 16) === fecha) return;
    setNotice(null);
    try {
      await apiSend(`/citas/${appointment.id}`, "PATCH", { fecha });
      setNotice({ tone: "success", text: t("appointmentMoved") });
    } catch (error) {
      setNotice({ tone: "error", text: errorText(error, t) });
    }
    resource.reload();
  }

  const dropProps = (fecha) => canEdit ? {
    onDragOver: (event) => { if (dragged.current) { event.preventDefault(); event.currentTarget.classList.add("drop-target"); } },
    onDragLeave: (event) => event.currentTarget.classList.remove("drop-target"),
    onDrop: (event) => {
      event.preventDefault();
      event.currentTarget.classList.remove("drop-target");
      const appointment = dragged.current;
      dragged.current = null;
      move(appointment, typeof fecha === "function" ? fecha(appointment) : fecha);
    },
  } : {};

  const eventProps = (appointment) => ({
    onClick: () => setModal({ type: "detail", item: appointment }),
    draggable: canEdit && ACTIVE.includes(appointment.estado),
    onDragStart: (event) => { dragged.current = appointment; event.dataTransfer.effectAllowed = "move"; event.dataTransfer.setData("text/plain", String(appointment.id)); },
    onDragEnd: () => { dragged.current = null; },
  });

  const title = view === "month"
    ? new Intl.DateTimeFormat(locale, { month: "long", year: "numeric" }).format(cursor)
    : view === "week"
      ? `${new Intl.DateTimeFormat(locale, { day: "numeric", month: "short" }).format(days[0])} – ${new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", year: "numeric" }).format(days[6])}`
      : new Intl.DateTimeFormat(locale, { weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(cursor);
  const todayKey = dateKey(new Date());
  const openNew = (fecha) => canEdit && setModal({ type: "new", fecha });

  return (
    <>
      <PageHeading title={t("calendar")} description={t("calendarIntro")}>
        {canEdit && <button className="button button-primary" onClick={() => openNew(defaultSlotInput(dateKey(view === "month" ? new Date() : cursor)))}><CalendarPlus size={16} aria-hidden="true" />{t("newAppointment")}</button>}
      </PageHeading>

      <div className="calendar-toolbar">
        <div className="calendar-nav">
          <button className="icon-button" onClick={() => shift(-1)} aria-label={t("previous")}><ChevronLeft className="direction-arrow" size={18} aria-hidden="true" /></button>
          <button className="button button-secondary" onClick={() => setCursor(new Date())}>{t("today")}</button>
          <button className="icon-button" onClick={() => shift(1)} aria-label={t("next")}><ChevronRight className="direction-arrow" size={18} aria-hidden="true" /></button>
          <h2 className="calendar-title" aria-live="polite">{title}</h2>
        </div>
        <div className="calendar-filters">
          <div className="segmented" role="group" aria-label={t("calendarView")}>
            {["month", "week", "day"].map((key) => <button key={key} aria-pressed={view === key} onClick={() => setView(key)}>{t(key)}</button>)}
          </div>
          <label><span className="sr-only">{t("doctor")}</span>
            <select className="field" value={medico} onChange={(e) => setMedico(e.target.value)}>
              <option value="">{t("allSpecialists")}</option>{medicos.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </label>
          <label><span className="sr-only">{t("status")}</span>
            <select className="field" value={estado} onChange={(e) => setEstado(e.target.value)}>
              <option value="">{t("allStatuses")}</option>{STATUSES.map((s) => <option key={s} value={s}>{t(STATUS_KEYS[s])}</option>)}
            </select>
          </label>
        </div>
      </div>

      {notice && <div className="mb-4"><Notice tone={notice.tone}>{notice.text}</Notice></div>}
      {!data ? <ResourceState resource={resource} /> : (
        <div className={`calendar${resource.loading ? " is-loading" : ""}`} aria-busy={resource.loading}>
          {view === "month" ? (
            <div className="month-grid">
              {days.slice(0, 7).map((day) => <div key={day} className="month-weekday">{new Intl.DateTimeFormat(locale, { weekday: "short" }).format(day)}</div>)}
              {days.map((day) => {
                const key = dateKey(day);
                const items = byDay[key] ?? [];
                return (
                  <div key={key} className={`month-cell${day.getMonth() !== cursor.getMonth() ? " outside" : ""}${key === todayKey ? " today" : ""}`}
                    {...dropProps((appointment) => `${key} ${appointment.fecha.slice(11, 16)}`)}
                    onDoubleClick={() => openNew(defaultSlotInput(key))}>
                    <div className="month-cell-head">
                      <button className="day-number" onClick={() => { setCursor(day); setView("day"); }} aria-label={new Intl.DateTimeFormat(locale, { dateStyle: "full" }).format(day)}>{day.getDate()}</button>
                      {canEdit && <button className="cell-add" onClick={() => openNew(defaultSlotInput(key))} aria-label={`${t("newAppointment")} · ${new Intl.DateTimeFormat(locale, { dateStyle: "medium" }).format(day)}`}><Plus size={14} aria-hidden="true" /></button>}
                    </div>
                    {items.slice(0, 3).map((a) => (
                      <button key={a.id} className={`event-chip status-${a.estado}`} {...eventProps(a)}>
                        <span className="event-time">{a.fecha.slice(11, 16)}</span> <span dir="auto">{a.paciente_nombre}</span>
                      </button>
                    ))}
                    {items.length > 3 && <button className="more-link" onClick={() => { setCursor(day); setView("day"); }}>{t("moreCount", { count: items.length - 3 })}</button>}
                  </div>
                );
              })}
            </div>
          ) : (
            <TimeGrid days={days} byDay={byDay} todayKey={todayKey} locale={locale}
              onSlot={(fecha) => openNew(fecha.replace(" ", "T"))} dropProps={dropProps} eventProps={eventProps}
              onDayClick={(day) => { setCursor(day); setView("day"); }} canEdit={canEdit} />
          )}
          <ul className="calendar-legend">{STATUSES.map((s) => <li key={s}><span className={`legend-dot status-${s}`} aria-hidden="true" />{t(STATUS_KEYS[s])}</li>)}</ul>
        </div>
      )}

      {modal?.type === "new" && <AppointmentForm defaults={{ fecha: modal.fecha, medico }} onClose={() => setModal(null)} onSaved={() => { setModal(null); setNotice({ tone: "success", text: t("appointmentSaved") }); resource.reload(); }} />}
      {modal?.type === "edit" && <AppointmentForm appointment={modal.item} onClose={() => setModal(null)} onSaved={() => { setModal(null); setNotice({ tone: "success", text: t("appointmentSaved") }); resource.reload(); }} />}
      {modal?.type === "detail" && (
        <AppointmentDetail appointment={modal.item} canEdit={canEdit} onClose={() => setModal(null)}
          onEdit={() => setModal({ type: "edit", item: modal.item })}
          onChanged={(text) => { setModal(null); setNotice({ tone: "success", text }); resource.reload(); }} />
      )}
    </>
  );
}

function TimeGrid({ days, byDay, todayKey, locale, onSlot, dropProps, eventProps, onDayClick, canEdit }) {
  const slots = Array.from({ length: ((HOUR_END - HOUR_START) * 60) / SLOT_MINUTES }, (_, i) => HOUR_START * 60 + i * SLOT_MINUTES);
  const height = slots.length * SLOT_HEIGHT;
  const label = (minutes) => `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
  return (
    <div className="time-grid-scroll">
      <div className="time-grid" style={{ "--days": days.length }}>
        <div className="tg-corner" />
        {days.map((day) => (
          <button key={dateKey(day)} className={`tg-day-label${dateKey(day) === todayKey ? " today" : ""}`} onClick={() => onDayClick(day)}>
            {new Intl.DateTimeFormat(locale, { weekday: "short", day: "numeric" }).format(day)}
          </button>
        ))}
        <div className="tg-hours" style={{ height }}>
          {slots.filter((m) => m % 60 === 0).map((m) => <span key={m} style={{ top: ((m - HOUR_START * 60) / SLOT_MINUTES) * SLOT_HEIGHT }}>{label(m)}</span>)}
        </div>
        {days.map((day) => {
          const key = dateKey(day);
          return (
            <div key={key} className={`tg-column${key === todayKey ? " today" : ""}`} style={{ height }}>
              {slots.map((m) => (
                <div key={m} className={`tg-slot${m % 60 === 0 ? " hour" : ""}${canEdit ? " clickable" : ""}`} style={{ height: SLOT_HEIGHT }}
                  onClick={() => onSlot(`${key} ${label(m)}`)} {...dropProps(`${key} ${label(m)}`)} />
              ))}
              {layoutDay(byDay[key] ?? []).map(({ ev, start, end, lane, lanes }) => {
                const top = Math.max(0, ((start - HOUR_START * 60) / SLOT_MINUTES) * SLOT_HEIGHT);
                const bottom = Math.min(height, ((end - HOUR_START * 60) / SLOT_MINUTES) * SLOT_HEIGHT);
                return (
                  <button key={ev.id} className={`tg-event status-${ev.estado}${end - start <= 30 ? " short" : ""}`} {...eventProps(ev)}
                    style={{ top, height: Math.max(SLOT_HEIGHT - 2, bottom - top - 2), insetInlineStart: `${(lane / lanes) * 100}%`, width: `calc(${100 / lanes}% - 3px)` }}>
                    <span className="event-time">{ev.fecha.slice(11, 16)}{ev.videoconsulta_id ? " · " : ""}{ev.videoconsulta_id && <Video size={11} aria-hidden="true" />}</span>
                    <span className="event-name" dir="auto">{ev.paciente_nombre}</span>
                    <span className="event-meta">{ev.medico}</span>
                  </button>
                );
              })}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function AppointmentDetail({ appointment, canEdit, onClose, onEdit, onChanged }) {
  const { t, formatDate } = useLocale();
  const navigate = useNavigate();
  const [patient, setPatient] = useState(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  useEffect(() => { apiFetch(`/pacientes/${appointment.paciente_id}`).then(setPatient).catch(() => setPatient(null)); }, [appointment.paciente_id]);
  const active = ACTIVE.includes(appointment.estado);

  async function run(request, text, after) {
    setBusy(true); setError(null);
    try { const result = await request(); if (after) after(result); else onChanged(text); } catch (err) { setError(errorText(err, t)); } finally { setBusy(false); }
  }

  return (
    <Modal title={`${appointment.especialidad} · ${formatDate(appointment.fecha)}`} onClose={onClose}>
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}
      <dl className="detail-list">
        <div><dt>{t("patient")}</dt><dd><Link className="row-link" to={`/pacientes/${appointment.paciente_id}`} dir="auto">{appointment.paciente_nombre}</Link></dd></div>
        {patient && <>
          <div><dt>{t("patientLanguage")}</dt><dd><bdi>{patientLanguages[patient.idioma] ?? patient.idioma}</bdi></dd></div>
          <div><dt>{t("country")}</dt><dd>{patient.pais || "—"}</dd></div>
          <div><dt>{t("insurer")}</dt><dd>{patient.aseguradora || "—"}</dd></div>
          <div><dt>{t("phone")}</dt><dd dir="ltr">{patient.telefono || "—"}</dd></div>
        </>}
        <div><dt>{t("dateTime")}</dt><dd>{formatDate(appointment.fecha)} · {appointment.duracion_min} min</dd></div>
        <div><dt>{t("doctor")}</dt><dd>{appointment.medico}</dd></div>
        <div><dt>{t("status")}</dt><dd><StatusBadge status={appointment.estado} /></dd></div>
        {appointment.notas && <div><dt>{t("notes")}</dt><dd className="message-text" dir="auto">{appointment.notas}</dd></div>}
      </dl>
      {confirmCancel ? (
        <div className="action-editor !px-0 !bg-transparent">
          <p className="font-semibold flex-1">{t("cancelQuestion")}</p>
          <button className="button button-danger" disabled={busy} onClick={() => run(() => apiSend(`/citas/${appointment.id}/cancelar`, "POST"), t("appointmentCancelled"))}>{t(busy ? "saving" : "confirmCancel")}</button>
          <button className="button button-secondary" disabled={busy} onClick={() => setConfirmCancel(false)}>{t("keepAppointment")}</button>
        </div>
      ) : (
        <div className="form-actions wrap">
          <Link className="button button-secondary" to={`/pacientes/${appointment.paciente_id}`}>{t("viewRecord")}</Link>
          {appointment.videoconsulta_id && <Link className="button button-secondary" to={`/videoconsultas/${appointment.videoconsulta_id}`}><Video size={16} aria-hidden="true" />{t("joinRoom")}</Link>}
          {canEdit && active && <>
            {!appointment.videoconsulta_id && <button className="button button-secondary" disabled={busy} onClick={() => run(() => apiSend("/videoconsultas", "POST", { cita_id: appointment.id }), null, (video) => navigate(`/videoconsultas/${video.id}`))}><Video size={16} aria-hidden="true" />{t("newVideo")}</button>}
            {appointment.estado === "pendiente" && <button className="button button-secondary" disabled={busy} onClick={() => run(() => apiSend(`/citas/${appointment.id}`, "PATCH", { estado: "confirmada" }), t("appointmentSaved"))}>{t("confirmAppointment")}</button>}
            <button className="button button-secondary" onClick={onEdit}>{t("edit")}</button>
            <button className="button button-danger" onClick={() => setConfirmCancel(true)}>{t("cancelAppointment")}</button>
          </>}
        </div>
      )}
    </Modal>
  );
}

