import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { apiFetch, apiSend } from "./apiClient";
import { nextHourInput, toApiDateTime, toInputDateTime, todayKey } from "./dates";
import { useLocale } from "./localeContext";
import { patientLanguages } from "./translations";
import { Field, FormActions, Modal, Notice, PatientPicker } from "./Ui";
import { useForm } from "./useForm";

/** Solo los campos que han cambiado respecto al original ("" se envía como null). */
function changes(original, values, fields) {
  return Object.fromEntries(fields
    .filter((field) => String(values[field] ?? "") !== String(original[field] ?? ""))
    .map((field) => [field, values[field] === "" ? null : values[field]]));
}

/** Copia de `values` con "" convertido en null (para campos opcionales). */
function clean(values, fields) {
  return Object.fromEntries(fields.map((field) => [field, values[field] === "" || values[field] === undefined ? null : values[field]]));
}

const toNumber = (value) => (value === "" || value === null || value === undefined ? null : Number(value));

function useMedicos() {
  const [medicos, setMedicos] = useState([]);
  useEffect(() => { apiFetch("/citas/medicos").then(setMedicos).catch(() => setMedicos([])); }, []);
  return medicos;
}

function MedicosList({ id }) {
  const medicos = useMedicos();
  return <datalist id={id}>{medicos.map((medico) => <option key={medico} value={medico} />)}</datalist>;
}

// ---------- Paciente ----------

const PATIENT_FIELDS = ["nombre", "idioma", "pais", "pasaporte", "telefono", "email", "aseguradora", "fecha_nacimiento", "notas"];

export function PatientForm({ patient, onClose, onSaved }) {
  const { t } = useLocale();
  const form = useForm(
    { ...Object.fromEntries(PATIENT_FIELDS.map((f) => [f, patient?.[f] ?? ""])), idioma: patient?.idioma ?? "es" },
    (values) => {
      const datos = clean(values, PATIENT_FIELDS);
      return patient ? apiSend(`/pacientes/${patient.id}`, "PUT", datos) : apiSend("/pacientes", "POST", datos);
    },
    onSaved,
  );
  const { bind, errors } = form;
  return (
    <Modal title={t(patient ? "editPatient" : "newPatient")} onClose={onClose} wide>
      <form onSubmit={form.onSubmit} className="form-grid" noValidate>
        {form.formError && <div className="span-all"><Notice>{form.formError}</Notice></div>}
        <Field label={t("name")} error={errors.nombre} className="span-all"><input className="field" required {...bind("nombre")} dir="auto" /></Field>
        <Field label={t("patientLanguage")} error={errors.idioma}>
          <select className="field" {...bind("idioma")}>{Object.entries(patientLanguages).map(([code, name]) => <option key={code} value={code}>{name}</option>)}</select>
        </Field>
        <Field label={t("country")} error={errors.pais} optional><input className="field" {...bind("pais")} dir="auto" /></Field>
        <Field label={t("birthDate")} error={errors.fecha_nacimiento} optional><input className="field" type="date" {...bind("fecha_nacimiento")} /></Field>
        <Field label={t("passport")} error={errors.pasaporte} optional><input className="field" {...bind("pasaporte")} dir="ltr" /></Field>
        <Field label={t("phone")} error={errors.telefono} optional><input className="field" type="tel" {...bind("telefono")} dir="ltr" /></Field>
        <Field label={t("email")} error={errors.email} optional><input className="field" type="email" {...bind("email")} dir="ltr" /></Field>
        <Field label={t("insurer")} error={errors.aseguradora} optional className="span-all"><input className="field" {...bind("aseguradora")} dir="auto" /></Field>
        <Field label={t("notes")} error={errors.notas} optional className="span-all"><textarea className="field" rows={3} {...bind("notas")} dir="auto" /></Field>
        <div className="span-all"><FormActions saving={form.saving} onCancel={onClose} /></div>
      </form>
    </Modal>
  );
}

