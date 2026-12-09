import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Bot, CalendarPlus, Video } from "lucide-react";
import { apiFetch } from "./apiClient";
import { dateKey } from "./dates";
import { useUsuario } from "./usuarioContext";
import { useLocale } from "./localeContext";
import { useResource } from "./useResource";
import { useBuzonResumen } from "./useBuzon";
import { AppointmentStatus, EmptyState, PageHeading, ResourceState } from "./Ui";

/** Carga opcional: si falla (p. ej. el buzón aún no existe en la API), la sección no se muestra. */
function useOptional(path) {
  const [data, setData] = useState(null);
  useEffect(() => {
    let active = true;
    apiFetch(path).then((value) => active && setData(value)).catch(() => active && setData(null));
    return () => { active = false; };
  }, [path]);
  return data;
}

export default function Inicio() {
  const user = useUsuario();
  const { t, formatDate, currency, number, locale } = useLocale();
  const resource = useResource(["/citas/proximas?dias=1", "/citas/proximas?dias=7", "/facturas?estado=pendiente"]);
  const inbox = useBuzonResumen();
  const mails = useOptional("/buzon?carpeta=entrada");
  const actions = useOptional("/agente/acciones");
  if (resource.loading || resource.error) return <ResourceState resource={resource} />;

  const [today, week, payments] = resource.data;
  const total = payments.reduce((sum, payment) => sum + payment.total, 0);
  const oldest = payments.reduce((min, payment) => (!min || payment.fecha_emision < min ? payment.fecha_emision : min), null);
  const videos = week.filter((item) => item.videoconsulta_id).length;
  const pendingToday = today.filter((item) => item.estado === "pendiente").length;
  const pendingActions = (actions ?? []).filter((action) => action.estado === "pendiente");
  const hour = new Date().getHours();
  const greeting = t(hour < 12 ? "morning" : hour < 20 ? "afternoon" : "evening");
  const date = new Intl.DateTimeFormat(locale, { weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(new Date());
  const days = Array.from({ length: 7 }, (_, index) => {
    const value = new Date();
    value.setHours(0, 0, 0, 0);
    value.setDate(value.getDate() + index);
    const key = dateKey(value);
    return { value, count: week.filter((item) => item.fecha.startsWith(key)).length };
  });
  const maxCount = Math.max(1, ...days.map((day) => day.count));
  const summary = [
    t("summaryAppointments", { count: number(today.length) }),
    inbox?.sin_leer ? t("summaryInbox", { count: number(inbox.sin_leer) }) : null,
    pendingActions.length ? t("summaryActions", { count: number(pendingActions.length) }) : null,
  ].filter(Boolean).join(" · ");

  return (
    <>
      <PageHeading title={`${greeting}, ${user?.nombre?.split(" ")[0] ?? "…"}`} description={<><span className="capitalize-first">{date}</span>. {summary}</>}>
        <Link to="/citas" className="button button-primary"><CalendarPlus size={16} aria-hidden="true" />{t("viewAppointments")}</Link>
      </PageHeading>

      <section className="metric-strip" aria-label={t("daySummary")}>
        <div className="metric"><p className="metric-label">{t("todayAppointments")}</p><p className="metric-value">{number(today.length)}</p><p className="meta">{t("pendingToConfirm", { count: number(pendingToday) })}</p></div>
        <div className="metric"><p className="metric-label">{t("weekAppointments")}</p><p className="metric-value">{number(week.length)}</p><p className="meta">{t("videoCount", { count: number(videos) })}</p></div>
        <div className="metric"><p className="metric-label">{t("totalOutstanding")}</p><p className="metric-value">{currency(total)}</p><p className="meta">{t("paymentCount", { count: number(payments.length) })}{oldest ? ` · ${t("oldestFrom", { date: formatDate(oldest, { month: "long", year: "numeric" }) })}` : ""}</p></div>
        {inbox && <div className="metric"><p className="metric-label">{t("inbox")}</p><p className="metric-value">{number(inbox.sin_leer)}</p><p className="meta">{t("unreadMails")}</p></div>}
      </section>

      <div className="dashboard-grid">
        <section className="panel">
          <div className="panel-heading"><h2>{t("nextAppointments")}</h2><Link to="/citas" className="text-link">{t("openCalendar")}<ArrowRight className="direction-arrow" size={15} aria-hidden="true" /></Link></div>
          {today.length === 0 ? <EmptyState>{t("noTodayAppointments")}</EmptyState> : (
            <ol className="today-list">
              {today.map((appointment) => (
                <li className="today-row" key={appointment.id}>
                  <time className="appointment-time" dateTime={appointment.fecha}>{formatDate(appointment.fecha, { hour: "2-digit", minute: "2-digit" })}</time>
                  <div className="min-w-0 flex-1">
                    <Link to={`/pacientes/${appointment.paciente_id}`} className="today-name" dir="auto">{appointment.paciente_nombre}</Link>
                    <p className="meta truncate">{appointment.especialidad} · {appointment.medico}{appointment.videoconsulta_id ? ` · ${t("videoCall")}` : ""}</p>
                  </div>
                  {appointment.videoconsulta_id
                    ? <Link to={`/videoconsultas/${appointment.videoconsulta_id}`} className="status status-accent"><Video size={12} aria-hidden="true" /> {t("joinRoom")}</Link>
                    : <AppointmentStatus status={appointment.estado} />}
                </li>
              ))}
            </ol>
          )}
          <div className="panel-body week-schedule">
            <div className="flex justify-between gap-4"><p className="text-sm font-medium">{t("weekActivity")}</p><p className="meta">{t("appointmentCount", { count: number(week.length) })}</p></div>
            <div className="week-bars">
              {days.map(({ value, count }, index) => (
                <div key={value.toISOString()} className={`week-bar${index === 0 ? " today" : ""}`}>
                  <span className="sr-only">{formatDate(dateKey(value), { weekday: "long", day: "numeric" })}: {t("appointmentCount", { count: number(count) })}</span>
                  <span aria-hidden="true">{count ? number(count) : ""}</span>
                  <span className="bar" aria-hidden="true" style={{ height: `${(count / maxCount) * 70}%` }} />
                  <span aria-hidden="true">{new Intl.DateTimeFormat(locale, { weekday: "short" }).format(value)} {number(value.getDate())}</span>
                </div>
              ))}
            </div>
          </div>
        </section>

        <div className="space-y-5">
          {mails && (
            <section className="panel">
              <div className="panel-heading"><h2>{t("inbox")}</h2><Link to="/buzon" className="text-link">{t("openInbox")}<ArrowRight className="direction-arrow" size={15} aria-hidden="true" /></Link></div>
              {mails.length === 0 ? <EmptyState>{t("inboxEmpty")}</EmptyState> : (
                <ul className="mini-list">
                  {mails.slice(0, 3).map((mail) => (
                    <li key={mail.id}>
                      <Link to={`/buzon?correo=${mail.id}`} className="mini-row">
                        <span className="flex justify-between gap-3"><span className={`truncate ${mail.estado === "nuevo" ? "font-semibold" : ""}`} dir="auto">{mail.remitente_nombre || mail.remitente_email}</span><span className="meta shrink-0">{formatDate(mail.recibido_en, { hour: "2-digit", minute: "2-digit", day: "numeric", month: "short" })}</span></span>
                        <span className="meta truncate" dir="auto">{mail.asunto || mail.extracto}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
          <section className="panel">
            <div className="panel-heading"><h2>{t("outstanding")}</h2><Link to="/facturacion" className="text-link">{t("allPayments")}<ArrowRight className="direction-arrow" size={15} aria-hidden="true" /></Link></div>
            {payments.length === 0 ? <EmptyState>{t("noPayments")}</EmptyState> : (
              <ul className="mini-list">
                {payments.slice(0, 3).map((payment) => (
                  <li key={payment.id}>
                    <Link to={`/facturas/${payment.id}`} className="mini-row">
                      <span className="flex justify-between gap-3"><span className="truncate" dir="auto">{payment.paciente_nombre}</span><span className="font-medium tabular-nums shrink-0">{currency(payment.total)}</span></span>
                      <span className="meta truncate">{payment.numero} · {payment.concepto}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="panel panel-body pt-5">
            <h2>{pendingActions.length ? t("pendingApprovals") : t("assistantIntro")}</h2>
            <p className="muted text-sm mt-2">{pendingActions.length ? t("pendingApprovalsText", { count: number(pendingActions.length) }) : t("assistantSummary")}</p>
            <Link to="/asistente" className={`button ${pendingActions.length ? "button-ink" : "button-secondary"} mt-4`}><Bot size={16} aria-hidden="true" />{pendingActions.length ? t("reviewApprovals") : t("askAssistant")}</Link>
          </section>
        </div>
      </div>
    </>
  );
}
