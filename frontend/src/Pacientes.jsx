import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Search, UserPlus } from "lucide-react";
import { useLocale } from "./localeContext";
import { patientLanguages } from "./translations";
import { useResource } from "./useResource";
import { PatientForm } from "./Formularios";
import { EmptyState, PageHeading, ResourceState } from "./Ui";
import { useCanEdit } from "./permisos";

export default function Pacientes() {
  const { t, number } = useLocale();
  const navigate = useNavigate();
  const canEdit = useCanEdit();
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [includeInactive, setIncludeInactive] = useState(false);
  const [creating, setCreating] = useState(false);

  // Busca mientras se escribe, con una pequeña espera para no llamar a la API en cada tecla.
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query.trim()), 300);
    return () => clearTimeout(timer);
  }, [query]);

  const params = new URLSearchParams();
  if (search) params.set("q", search);
  if (includeInactive) params.set("incluir_bajas", "true");
  const resource = useResource([`/pacientes?${params}`]);
  const patients = resource.data?.[0] ?? [];

  return (
    <>
      <PageHeading title={t("patients")} description={t("patientsIntro")}>
        {canEdit && <button className="button button-primary" onClick={() => setCreating(true)}><UserPlus size={16} aria-hidden="true" />{t("newPatient")}</button>}
      </PageHeading>
      <div className="toolbar">
        <label className="search-input toolbar-grow">
          <span className="sr-only">{t("searchName")}</span>
          <Search size={17} aria-hidden="true" />
          <input className="field" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t("searchPatients")} autoComplete="off" />
        </label>
        <label className="checkbox"><input type="checkbox" checked={includeInactive} onChange={(e) => setIncludeInactive(e.target.checked)} />{t("showInactive")}</label>
      </div>
      {resource.loading || resource.error ? <ResourceState resource={resource} /> : (
        <section className="panel data-table">
          {patients.length === 0 ? <EmptyState>{t("noPatients")}</EmptyState> : (
            <table>
              <caption className="sr-only">{t("patientsCount", { count: number(patients.length) })}</caption>
              <thead><tr><th>{t("name")}</th><th>{t("country")}</th><th>{t("language")}</th><th>{t("insurer")}</th><th>{t("status")}</th></tr></thead>
              <tbody>
                {patients.map((patient) => (
                  <tr key={patient.id}>
                    <td><Link className="row-link" to={`/pacientes/${patient.id}`} dir="auto">{patient.nombre}</Link></td>
                    <td>{patient.pais || "—"}</td>
                    <td><bdi>{patientLanguages[patient.idioma] ?? patient.idioma}</bdi></td>
                    <td>{patient.aseguradora || "—"}</td>
                    <td>{patient.activo ? <span className="status status-confirmada">{t("activePatient")}</span> : <span className="status status-cancelada">{t("inactive")}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="meta table-footer">{t("patientsCount", { count: number(patients.length) })}</p>
        </section>
      )}
      {creating && <PatientForm onClose={() => setCreating(false)} onSaved={(patient) => navigate(`/pacientes/${patient.id}`)} />}
    </>
  );
}