// ---------- Cita ----------

const APPOINTMENT_FIELDS = ["fecha", "duracion_min", "especialidad", "medico", "estado", "notas"];

export function AppointmentForm({ appointment, defaults = {}, onClose, onSaved }) {
  const { t } = useLocale();
  const isNew = !appointment;
  const form = useForm(
    isNew
      ? { paciente_id: defaults.paciente_id ?? null, fecha: defaults.fecha ?? nextHourInput(), duracion_min: 30, especialidad: "", medico: defaults.medico ?? "", estado: "pendiente", notas: "" }
      : { ...appointment, fecha: toInputDateTime(appointment.fecha), notas: appointment.notas ?? "" },
    (values) => {
      const datos = { ...values, fecha: values.fecha?.replace("T", " "), duracion_min: toNumber(values.duracion_min) };
      if (isNew) return apiSend("/citas", "POST", { paciente_id: datos.paciente_id, ...clean(datos, APPOINTMENT_FIELDS) });
      const original = { ...appointment, fecha: appointment.fecha.slice(0, 16) };
      return apiSend(`/citas/${appointment.id}`, "PATCH", changes(original, datos, APPOINTMENT_FIELDS));
    },
    onSaved,
  );
  const { bind, errors, values, setValues } = form;
  return (
    <Modal title={t(isNew ? "newAppointment" : "editAppointment")} onClose={onClose} wide>
      <form onSubmit={form.onSubmit} className="form-grid" noValidate>
        {form.formError && <div className="span-all"><Notice>{form.formError}</Notice></div>}
        <div className="span-all">
          <span className="field-label">{t("patient")}</span>
          {isNew && !defaults.lockPatient
            ? <PatientPicker value={values.paciente_id} onChange={(id) => setValues((v) => ({ ...v, paciente_id: id }))} error={errors.paciente_id} />
            : <p className="font-semibold" dir="auto">{appointment?.paciente_nombre ?? defaults.paciente_nombre}</p>}
        </div>
        <Field label={t("dateTime")} error={errors.fecha}><input className="field" type="datetime-local" step={900} {...bind("fecha")} /></Field>
        <Field label={t("duration")} error={errors.duracion_min}>
          <select className="field" {...bind("duracion_min")}>{[15, 30, 45, 60, 90, 120].map((m) => <option key={m} value={m}>{m}</option>)}</select>
        </Field>
        <Field label={t("specialty")} error={errors.especialidad}><input className="field" {...bind("especialidad")} dir="auto" /></Field>
        <Field label={t("doctor")} error={errors.medico}><input className="field" list="medicos-cita" {...bind("medico")} dir="auto" /><MedicosList id="medicos-cita" /></Field>
        <Field label={t("status")} error={errors.estado}>
          <select className="field" {...bind("estado")}>
            {(isNew ? ["pendiente", "confirmada"] : ["pendiente", "confirmada", "completada", "cancelada"]).map((estado) => (
              <option key={estado} value={estado}>{t({ pendiente: "pending", confirmada: "confirmed", completada: "completed", cancelada: "cancelled" }[estado])}</option>
            ))}
          </select>
        </Field>
        <Field label={t("notes")} error={errors.notas} optional className="span-all"><textarea className="field" rows={2} {...bind("notas")} dir="auto" /></Field>
        <div className="span-all"><FormActions saving={form.saving} onCancel={onClose} /></div>
      </form>
    </Modal>
  );
}

// ---------- Consulta ----------

const CONSULTATION_FIELDS = ["fecha", "motivo", "especialista", "notas", "cita_id"];

