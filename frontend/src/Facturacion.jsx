import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import { apiSend } from "./apiClient";
import { useLocale } from "./localeContext";
import { useResource } from "./useResource";
import { DepositForm, InvoiceForm } from "./Formularios";
import { DepositsTable } from "./PacienteFicha";
import { EmptyState, Notice, PageHeading, ResourceState, StatusBadge } from "./Ui";
import { errorText, useCanEdit } from "./permisos";

const STATUS = {
  facturas: [["", "all"], ["pendiente", "pending"], ["pagada", "paid"]],
  fianzas: [["", "all"], ["pendiente", "pending"], ["pagada", "paid"], ["devuelta", "returned"]],
};

export default function Facturacion() {
  const { t, formatDate, currency, number } = useLocale();
  const canEdit = useCanEdit();
  const [tab, setTab] = useState("facturas");
  const [estado, setEstado] = useState("");
  const [modal, setModal] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(null);
  const resource = useResource([`/${tab}${estado ? `?estado=${estado}` : ""}`]);
  const items = resource.data?.[0] ?? [];
  const total = items.reduce((sum, item) => sum + (tab === "facturas" ? item.total : item.importe), 0);

  function saved() { setModal(null); setNotice({ tone: "success", text: t("savedOk") }); resource.reload(); }
  async function act(key, request) {
    setBusy(key); setNotice(null);
    try { await request(); saved(); } catch (error) { setNotice({ tone: "error", text: errorText(error, t) }); } finally { setBusy(null); }
  }

  return (
    <>
      <PageHeading title={t("billing")} description={t("billingIntro")}>
        {canEdit && <button className="button button-primary" onClick={() => setModal(tab === "facturas" ? "invoice" : "deposit")}>
          <Plus size={16} aria-hidden="true" />{t(tab === "facturas" ? "newInvoice" : "newDeposit")}</button>}
      </PageHeading>
      <div className="toolbar">
        <div className="segmented" role="group" aria-label={t("billing")}>
          {[["facturas", "invoices"], ["fianzas", "deposits"]].map(([key, label]) => (
            <button key={key} aria-pressed={tab === key} onClick={() => { setTab(key); setEstado(""); setNotice(null); }}>{t(label)}</button>
          ))}
        </div>
        <label><span className="sr-only">{t("status")}</span>
          <select className="field" value={estado} onChange={(e) => setEstado(e.target.value)}>
            {STATUS[tab].map(([value, label]) => <option key={value} value={value}>{label === "all" ? t("allStatuses") : t(label)}</option>)}
          </select>
        </label>
        {!resource.loading && !resource.error && <p className="meta toolbar-grow text-end">{number(items.length)} · {t("total")}: <strong>{currency(total)}</strong></p>}
      </div>
      {notice && <div className="mb-4"><Notice tone={notice.tone}>{notice.text}</Notice></div>}
      {resource.loading || resource.error ? <ResourceState resource={resource} /> : (
        <section className="panel">
          {tab === "facturas" ? (items.length === 0 ? <EmptyState>{t("noInvoices")}</EmptyState> : (
            <div className="data-table"><table>
              <thead><tr><th>{t("invoiceNumber")}</th><th>{t("patient")}</th><th>{t("issued")}</th><th>{t("concept")}</th><th className="numeric">{t("total")}</th><th>{t("status")}</th>{canEdit && <th><span className="sr-only">{t("actions")}</span></th>}</tr></thead>
              <tbody>{items.map((f) => (
                <tr key={f.id}>
                  <td><Link className="row-link" to={`/facturas/${f.id}`}>{f.numero}</Link></td>
                  <td><Link className="row-link" to={`/pacientes/${f.paciente_id}`} dir="auto">{f.paciente_nombre}</Link></td>
                  <td>{formatDate(f.fecha_emision)}</td><td dir="auto">{f.concepto}</td>
                  <td className="numeric font-semibold">{currency(f.total)}</td><td><StatusBadge status={f.estado} /></td>
                  {canEdit && <td className="row-actions">
                    <button className="button button-secondary" disabled={busy === f.id}
                      onClick={() => act(f.id, () => apiSend(`/facturas/${f.id}/estado`, "POST", { estado: f.estado === "pagada" ? "pendiente" : "pagada" }))}>
                      {t(f.estado === "pagada" ? "markPending" : "markPaid")}</button>
                  </td>}
                </tr>
              ))}</tbody>
            </table></div>
          )) : (
            <DepositsTable deposits={items} canEdit={canEdit} busy={busy} act={act} showPatient onEdit={(item) => setModal({ deposit: item })} />
          )}
        </section>
      )}
      {modal === "invoice" && <InvoiceForm onClose={() => setModal(null)} onSaved={saved} />}
      {(modal === "deposit" || modal?.deposit) && <DepositForm deposit={modal?.deposit} onClose={() => setModal(null)} onSaved={saved} />}
    </>
  );
}
