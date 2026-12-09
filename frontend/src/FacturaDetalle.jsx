import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Pencil, Printer } from "lucide-react";
import { apiSend } from "./apiClient";
import { useLocale } from "./localeContext";
import { useResource } from "./useResource";
import { InvoiceForm } from "./Formularios";
import { Brand, Notice, ResourceState, StatusBadge } from "./Ui";
import { errorText, useCanEdit } from "./permisos";

export default function FacturaDetalle() {
  const { id } = useParams();
  const { t, formatDate, currency, number } = useLocale();
  const canEdit = useCanEdit();
  const resource = useResource([`/facturas/${id}`]);
  const [editing, setEditing] = useState(false);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  if (resource.loading || resource.error) return <ResourceState resource={resource} />;
  const invoice = resource.data[0];
  const patient = invoice.paciente;

  async function toggle() {
    setBusy(true); setNotice(null);
    try {
      await apiSend(`/facturas/${invoice.id}/estado`, "POST", { estado: invoice.estado === "pagada" ? "pendiente" : "pagada" });
      setNotice({ tone: "success", text: t("savedOk") }); resource.reload();
    } catch (error) { setNotice({ tone: "error", text: errorText(error, t) }); } finally { setBusy(false); }
  }

  return (
    <>
      <div className="no-print invoice-toolbar">
        <Link to="/facturacion" className="text-link"><ArrowLeft className="direction-arrow" size={15} aria-hidden="true" />{t("billing")}</Link>
        <div className="page-actions">
          {canEdit && invoice.estado === "pendiente" && <button className="button button-secondary" onClick={() => setEditing(true)}><Pencil size={16} aria-hidden="true" />{t("edit")}</button>}
          {canEdit && <button className="button button-secondary" disabled={busy} onClick={toggle}>{t(invoice.estado === "pagada" ? "markPending" : "markPaid")}</button>}
          <button className="button button-primary" onClick={() => window.print()}><Printer size={16} aria-hidden="true" />{t("print")}</button>
        </div>
      </div>
      {notice && <div className="mb-4 no-print"><Notice tone={notice.tone}>{notice.text}</Notice></div>}
      <article className="invoice-sheet">
        <header className="invoice-head">
          <div><Brand /><p className="meta mt-2">{t("workspace")}</p></div>
          <div className="invoice-meta">
            <h1>{t("invoice")} <span dir="ltr">{invoice.numero}</span></h1>
            <p>{t("issued")}: {formatDate(invoice.fecha_emision)}</p>
            <p><StatusBadge status={invoice.estado} />{invoice.fecha_pago && <span className="meta"> · {t("paidOn", { date: formatDate(invoice.fecha_pago) })}</span>}</p>
          </div>
        </header>
        <section className="invoice-billto">
          <p className="field-label">{t("billTo")}</p>
          <p className="font-semibold" dir="auto">{patient?.nombre}</p>
          {patient?.pasaporte && <p className="meta">{t("passport")}: <bdi dir="ltr">{patient.pasaporte}</bdi></p>}
          {patient?.aseguradora && <p className="meta">{t("insurer")}: {patient.aseguradora}</p>}
          {patient?.email && <p className="meta" dir="ltr">{patient.email}</p>}
        </section>
        <div className="data-table invoice-table">
          <table>
            <thead><tr><th>{t("concept")}</th><th className="numeric">{t("quantity")}</th><th className="numeric">{t("unitPrice")}</th><th className="numeric">{t("amount")}</th></tr></thead>
            <tbody>{invoice.lineas.map((line) => (
              <tr key={line.id}><td dir="auto">{line.concepto}</td><td className="numeric">{number(line.cantidad)}</td><td className="numeric">{currency(line.precio_unitario)}</td><td className="numeric">{currency(line.importe)}</td></tr>
            ))}</tbody>
            <tfoot><tr><th colSpan={3} className="numeric">{t("total")}</th><td className="numeric invoice-total">{currency(invoice.total)}</td></tr></tfoot>
          </table>
        </div>
        {invoice.notas && <p className="message-text mt-4" dir="auto">{invoice.notas}</p>}
        <p className="meta invoice-footnote">{t("invoiceDemo")}</p>
      </article>
      {editing && <InvoiceForm invoice={invoice} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); setNotice({ tone: "success", text: t("savedOk") }); resource.reload(); }} />}
    </>
  );
}