export function ConsultationForm({ patientId, consultation, appointments = [], onClose, onSaved }) {
  const { t, formatDate } = useLocale();
  const form = useForm(
    consultation
      ? { ...consultation, fecha: toInputDateTime(consultation.fecha), notas: consultation.notas ?? "", cita_id: consultation.cita_id ?? "" }
      : { fecha: toInputDateTime(toApiDateTime(new Date())), motivo: "", especialista: "", notas: "", cita_id: "" },
    (values) => {
      const datos = { ...values, fecha: values.fecha?.replace("T", " "), cita_id: toNumber(values.cita_id) };
      if (!consultation) return apiSend("/consultas", "POST", { paciente_id: patientId, ...clean(datos, CONSULTATION_FIELDS) });
      return apiSend(`/consultas/${consultation.id}`, "PATCH", changes({ ...consultation, fecha: consultation.fecha.slice(0, 16) }, datos, CONSULTATION_FIELDS));
    },
    onSaved,
  );
  const { bind, errors } = form;
  return (
    <Modal title={t(consultation ? "editConsultation" : "newConsultation")} onClose={onClose} wide>
      <form onSubmit={form.onSubmit} className="form-grid" noValidate>
        {form.formError && <div className="span-all"><Notice>{form.formError}</Notice></div>}
        <Field label={t("dateTime")} error={errors.fecha}><input className="field" type="datetime-local" {...bind("fecha")} /></Field>
        <Field label={t("doctor")} error={errors.especialista}><input className="field" list="medicos-consulta" {...bind("especialista")} dir="auto" /><MedicosList id="medicos-consulta" /></Field>
        <Field label={t("reason")} error={errors.motivo} className="span-all"><input className="field" {...bind("motivo")} dir="auto" /></Field>
        <Field label={t("linkedAppointment")} error={errors.cita_id} optional className="span-all">
          <select className="field" {...bind("cita_id")}>
            <option value="">{t("noLinkedAppointment")}</option>
            {appointments.map((a) => <option key={a.id} value={a.id}>{formatDate(a.fecha)} · {a.especialidad} · {a.medico}</option>)}
          </select>
        </Field>
        <Field label={t("notes")} error={errors.notas} optional className="span-all"><textarea className="field" rows={4} {...bind("notas")} dir="auto" /></Field>
        <div className="span-all"><FormActions saving={form.saving} onCancel={onClose} /></div>
      </form>
    </Modal>
  );
}

// ---------- Fianza ----------

const DEPOSIT_FIELDS = ["concepto", "importe", "fecha", "estado", "notas"];

export function DepositForm({ patientId, deposit, onClose, onSaved }) {
  const { t } = useLocale();
  const form = useForm(
    deposit ? { ...deposit, notas: deposit.notas ?? "" } : { paciente_id: patientId ?? null, concepto: t("depositDefault"), importe: "", fecha: todayKey(), estado: "pendiente", notas: "" },
    (values) => {
      const datos = { ...values, importe: toNumber(values.importe) };
      if (!deposit) return apiSend("/fianzas", "POST", { paciente_id: datos.paciente_id, ...clean(datos, DEPOSIT_FIELDS) });
      return apiSend(`/fianzas/${deposit.id}`, "PATCH", changes(deposit, datos, DEPOSIT_FIELDS));
    },
    onSaved,
  );
  const { bind, errors, values, setValues } = form;
  return (
    <Modal title={t(deposit ? "editDeposit" : "newDeposit")} onClose={onClose}>
      <form onSubmit={form.onSubmit} className="form-grid" noValidate>
        {form.formError && <div className="span-all"><Notice>{form.formError}</Notice></div>}
        {!deposit && !patientId && (
          <div className="span-all"><span className="field-label">{t("patient")}</span>
            <PatientPicker value={values.paciente_id} onChange={(id) => setValues((v) => ({ ...v, paciente_id: id }))} error={errors.paciente_id} /></div>
        )}
        <Field label={t("concept")} error={errors.concepto} className="span-all"><input className="field" {...bind("concepto")} dir="auto" /></Field>
        <Field label={`${t("amount")} (€)`} error={errors.importe}><input className="field" type="number" min="0" step="0.01" inputMode="decimal" {...bind("importe")} dir="ltr" /></Field>
        <Field label={t("date")} error={errors.fecha}><input className="field" type="date" {...bind("fecha")} /></Field>
        <Field label={t("status")} error={errors.estado} className="span-all">
          <select className="field" {...bind("estado")}>
            {(deposit ? ["pendiente", "pagada", "devuelta"] : ["pendiente", "pagada"]).map((estado) => <option key={estado} value={estado}>{t({ pendiente: "pending", pagada: "paid", devuelta: "returned" }[estado])}</option>)}
          </select>
        </Field>
        <Field label={t("notes")} error={errors.notas} optional className="span-all"><textarea className="field" rows={2} {...bind("notas")} dir="auto" /></Field>
        <div className="span-all"><FormActions saving={form.saving} onCancel={onClose} /></div>
      </form>
    </Modal>
  );
}

