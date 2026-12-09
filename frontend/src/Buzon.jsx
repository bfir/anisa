import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Archive, ArchiveRestore, CalendarPlus, Link2, MailOpen, Send, Sparkles, Unlink } from "lucide-react";
import { apiFetch, apiSend } from "./apiClient";
import { useLocale } from "./localeContext";
import { useResource } from "./useResource";
import { avisarCambioBuzon, useBuzonResumen } from "./useBuzon";
import { AppointmentForm } from "./Formularios";
import { EmptyState, Notice, PageHeading, PatientPicker, ResourceState } from "./Ui";
import { errorText, useCanEdit } from "./permisos";

const FOLDERS = [
  ["entrada", "inboxAll"], ["cita", "mailCat_cita"], ["tratamiento", "mailCat_tratamiento"],
  ["facturacion", "mailCat_facturacion"], ["otro", "mailCat_otro"], ["sin_ficha", "noRecord"],
];
const ARCHIVE_FOLDERS = [["respondidos", "replied"], ["archivados", "archived"]];
const LANG_KEYS = { es: "lang_es", en: "lang_en", ar: "lang_ar", fr: "lang_fr" };

export default function Buzon() {
  const { t, number } = useLocale();
  const [params, setParams] = useSearchParams();
  const folder = params.get("carpeta") ?? "entrada";
  const selected = Number(params.get("correo")) || null;
  const summary = useBuzonResumen();
  const resource = useResource([`/buzon?carpeta=${folder}`]);
  const mails = resource.data?.[0] ?? resource.previous?.[0] ?? [];

  const go = (changes) => setParams((current) => {
    const next = new URLSearchParams(current);
    Object.entries(changes).forEach(([key, value]) => (value == null ? next.delete(key) : next.set(key, value)));
    return next;
  });
  const refresh = () => { resource.reload(); avisarCambioBuzon(); };

  if (resource.error && [404, 503].includes(resource.error.status)) {
    return <><PageHeading title={t("inbox")} /><Notice tone="warning">{t("inboxUnavailable")}</Notice></>;
  }

  return (
    <>
      <PageHeading title={t("inbox")} description={t("inboxIntro")} />
      <div className={`inbox-layout${selected ? " has-selection" : ""}`}>
        <nav className="inbox-folders" aria-label={t("folders")}>
          {FOLDERS.map(([key, label]) => (
            <button key={key} type="button" className="inbox-folder" aria-current={folder === key} onClick={() => go({ carpeta: key === "entrada" ? null : key, correo: null })}>
              <span>{t(label)}</span>
              {summary?.carpetas?.[key] > 0 && <span className="count">{number(summary.carpetas[key])}</span>}
            </button>
          ))}
          <span className="inbox-divider" aria-hidden="true" />
          {ARCHIVE_FOLDERS.map(([key, label]) => (
            <button key={key} type="button" className="inbox-folder" aria-current={folder === key} onClick={() => go({ carpeta: key, correo: null })}>
              <span>{t(label)}</span>
            </button>
          ))}
        </nav>

        <section className="inbox-list-column min-w-0" aria-label={t("mails")}>
          {resource.loading && !resource.previous ? <ResourceState resource={resource} />
            : resource.error ? <ResourceState resource={resource} />
            : mails.length === 0 ? <EmptyState>{t("inboxEmpty")}</EmptyState>
            : (
              <ul className="inbox-list">
                {mails.map((mail) => (
                  <li key={mail.id}>
                    <button type="button" className={`inbox-item${mail.estado === "nuevo" ? " unread" : ""}`} aria-current={selected === mail.id} onClick={() => go({ correo: mail.id })}>
                      <span className={`unread-dot${mail.estado === "nuevo" ? "" : " read"}`} aria-hidden="true" />
                      <span className="inbox-item-body">
                        <span className="flex justify-between gap-3">
                          <span className="inbox-sender truncate" dir="auto">{mail.remitente_nombre || mail.remitente_email}</span>
                          <MailDate value={mail.recibido_en} />
                        </span>
                        <span className="inbox-subject" dir="auto">{mail.asunto || t("noSubject")}</span>
                        <span className="meta truncate" dir="auto">{mail.extracto}</span>
                        <MailChips mail={mail} />
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
        </section>

        {selected
          ? <MailView key={selected} id={selected} onChanged={refresh} onClose={() => go({ correo: null })} />
          : <div className="panel empty-state hidden lg:block">{t("selectMail")}</div>}
      </div>
    </>
  );
}

function MailDate({ value }) {
  const { formatDate } = useLocale();
  const isToday = value?.slice(0, 10) === new Date().toISOString().slice(0, 10);
  return <time className="meta shrink-0 tabular-nums" dateTime={value}>{formatDate(value, isToday ? { hour: "2-digit", minute: "2-digit" } : { day: "numeric", month: "short" })}</time>;
}

function MailChips({ mail }) {
  const { t } = useLocale();
  return (
    <span className="chip-row">
      <span className={`chip${mail.categoria === "cita" ? " chip-accent" : ""}`}>{t(`mailCat_${mail.categoria}`)}</span>
      {mail.idioma && <span className="chip">{t(LANG_KEYS[mail.idioma] ?? "lang_es")}</span>}
      {!mail.paciente_id && <span className="chip chip-warn">{t("noRecord")}</span>}
      {mail.estado === "respondido" && <span className="chip">{t("replied")}</span>}
    </span>
  );
}

function MailView({ id, onChanged, onClose }) {
  const { t, formatDate } = useLocale();
  const canEdit = useCanEdit();
  const [mail, setMail] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(null);
  const [reply, setReply] = useState("");
  const [linking, setLinking] = useState(false);
  const [newAppointment, setNewAppointment] = useState(false);

  useEffect(() => {
    let active = true;
    apiFetch(`/buzon/${id}`).then((data) => active && setMail(data)).catch((err) => active && setError(err));
    return () => { active = false; };
  }, [id]);

  // Abrirlo lo marca como leído (solo quien puede gestionar el buzón), una sola vez.
  const markedRead = useRef(false);
  useEffect(() => {
    if (!mail || mail.estado !== "nuevo" || !canEdit || markedRead.current) return;
    markedRead.current = true;
    apiSend(`/buzon/${id}/estado`, "POST", { estado: "leido" })
      .then((updated) => { setMail(updated); onChanged(); })
      .catch(() => {});
  }, [mail, canEdit, id, onChanged]);

  async function act(name, path, body = {}, success) {
    setBusy(name); setNotice(null);
    try {
      const updated = await apiSend(`/buzon/${id}/${path}`, "POST", body);
      setMail(updated);
      if (success) setNotice({ tone: "success", text: t(success) });
      onChanged();
      return updated;
    } catch (err) {
      setNotice({ tone: "error", text: errorText(err, t) });
      return null;
    } finally { setBusy(null); }
  }

  if (error) return <div className="panel panel-body pt-6"><Notice>{errorText(error, t)}</Notice></div>;
  if (!mail) return <div className="panel"><ResourceState resource={{ loading: true }} /></div>;

  const archived = mail.estado === "archivado";
  const foreign = mail.idioma && mail.idioma !== "es";

  return (
    <article className="panel mail-view min-w-0" aria-labelledby="mail-subject">
      <header className="mail-head">
        <div>
          <div className="min-w-0">
            <button type="button" className="text-link back-link" onClick={onClose}>← {t("backToList")}</button>
            <h2 id="mail-subject" className="mail-subject" dir="auto" lang={mail.idioma ?? undefined}>{mail.asunto || t("noSubject")}</h2>
            <p className="meta mt-1" dir="auto">{mail.remitente_nombre ? `${mail.remitente_nombre} · ` : ""}{mail.remitente_email} · {formatDate(mail.recibido_en, { dateStyle: "medium", timeStyle: "short" })}</p>
          </div>
          {canEdit && (
            <div className="mail-actions">
              <select className="field" style={{ width: "auto", minHeight: 40 }} aria-label={t("category")} value={mail.categoria}
                onChange={(e) => act("category", "categoria", { categoria: e.target.value })}>
                {["cita", "tratamiento", "facturacion", "otro"].map((c) => <option key={c} value={c}>{t(`mailCat_${c}`)}</option>)}
              </select>
              {!archived && mail.estado !== "respondido" && (
                <button type="button" className="button button-secondary" disabled={!!busy} onClick={() => act("unread", "estado", { estado: "nuevo" }, "markedUnread")}><MailOpen size={15} aria-hidden="true" />{t("markUnread")}</button>
              )}
              <button type="button" className="button button-secondary" disabled={!!busy}
                onClick={() => act("archive", "estado", { estado: archived ? "leido" : "archivado" }, archived ? "unarchived" : "archivedOk")}>
                {archived ? <ArchiveRestore size={15} aria-hidden="true" /> : <Archive size={15} aria-hidden="true" />}{t(archived ? "unarchive" : "archive")}
              </button>
            </div>
          )}
        </div>

        {mail.paciente ? (
          <div className="flex flex-wrap items-center gap-2">
            <Link to={`/pacientes/${mail.paciente.id}`} className="linked-patient">
              <span className="avatar" aria-hidden="true">{initials(mail.paciente.nombre)}</span>
              <span className="min-w-0"><span className="block text-sm font-medium truncate" dir="auto">{mail.paciente.nombre}</span>
                <span className="meta block truncate">{[mail.paciente.pais, mail.paciente.aseguradora].filter(Boolean).join(" · ") || t("linkedRecord")}</span></span>
            </Link>
            {canEdit && <button type="button" className="button button-ghost" disabled={!!busy} onClick={() => act("unlink", "vincular", { paciente_id: null })}><Unlink size={15} aria-hidden="true" />{t("unlink")}</button>}
          </div>
        ) : canEdit && (
          linking ? (
            <div className="grid gap-2 max-w-xl">
              <span className="field-label">{t("linkToRecord")}</span>
              <PatientPicker value={null} onChange={async (pacienteId) => { if (pacienteId && await act("link", "vincular", { paciente_id: pacienteId }, "linkedOk")) setLinking(false); }} />
              <button type="button" className="button button-ghost w-fit" onClick={() => setLinking(false)}>{t("cancel")}</button>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <span className="chip chip-warn">{t("noRecordLong")}</span>
              <button type="button" className="button button-secondary" onClick={() => setLinking(true)}><Link2 size={15} aria-hidden="true" />{t("linkToRecord")}</button>
            </div>
          )
        )}
      </header>

      <div className="mail-body">
        {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
        <p className="mail-text" dir="auto" lang={mail.idioma ?? undefined}>{mail.cuerpo}</p>

        {foreign && mail.traduccion && (
          <div className="mail-box">
            <span className="mail-box-label">{t("machineTranslation")}</span>
            <p className="mail-text" style={{ fontSize: 14.5 }}>{mail.traduccion}</p>
          </div>
        )}

        {mail.analizado ? (
          <div className="mail-proposal">
            <span className="mail-proposal-label">{t("assistantSuggests")}</span>
            {mail.resumen && <p>{mail.resumen}</p>}
            {mail.propuesta && <p className="muted text-sm">{mail.propuesta}</p>}
            {canEdit && (
              <div className="flex flex-wrap gap-2">
                {mail.categoria === "cita" && mail.paciente && (
                  <button type="button" className="button button-primary" onClick={() => setNewAppointment(true)}><CalendarPlus size={16} aria-hidden="true" />{t("createAppointment")}</button>
                )}
                {mail.borrador && mail.estado !== "respondido" && (
                  <button type="button" className="button button-secondary" onClick={() => setReply(mail.borrador)}>{t("useDraft")}</button>
                )}
                <button type="button" className="button button-ghost" disabled={!!busy} onClick={() => act("analyze", "analizar")}><Sparkles size={15} aria-hidden="true" />{t(busy === "analyze" ? "analyzing" : "reanalyze")}</button>
              </div>
            )}
          </div>
        ) : canEdit && (
          <div className="mail-proposal">
            <span className="mail-proposal-label">{t("assistant")}</span>
            <p className="muted text-sm">{t("analyzeHint")}</p>
            <button type="button" className="button button-primary w-fit" disabled={!!busy} onClick={() => act("analyze", "analizar")}>
              <Sparkles size={16} aria-hidden="true" />{t(busy === "analyze" ? "analyzing" : "analyzeMail")}
            </button>
          </div>
        )}

        {mail.respuesta ? (
          <div className="mail-box">
            <span className="mail-box-label">{t("yourReply")} · {formatDate(mail.respondido_en, { dateStyle: "medium", timeStyle: "short" })}</span>
            <p className="mail-text" dir="auto" style={{ fontSize: 14.5 }}>{mail.respuesta}</p>
          </div>
        ) : canEdit && (
          <form className="grid gap-3" onSubmit={async (e) => {
            e.preventDefault();
            if (!reply.trim()) return;
            if (await act("reply", "responder", { texto: reply.trim() }, "replySent")) setReply("");
          }}>
            <label className="field-label" htmlFor="mail-reply">{t("reply")}</label>
            <textarea id="mail-reply" className="field" rows={6} dir="auto" value={reply} onChange={(e) => setReply(e.target.value)} placeholder={t("replyPlaceholder")} />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="meta">{t("replyDemoNote")}</p>
              <button type="submit" className="button button-primary" disabled={!!busy || !reply.trim()}><Send size={15} aria-hidden="true" />{t(busy === "reply" ? "sending" : "sendReply")}</button>
            </div>
          </form>
        )}
      </div>

      {newAppointment && (
        <AppointmentForm
          defaults={{ paciente_id: mail.paciente.id, paciente_nombre: mail.paciente.nombre, lockPatient: true }}
          onClose={() => setNewAppointment(false)}
          onSaved={() => { setNewAppointment(false); setNotice({ tone: "success", text: t("appointmentSaved") }); }}
        />
      )}
    </article>
  );
}

const initials = (name = "") => name.split(" ").slice(0, 2).map((part) => part[0]).join("").toUpperCase();
