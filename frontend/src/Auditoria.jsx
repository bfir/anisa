import { useLocale } from "./localeContext";
import { useResource } from "./useResource";
import { EmptyState, PageHeading, ResourceState } from "./Ui";

function toolLabel(t, name) {
  const key = `tool_${name}`;
  const text = t(key);
  return text === key ? name : text;
}

function Json({ value }) {
  return <pre className="audit-json" dir="ltr">{JSON.stringify(value, null, 2)}</pre>;
}

export default function Auditoria() {
  const { t, formatDate } = useLocale();
  const resource = useResource(["/auditoria"]);
  if (resource.loading || resource.error) return <><PageHeading title={t("audit")} description={t("auditIntro")} /><ResourceState resource={resource} /></>;
  const records = resource.data[0];
  return (
    <>
      <PageHeading title={t("audit")} description={t("auditIntro")} />
      <section className="panel">
        {records.length === 0 ? <EmptyState>{t("noAudit")}</EmptyState> : records.map((record) => {
          const approval = record.pasos[0]?.aprobacion;
          const isAction = record.origen === "interfaz";
          return (
            <article key={record.id} className="audit-entry">
              <p className="meta">
                {formatDate(record.creado_en)} · {record.usuario_nombre || t("unknownUser")}
                {record.origen && <> · <span className={`status ${isAction ? "status-pendiente" : "status-confirmada"}`}>{t(`origin_${record.origen}`)}</span></>}
              </p>
              <h2 className="mt-2" dir="auto">{isAction ? toolLabel(t, record.pasos[0]?.herramienta) : record.pregunta}</h2>
              {!isAction && <p className="chat-text muted" dir="auto">{approval ? `${toolLabel(t, approval.herramienta)} · ${t(`approval_${approval.estado}`)}` : record.respuesta}</p>}
              {approval?.decidido_por?.nombre && <p className="meta mt-1">{t("decidedBy", { name: approval.decidido_por.nombre })} · {formatDate(approval.decidido_en?.replace("T", " "))}</p>}
              {record.pasos.length > 0 && (
                <details className="tool-details">
                  <summary>{t("toolSteps", { count: record.pasos.length })}</summary>
                  <ul>{record.pasos.map((step, index) => (
                    <li key={index}>
                      <strong>{toolLabel(t, step.herramienta)}</strong>{step.error && <span className="text-red-ink"> · {t("toolError")}: {step.error}</span>}
                      {step.argumentos && <><p className="mt-1">{t("data")}</p><Json value={step.argumentos} /></>}
                      {step.resultado && (isAction || approval) && <><p className="mt-1">{t("result")}</p><Json value={step.resultado} /></>}
                    </li>
                  ))}</ul>
                </details>
              )}
            </article>
          );
        })}
      </section>
    </>
  );
}
