import { useEffect, useId, useRef, useState } from "react";
import { AlertCircle, Plus, RefreshCw, Search, X } from "lucide-react";
import { apiFetch } from "./apiClient";
import { useLocale } from "./localeContext";
import { patientLanguages } from "./translations";

export function Brand() {
  return (
    <div className="brand" aria-label="Anisa">
      <span className="brand-mark"><Plus size={23} strokeWidth={2.5} aria-hidden="true" /></span>
      <span className="brand-name">anisa<span className="brand-dot">.</span></span>
    </div>
  );
}

export function PageHeading({ title, description, children }) {
  return (
    <header className="page-heading">
      <div><h1>{title}</h1>{description && <p>{description}</p>}</div>
      {children && <div className="page-actions">{children}</div>}
    </header>
  );
}

export function Notice({ children, tone = "error" }) {
  return (
    <div className={`notice notice-${tone}`} role={tone === "error" ? "alert" : "status"}>
      <AlertCircle size={18} aria-hidden="true" />
      <p>{children}</p>
    </div>
  );
}

export function ResourceState({ resource }) {
  const { t } = useLocale();
  if (resource.loading) return (
    <div className="loading-state" role="status">
      <p>{t("loading")}</p><p className="muted">{t("coldStart")}</p>
      <div className="loading-lines" aria-hidden="true"><span /><span /><span /></div>
    </div>
  );
  if (resource.error) return (
    <div className="space-y-4">
      <Notice>{t(resource.error.status === 403 ? "accessDenied" : resource.error.status === 404 ? "notFound" : "loadError")}</Notice>
      {resource.error.status !== 403 && resource.error.status !== 404 && (
        <button className="button button-secondary" onClick={resource.reload}>
          <RefreshCw size={16} aria-hidden="true" />{t("retry")}
        </button>
      )}
    </div>
  );
  return null;
}

export function EmptyState({ children }) {
  return <p className="empty-state">{children}</p>;
}

// Estado → clave de traducción. Sirve para citas, facturas, fianzas y videoconsultas.
const statusKeys = {
  programada: "scheduled", pendiente: "pending", confirmada: "confirmed", completada: "completed",
  cancelada: "cancelled", pagada: "paid", devuelta: "returned", finalizada: "video_finalizada",
};

export function StatusBadge({ status, kind = "" }) {
  const { t } = useLocale();
  const key = kind === "video" && status === "programada" ? "video_programada" : statusKeys[status];
  return <span className={`status status-${status}`}>{key ? t(key) : status}</span>;
}

export function AppointmentStatus({ status }) {
  return <StatusBadge status={status} />;
}

export function MessageHistory({ messages: items }) {
  const { t, formatDate } = useLocale();
  if (!items.length) return <EmptyState>{t("noMessages")}</EmptyState>;
  return (
    <div className="message-history">
      {items.map((message) => (
        <article key={message.id}>
          <p className="message-text" dir={message.idioma === "ar" ? "rtl" : "auto"} lang={message.idioma}>{message.texto}</p>
          <p className="meta">
            {formatDate(message.enviado_en)} · <bdi>{patientLanguages[message.idioma] ?? message.idioma}</bdi> ·{" "}
            <span className={message.estado_envio === "fallido" ? "text-red-ink" : ""}>
              {t(message.estado_envio === "enviado" ? "sent" : message.estado_envio === "fallido" ? "failed" : "unknownDelivery")}
            </span>
          </p>
        </article>
      ))}
    </div>
  );
}

// ---------- Formularios ----------

export function Modal({ title, onClose, children, wide = false }) {
  const { t } = useLocale();
  const ref = useRef(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog.open) dialog.showModal();
    return () => { if (dialog.open) dialog.close(); };
  }, []);
  return (
    <dialog ref={ref} className={`modal${wide ? " modal-wide" : ""}`} aria-labelledby={titleId}
      onCancel={(event) => { event.preventDefault(); onClose(); }}>
      <div className="modal-header">
        <h2 id={titleId}>{title}</h2>
        <button type="button" className="icon-button" onClick={onClose} aria-label={t("close")}><X size={18} aria-hidden="true" /></button>
      </div>
      <div className="modal-body">{children}</div>
    </dialog>
  );
}

export function Field({ label, error, optional, children, className = "" }) {
  const { t } = useLocale();
  return (
    <label className={`form-field${error ? " has-error" : ""} ${className}`}>
      <span className="field-label">{label}{optional && <span className="meta"> · {t("optional")}</span>}</span>
      {children}
      {error && <span className="field-error">{t(error === "required" ? "requiredField" : "invalidValue")}</span>}
    </label>
  );
}

export function FormActions({ saving, onCancel, label }) {
  const { t } = useLocale();
  return (
    <div className="form-actions">
      <button type="button" className="button button-secondary" onClick={onCancel} disabled={saving}>{t("cancel")}</button>
      <button type="submit" className="button button-primary" disabled={saving}>{t(saving ? "saving" : label ?? "save")}</button>
    </div>
  );
}

/** Busca y elige un paciente activo. */
export function PatientPicker({ value, onChange, error }) {
  const { t } = useLocale();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null);
  const [selected, setSelected] = useState(null);

  useEffect(() => {
    if (!value || selected?.id === value) return;
    apiFetch(`/pacientes/${value}`).then(setSelected).catch(() => setSelected(null));
  }, [value, selected?.id]);

  async function search() {
    if (!query.trim()) return;
    try { setResults(await apiFetch(`/pacientes?q=${encodeURIComponent(query.trim())}`)); } catch { setResults([]); }
  }

  if (value && selected) return (
    <div className="picked-patient">
      <span className="font-semibold" dir="auto">{selected.nombre}</span>
      <button type="button" className="text-link" onClick={() => { onChange(null); setSelected(null); setResults(null); }}>{t("edit")}</button>
    </div>
  );
  return (
    <div className={`patient-picker${error ? " has-error" : ""}`}>
      <div className="search-input">
        <Search size={17} aria-hidden="true" />
        <input className="field" value={query} placeholder={t("searchPatients")} aria-label={t("patient")}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); search(); } }} />
      </div>
      <button type="button" className="button button-secondary" onClick={search}>{t("search")}</button>
      {results && (
        <ul className="picker-results">
          {results.length === 0 && <li className="meta">{t("noPatients")}</li>}
          {results.slice(0, 8).map((patient) => (
            <li key={patient.id}>
              <button type="button" onClick={() => { setSelected(patient); onChange(patient.id); }}>
                <span dir="auto">{patient.nombre}</span> <span className="meta">· {patient.pais || "—"}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && <span className="field-error">{t(error === "required" ? "requiredField" : "invalidValue")}</span>}
    </div>
  );
}

