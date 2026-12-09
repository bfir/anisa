import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, FileText, Pencil, Pill, Plus, Sparkles, Video } from "lucide-react";
import { apiSend } from "./apiClient";
import { useLocale } from "./localeContext";
import { patientLanguages } from "./translations";
import { useResource } from "./useResource";
import {
  AppointmentForm, ConsultationForm, DepositForm, InvoiceForm, MedicationForm, PatientForm, ReportForm, VideoForm,
} from "./Formularios";
import { EmptyState, Modal, Notice, ResourceState, StatusBadge } from "./Ui";
import { errorText, useCanEdit } from "./permisos";

const TABS = [
  ["datos", "tabSummary"], ["citas", "appointments"], ["consultas", "consultations"], ["medicacion", "medication"],
  ["informes", "medicalReports"], ["fianzas", "deposits"], ["facturas", "invoices"], ["videoconsultas", "videoCalls"],
  ["mensajes", "messages"],
];
const ACTIVE = ["pendiente", "confirmada"];

export function ConfirmModal({ title, text, confirmLabel, onConfirm, onClose, danger = true }) {
  const { t } = useLocale();
  const [busy, setBusy] = useState(false);
  return (
    <Modal title={title} onClose={onClose}>
      <p className="mb-6">{text}</p>
      <div className="form-actions">
        <button className="button button-secondary" onClick={onClose} disabled={busy}>{t("back")}</button>
        <button className={`button ${danger ? "button-danger" : "button-primary"}`} disabled={busy}
          onClick={async () => { setBusy(true); try { await onConfirm(); } finally { setBusy(false); } }}>{t(busy ? "saving" : confirmLabel)}</button>
      </div>
    </Modal>
  );
}

function SectionHeader({ title, action }) {
  return <div className="section-header"><h2>{title}</h2>{action}</div>;
}