// ---------- Factura ----------

export function InvoiceForm({ patientId, invoice, onClose, onSaved }) {
  const { t, currency } = useLocale();
  const form = useForm(
    invoice
      ? { fecha_emision: invoice.fecha_emision, notas: invoice.notas ?? "", lineas: invoice.lineas.map(({ concepto, cantidad, precio_unitario }) => ({ concepto, cantidad, precio_unitario })) }
      : { paciente_id: patientId ?? null, fecha_emision: todayKey(), notas: "", lineas: [{ concepto: "", cantidad: 1, precio_unitario: "" }] },
    (values) => {
      const lineas = values.lineas.map((line) => ({ concepto: line.concepto, cantidad: toNumber(line.cantidad), precio_unitario: toNumber(line.precio_unitario) }));
      const datos = { fecha_emision: values.fecha_emision, lineas, notas: values.notas || null };
      return invoice ? apiSend(`/facturas/${invoice.id}`, "PATCH", datos) : apiSend("/facturas", "POST", { paciente_id: values.paciente_id, ...datos });
    },
    onSaved,
  );
  const { bind, errors, values, setValues } = form;
  const setLine = (index, field, value) => setValues((v) => ({ ...v, lineas: v.lineas.map((line, i) => (i === index ? { ...line, [field]: value } : line)) }));
  const total = values.lineas.reduce((sum, line) => sum + (Number(line.cantidad) || 0) * (Number(line.precio_unitario) || 0), 0);
  return (
    <Modal title={t(invoice ? "editInvoice" : "newInvoice")} onClose={onClose} wide>
      <form onSubmit={form.onSubmit} className="form-grid" noValidate>
        {form.formError && <div className="span-all"><Notice>{form.formError}</Notice></div>}
        {!invoice && !patientId && (
          <div className="span-all"><span className="field-label">{t("patient")}</span>
            <PatientPicker value={values.paciente_id} onChange={(id) => setValues((v) => ({ ...v, paciente_id: id }))} error={errors.paciente_id} /></div>
        )}
        <Field label={t("issued")} error={errors.fecha_emision}><input className="field" type="date" {...bind("fecha_emision")} /></Field>
        <fieldset className={`span-all invoice-lines${errors.lineas ? " has-error" : ""}`}>
          <legend className="field-label">{t("lines")}</legend>
          {values.lineas.map((line, index) => (
            <div className="invoice-line" key={index}>
              <label><span className="sr-only">{t("concept")}</span><input className="field" placeholder={t("concept")} value={line.concepto} onChange={(e) => setLine(index, "concepto", e.target.value)} dir="auto" /></label>
              <label><span className="sr-only">{t("quantity")}</span><input className="field" type="number" min="1" placeholder={t("quantity")} value={line.cantidad} onChange={(e) => setLine(index, "cantidad", e.target.value)} dir="ltr" /></label>
              <label><span className="sr-only">{t("unitPrice")}</span><input className="field" type="number" min="0" step="0.01" placeholder={t("unitPrice")} value={line.precio_unitario} onChange={(e) => setLine(index, "precio_unitario", e.target.value)} dir="ltr" /></label>
              <button type="button" className="icon-button" aria-label={t("removeLine")} disabled={values.lineas.length === 1}
                onClick={() => setValues((v) => ({ ...v, lineas: v.lineas.filter((_, i) => i !== index) }))}><Trash2 size={16} aria-hidden="true" /></button>
            </div>
          ))}
          {errors.lineas && <span className="field-error">{t(errors.lineas === "required" ? "requiredField" : "invalidValue")}</span>}
          <div className="invoice-lines-footer">
            <button type="button" className="text-link" onClick={() => setValues((v) => ({ ...v, lineas: [...v.lineas, { concepto: "", cantidad: 1, precio_unitario: "" }] }))}><Plus size={15} aria-hidden="true" />{t("addLine")}</button>
            <p className="font-semibold">{t("total")}: {currency(total)}</p>
          </div>
        </fieldset>
        <Field label={t("notes")} error={errors.notas} optional className="span-all"><textarea className="field" rows={2} {...bind("notas")} dir="auto" /></Field>
        <div className="span-all"><FormActions saving={form.saving} onCancel={onClose} /></div>
      </form>
    </Modal>
  );
}