export default function PacienteFicha() {
  const { id } = useParams();
  const { t, formatDate, currency, language } = useLocale();
  const canEdit = useCanEdit();
  const resource = useResource([`/pacientes/${id}/ficha`]);
  const [tab, setTab] = useState("datos");
  const [modal, setModal] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(null);

  // Mientras se recarga tras guardar, se sigue mostrando la ficha anterior (sin parpadeo).
  const previous = resource.previous?.[0];
  const ficha = resource.data?.[0] ?? (!resource.error && String(previous?.paciente.id) === id ? previous : null);
  if (!ficha) return <><BackLink /><ResourceState resource={resource} /></>;

  const patient = ficha.paciente;
  const editable = canEdit && patient.activo;
  const close = () => setModal(null);
  function saved(key = "savedOk") {
    setModal(null); setNotice({ tone: "success", text: t(key) }); resource.reload();
  }
  async function act(key, request, successKey) {
    setBusy(key); setNotice(null);
    try { await request(); saved(successKey); } catch (error) { setNotice({ tone: "error", text: errorText(error, t) }); setModal(null); } finally { setBusy(null); }
  }
  const addButton = (label, open) => editable && <button className="button button-secondary" onClick={open}><Plus size={16} aria-hidden="true" />{t(label)}</button>;

  return (
    <>
      <BackLink />
      <header className="record-header">
        <div className="min-w-0">
          <h1 dir="auto">{patient.nombre}</h1>
          <p className="meta mt-1">
            {patient.activo ? <span className="status status-confirmada">{t("activePatient")}</span> : <span className="status status-cancelada">{t("inactive")}</span>}
            {" "}· <bdi>{patientLanguages[patient.idioma] ?? patient.idioma}</bdi> · {patient.pais || "—"} · {patient.aseguradora || "—"}
          </p>
        </div>
        {canEdit && (
          <div className="page-actions">
            <button className="button button-secondary" onClick={() => setModal({ type: "patient" })}><Pencil size={16} aria-hidden="true" />{t("edit")}</button>
            {patient.activo
              ? <button className="button button-danger" onClick={() => setModal({ type: "deactivate" })}>{t("deactivate")}</button>
              : <button className="button button-primary" disabled={busy === "reactivate"} onClick={() => act("reactivate", () => apiSend(`/pacientes/${patient.id}/reactivar`, "POST"))}>{t("reactivate")}</button>}
          </div>
        )}
      </header>
      {!patient.activo && <div className="mb-5"><Notice tone="warning">{t("err_paciente_de_baja")}</Notice></div>}
      {!canEdit && <div className="mb-5"><Notice tone="warning">{t("readOnly")}</Notice></div>}
      {notice && <div className="mb-5"><Notice tone={notice.tone}>{notice.text}</Notice></div>}

      <div className="tabs" role="tablist" aria-label={t("patientRecord")}>
        {TABS.map(([key, label]) => {
          const count = Array.isArray(ficha[key]) ? ficha[key].length : null;
          return (
            <button key={key} role="tab" id={`tab-${key}`} aria-selected={tab === key} aria-controls="record-panel"
              className={`tab${tab === key ? " active" : ""}`} onClick={() => setTab(key)}>
              {t(label)}{count ? <span className="tab-count">{count}</span> : null}
            </button>
          );
        })}
      </div>

      <section id="record-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="panel record-panel">
        {tab === "datos" && (
          <>
            <dl className="patient-details">
              <div><dt>{t("patientLanguage")}</dt><dd><bdi>{patientLanguages[patient.idioma] ?? patient.idioma}</bdi></dd></div>
              <div><dt>{t("country")}</dt><dd>{patient.pais || "—"}</dd></div>
              <div><dt>{t("birthDate")}</dt><dd>{patient.fecha_nacimiento ? formatDate(patient.fecha_nacimiento) : "—"}</dd></div>
              <div><dt>{t("passport")}</dt><dd dir="ltr">{patient.pasaporte || "—"}</dd></div>
              <div><dt>{t("phone")}</dt><dd dir="ltr">{patient.telefono || "—"}</dd></div>
              <div><dt>{t("email")}</dt><dd dir="ltr">{patient.email || "—"}</dd></div>
              <div><dt>{t("insurer")}</dt><dd>{patient.aseguradora || "—"}</dd></div>
              <div><dt>{t("medication")}</dt><dd>{ficha.medicacion.filter((m) => m.activa).map((m) => m.nombre).join(", ") || "—"}</dd></div>
              {patient.notas && <div className="span-all"><dt>{t("notes")}</dt><dd className="message-text" dir="auto">{patient.notas}</dd></div>}
            </dl>
          </>
        )}

        {tab === "citas" && (
          <>
            <SectionHeader title={t("appointments")} action={addButton("newAppointment", () => setModal({ type: "appointment" }))} />
            {ficha.citas.length === 0 ? <EmptyState>{t("noAppointments")}</EmptyState> : ficha.citas.map((a) => (
              <article key={a.id} className="list-row">
                <time className="list-date" dateTime={a.fecha}>{formatDate(a.fecha)}</time>
                <div className="flex-1 min-w-[160px]"><p className="font-semibold">{a.especialidad}</p><p className="meta">{a.medico} · {a.duracion_min} min{a.notas ? ` · ${a.notas}` : ""}</p></div>
                <StatusBadge status={a.estado} />
                <div className="row-actions">
                  {a.videoconsulta_id && <Link className="button button-secondary" to={`/videoconsultas/${a.videoconsulta_id}`}><Video size={16} aria-hidden="true" />{t("joinRoom")}</Link>}
                  {editable && ACTIVE.includes(a.estado) && <>
                    <button className="button button-secondary" onClick={() => setModal({ type: "appointment", item: a })}>{t("edit")}</button>
                    <button className="button button-danger" onClick={() => setModal({ type: "cancelAppointment", item: a })}>{t("cancelAppointment")}</button>
                  </>}
                </div>
              </article>
            ))}
          </>
        )}

        {tab === "consultas" && (
          <>
            <SectionHeader title={t("consultations")} action={addButton("newConsultation", () => setModal({ type: "consultation" }))} />
            {ficha.consultas.length === 0 ? <EmptyState>{t("noConsultations")}</EmptyState> : ficha.consultas.map((c) => (
              <article key={c.id} className="list-row">
                <time className="list-date" dateTime={c.fecha}>{formatDate(c.fecha)}</time>
                <div className="flex-1 min-w-[160px]"><p className="font-semibold" dir="auto">{c.motivo}</p><p className="meta">{c.especialista}</p>{c.notas && <p className="message-text text-sm mt-1" dir="auto">{c.notas}</p>}</div>
                {canEdit && <div className="row-actions"><button className="button button-secondary" onClick={() => setModal({ type: "consultation", item: c })}>{t("edit")}</button></div>}
              </article>
            ))}
          </>
        )}

        {tab === "medicacion" && (
          <>
            <SectionHeader title={t("medication")} action={addButton("newMedication", () => setModal({ type: "medication" }))} />
            <p className="meta section-note"><Pill size={14} aria-hidden="true" /> {t("medicationNote")}</p>
            {ficha.medicacion.length === 0 ? <EmptyState>{t("noMedication")}</EmptyState> : (
              <div className="data-table"><table>
                <thead><tr><th>{t("medicationName")}</th><th>{t("dose")}</th><th>{t("frequency")}</th><th>{t("route")}</th><th>{t("startDate")}</th><th>{t("endDate")}</th><th>{t("status")}</th>{canEdit && <th><span className="sr-only">{t("actions")}</span></th>}</tr></thead>
                <tbody>{ficha.medicacion.map((m) => (
                  <tr key={m.id}>
                    <td className="font-semibold" dir="auto">{m.nombre}</td><td>{m.dosis}</td><td>{m.frecuencia}</td><td>{m.via ? t(`route_${m.via}`) : "—"}</td>
                    <td>{formatDate(m.fecha_inicio)}</td><td>{m.fecha_fin ? formatDate(m.fecha_fin) : "—"}</td>
                    <td><span className={`status ${m.activa ? "status-confirmada" : "status-cancelada"}`}>{t(m.activa ? "activeMedication" : "stoppedMedication")}</span></td>
                    {canEdit && <td className="row-actions">
                      <button className="button button-secondary" onClick={() => setModal({ type: "medication", item: m })}>{t("edit")}</button>
                      {m.activa && <button className="button button-secondary" disabled={busy === `med-${m.id}`} onClick={() => act(`med-${m.id}`, () => apiSend(`/medicaciones/${m.id}`, "PATCH", { activa: false }))}>{t("stopMedication")}</button>}
                    </td>}
                  </tr>
                ))}</tbody>
              </table></div>
            )}
          </>
        )}

        {tab === "informes" && (
          <>
            <SectionHeader title={t("medicalReports")} action={addButton("newReport", () => setModal({ type: "report" }))} />
            {ficha.informes.length === 0 ? <EmptyState>{t("noReports")}</EmptyState> : ficha.informes.map((r) => (
              <article key={r.id} className="report-entry">
                <div className="report-heading">
                  <div className="min-w-0"><h3 dir="auto"><FileText size={16} aria-hidden="true" /> {r.titulo}</h3><p className="meta">{t(`type_${r.tipo}`)} · {formatDate(r.fecha)}</p></div>
                  {canEdit && (
                    <div className="row-actions">
                      <button className="button button-primary" disabled={busy === `sum-${r.id}`}
                        onClick={() => act(`sum-${r.id}`, () => apiSend(`/informes/${r.id}/resumir`, "POST", { idioma: language }), "savedOk")}>
                        <Sparkles size={16} aria-hidden="true" />{t(busy === `sum-${r.id}` ? "summarizing" : r.resumen ? "resummarize" : "summarize")}
                      </button>
                      <button className="button button-secondary" onClick={() => setModal({ type: "report", item: r })}>{t("edit")}</button>
                    </div>
                  )}
                </div>
                {r.resumen && (
                  <div className="summary-box">
                    <p className="field-label">{t("summary")}</p>
                    <p className="message-text" dir="auto">{r.resumen}</p>
                    <p className="meta mt-2">{t("summaryNote", { date: formatDate(r.resumen_generado_en) })}</p>
                  </div>
                )}
                <details className="tool-details"><summary>{t("fullText")}</summary><p className="message-text mt-2" dir="auto">{r.contenido}</p></details>
              </article>
            ))}
          </>
        )}

        {tab === "fianzas" && (
          <>
            <SectionHeader title={t("deposits")} action={addButton("newDeposit", () => setModal({ type: "deposit" }))} />
            <DepositsTable deposits={ficha.fianzas} canEdit={canEdit} busy={busy} act={act} onEdit={(item) => setModal({ type: "deposit", item })} />
          </>
        )}

        {tab === "facturas" && (
          <>
            <SectionHeader title={t("invoices")} action={addButton("newInvoice", () => setModal({ type: "invoice" }))} />
            {ficha.facturas.length === 0 ? <EmptyState>{t("noInvoices")}</EmptyState> : (
              <div className="data-table"><table>
                <thead><tr><th>{t("invoiceNumber")}</th><th>{t("issued")}</th><th>{t("concept")}</th><th className="numeric">{t("total")}</th><th>{t("status")}</th></tr></thead>
                <tbody>{ficha.facturas.map((f) => (
                  <tr key={f.id}>
                    <td><Link className="row-link" to={`/facturas/${f.id}`}>{f.numero}</Link></td><td>{formatDate(f.fecha_emision)}</td><td dir="auto">{f.concepto}</td>
                    <td className="numeric font-semibold">{currency(f.total)}</td><td><StatusBadge status={f.estado} /></td>
                  </tr>
                ))}</tbody>
              </table></div>
            )}
          </>
        )}

        {tab === "videoconsultas" && (
          <>
            <SectionHeader title={t("videoCalls")} action={addButton("newVideo", () => setModal({ type: "video" }))} />
            {ficha.videoconsultas.length === 0 ? <EmptyState>{t("noVideos")}</EmptyState> : ficha.videoconsultas.map((v) => (
              <article key={v.id} className="list-row">
                <time className="list-date" dateTime={v.fecha}>{formatDate(v.fecha)}</time>
                <div className="flex-1"><p className="font-semibold">{v.medico}</p></div>
                <StatusBadge status={v.estado} kind="video" />
                <Link className="button button-secondary" to={`/videoconsultas/${v.id}`}><Video size={16} aria-hidden="true" />{t(v.estado === "programada" ? "joinRoom" : "view")}</Link>
              </article>
            ))}
          </>
        )}

        {tab === "mensajes" && (
          <>
            <SectionHeader title={t("messages")} action={editable && <Link className="button button-secondary" to="/mensajes">{t("sendMessage")}</Link>} />
            <MessageList messages={ficha.mensajes} />
          </>
        )}
      </section>

      {modal?.type === "patient" && <PatientForm patient={patient} onClose={close} onSaved={() => saved()} />}
      {modal?.type === "deactivate" && (
        <ConfirmModal title={t("deactivate")} text={t("deactivateQuestion")} confirmLabel="deactivate" onClose={close}
          onConfirm={() => act("deactivate", () => apiSend(`/pacientes/${patient.id}/baja`, "POST"))} />
      )}
      {modal?.type === "appointment" && (
        <AppointmentForm appointment={modal.item} defaults={{ paciente_id: patient.id, paciente_nombre: patient.nombre, lockPatient: true }} onClose={close} onSaved={() => saved("appointmentSaved")} />
      )}
      {modal?.type === "cancelAppointment" && (
        <ConfirmModal title={t("cancelAppointment")} text={`${t("cancelQuestion")} ${formatDate(modal.item.fecha)} · ${modal.item.medico}`} confirmLabel="confirmCancel" onClose={close}
          onConfirm={() => act("cancel", () => apiSend(`/citas/${modal.item.id}/cancelar`, "POST"), "appointmentCancelled")} />
      )}
      {modal?.type === "consultation" && <ConsultationForm patientId={patient.id} consultation={modal.item} appointments={ficha.citas} onClose={close} onSaved={() => saved()} />}
      {modal?.type === "medication" && <MedicationForm patientId={patient.id} medication={modal.item} onClose={close} onSaved={() => saved()} />}
      {modal?.type === "report" && <ReportForm patientId={patient.id} report={modal.item} onClose={close} onSaved={() => saved()} />}
      {modal?.type === "deposit" && <DepositForm patientId={patient.id} deposit={modal.item} onClose={close} onSaved={() => saved()} />}
      {modal?.type === "invoice" && <InvoiceForm patientId={patient.id} onClose={close} onSaved={() => saved()} />}
      {modal?.type === "video" && <VideoForm patientId={patient.id} onClose={close} onSaved={() => saved()} />}
    </>
  );
}

function BackLink() {
  const { t } = useLocale();
  return <Link to="/pacientes" className="text-link mb-3"><ArrowLeft className="direction-arrow" size={15} aria-hidden="true" />{t("patients")}</Link>;
}

function MessageList({ messages }) {
  const { t, formatDate } = useLocale();
  if (!messages.length) return <EmptyState>{t("noMessages")}</EmptyState>;
  return messages.map((m) => (
    <article key={m.id} className="list-row items-start">
      <time className="list-date" dateTime={m.enviado_en}>{formatDate(m.enviado_en)}</time>
      <p className="message-text flex-1" dir={m.idioma === "ar" ? "rtl" : "auto"} lang={m.idioma}>{m.texto}</p>
    </article>
  ));
}

export function DepositsTable({ deposits, canEdit, busy, act, onEdit, showPatient = false }) {
  const { t, formatDate, currency } = useLocale();
  if (deposits.length === 0) return <EmptyState>{t("noDeposits")}</EmptyState>;
  const setState = (d, estado) => act(`dep-${d.id}`, () => apiSend(`/fianzas/${d.id}`, "PATCH", { estado }));
  return (
    <div className="data-table"><table>
      <thead><tr>{showPatient && <th>{t("patient")}</th>}<th>{t("concept")}</th><th>{t("date")}</th><th className="numeric">{t("amount")}</th><th>{t("status")}</th>{canEdit && <th><span className="sr-only">{t("actions")}</span></th>}</tr></thead>
      <tbody>{deposits.map((d) => (
        <tr key={d.id}>
          {showPatient && <td><Link className="row-link" to={`/pacientes/${d.paciente_id}`} dir="auto">{d.paciente_nombre}</Link></td>}
          <td dir="auto">{d.concepto}</td><td>{formatDate(d.fecha)}</td><td className="numeric font-semibold">{currency(d.importe)}</td>
          <td><StatusBadge status={d.estado} /></td>
          {canEdit && <td className="row-actions">
            {d.estado === "pendiente" && <button className="button button-secondary" disabled={busy === `dep-${d.id}`} onClick={() => setState(d, "pagada")}>{t("markPaid")}</button>}
            {d.estado === "pagada" && <button className="button button-secondary" disabled={busy === `dep-${d.id}`} onClick={() => setState(d, "devuelta")}>{t("markReturned")}</button>}
            <button className="button button-secondary" onClick={() => onEdit(d)}>{t("edit")}</button>
          </td>}
        </tr>
      ))}</tbody>
    </table></div>
  );
}