// ---------- Informe médico ----------

const REPORT_FIELDS = ["titulo", "tipo", "fecha", "contenido"];
const REPORT_TYPES = ["consulta", "alta", "prueba", "quirurgico", "otro"];

export function ReportForm({ patientId, report, onClose, onSaved }) {
  const { t } = useLocale();
  const form = useForm(
    report ? { ...report } : { titulo: "", tipo: "consulta", fecha: todayKey(), contenido: "" },
    (values) => (report
      ? apiSend(`/informes/${report.id}`, "PATCH", changes(report, values, REPORT_FIELDS))
      : apiSend("/informes", "POST", { paciente_id: patientId, ...clean(values, REPORT_FIELDS) })),
    onSaved,
  );
  const { bind, errors } = form;
  return (
    <Modal title={t(report ? "editReport" : "newReport")} onClose={onClose} wide>
      <form onSubmit={form.onSubmit} className="form-grid" noValidate>
        {form.formError && <div className="span-all"><Notice>{form.formError}</Notice></div>}
        <Field label={t("reportTitle")} error={errors.titulo} className="span-all"><input className="field" {...bind("titulo")} dir="auto" /></Field>
        <Field label={t("reportType")} error={errors.tipo}>
          <select className="field" {...bind("tipo")}>{REPORT_TYPES.map((tipo) => <option key={tipo} value={tipo}>{t(`type_${tipo}`)}</option>)}</select>
        </Field>
        <Field label={t("date")} error={errors.fecha}><input className="field" type="date" {...bind("fecha")} /></Field>
        <Field label={t("reportContent")} error={errors.contenido} className="span-all"><textarea className="field" rows={10} {...bind("contenido")} dir="auto" /></Field>
        <div className="span-all"><FormActions saving={form.saving} onCancel={onClose} /></div>
      </form>
    </Modal>
  );
}

// ---------- Medicación ----------

const MEDICATION_FIELDS = ["nombre", "dosis", "frecuencia", "via", "fecha_inicio", "fecha_fin", "notas"];
const ROUTES = ["oral", "intravenosa", "intramuscular", "subcutanea", "topica", "inhalada", "otra"];

export function MedicationForm({ patientId, medication, onClose, onSaved }) {
  const { t } = useLocale();
  const form = useForm(
    medication
      ? Object.fromEntries(MEDICATION_FIELDS.map((f) => [f, medication[f] ?? ""]))
      : { nombre: "", dosis: "", frecuencia: "", via: "oral", fecha_inicio: todayKey(), fecha_fin: "", notas: "" },
    (values) => (medication
      ? apiSend(`/medicaciones/${medication.id}`, "PATCH", changes(medication, values, MEDICATION_FIELDS))
      : apiSend("/medicaciones", "POST", { paciente_id: patientId, ...clean(values, MEDICATION_FIELDS) })),
    onSaved,
  );
  const { bind, errors } = form;
  return (
    <Modal title={t(medication ? "editMedication" : "newMedication")} onClose={onClose} wide>
      <form onSubmit={form.onSubmit} className="form-grid" noValidate>
        {form.formError && <div className="span-all"><Notice>{form.formError}</Notice></div>}
        <Field label={t("medicationName")} error={errors.nombre} className="span-all"><input className="field" {...bind("nombre")} dir="auto" /></Field>
        <Field label={t("dose")} error={errors.dosis}><input className="field" {...bind("dosis")} dir="auto" /></Field>
        <Field label={t("frequency")} error={errors.frecuencia}><input className="field" {...bind("frecuencia")} dir="auto" /></Field>
        <Field label={t("route")} error={errors.via} optional>
          <select className="field" {...bind("via")}><option value="">—</option>{ROUTES.map((via) => <option key={via} value={via}>{t(`route_${via}`)}</option>)}</select>
        </Field>
        <Field label={t("startDate")} error={errors.fecha_inicio}><input className="field" type="date" {...bind("fecha_inicio")} /></Field>
        <Field label={t("endDate")} error={errors.fecha_fin} optional><input className="field" type="date" {...bind("fecha_fin")} /></Field>
        <Field label={t("notes")} error={errors.notas} optional className="span-all"><textarea className="field" rows={2} {...bind("notas")} dir="auto" /></Field>
        <div className="span-all"><FormActions saving={form.saving} onCancel={onClose} /></div>
      </form>
    </Modal>
  );
}

// ---------- Videoconsulta ----------

export function VideoForm({ patientId, onClose, onSaved }) {
  const { t, formatDate } = useLocale();
  const [patient, setPatient] = useState(patientId ?? null);
  // Citas activas y sin videoconsulta del paciente elegido ({ patient, items } para saber de quién son).
  const [loaded, setLoaded] = useState(null);
  useEffect(() => {
    if (!patient) return;
    const now = new Date().toISOString().slice(0, 10);
    apiFetch(`/citas?paciente_id=${patient}&desde=${now}`)
      .then((items) => setLoaded({ patient, items: items.filter((a) => ["pendiente", "confirmada"].includes(a.estado) && !a.videoconsulta_id) }))
      .catch(() => setLoaded({ patient, items: [] }));
  }, [patient]);
  const appointments = patient && loaded?.patient === patient ? loaded.items : null;
  const form = useForm({ cita_id: "" }, (values) => apiSend("/videoconsultas", "POST", { cita_id: toNumber(values.cita_id) }), onSaved);
  const { bind, errors } = form;
  return (
    <Modal title={t("newVideo")} onClose={onClose}>
      <form onSubmit={form.onSubmit} className="form-grid" noValidate>
        {form.formError && <div className="span-all"><Notice>{form.formError}</Notice></div>}
        {!patientId && <div className="span-all"><span className="field-label">{t("patient")}</span><PatientPicker value={patient} onChange={setPatient} /></div>}
        {appointments && appointments.length === 0 && <div className="span-all"><Notice tone="warning">{t("noActiveAppointments")}</Notice></div>}
        {appointments && appointments.length > 0 && (
          <Field label={t("selectAppointment")} error={errors.cita_id} className="span-all">
            <select className="field" {...bind("cita_id")}>
              <option value="">—</option>
              {appointments.map((a) => <option key={a.id} value={a.id}>{formatDate(a.fecha)} · {a.especialidad} · {a.medico}</option>)}
            </select>
          </Field>
        )}
        <div className="span-all"><FormActions saving={form.saving} onCancel={onClose} label="newVideo" /></div>
      </form>
    </Modal>
  );
}
