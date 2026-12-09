import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Video } from "lucide-react";
import { useLocale } from "./localeContext";
import { useResource } from "./useResource";
import { VideoForm } from "./Formularios";
import { EmptyState, PageHeading, ResourceState, StatusBadge } from "./Ui";
import { useCanEdit } from "./permisos";

export default function Videoconsultas() {
  const { t, formatDate } = useLocale();
  const canEdit = useCanEdit();
  const navigate = useNavigate();
  const [creating, setCreating] = useState(false);
  const resource = useResource(["/videoconsultas"]);
  if (resource.loading || resource.error) return <><PageHeading title={t("videoCalls")} description={t("videoIntro")} /><ResourceState resource={resource} /></>;
  const now = new Date().toISOString().slice(0, 10);
  const videos = resource.data[0];
  const upcoming = videos.filter((v) => v.estado === "programada" && v.fecha.slice(0, 10) >= now);
  const past = videos.filter((v) => !upcoming.includes(v)).reverse();

  const list = (items) => items.length === 0 ? <EmptyState>{t("noVideos")}</EmptyState> : items.map((v) => (
    <article key={v.id} className="list-row">
      <time className="list-date" dateTime={v.fecha}>{formatDate(v.fecha)}</time>
      <div className="flex-1 min-w-[160px]">
        <Link className="row-link font-semibold" to={`/pacientes/${v.paciente_id}`} dir="auto">{v.paciente_nombre}</Link>
        <p className="meta">{v.medico}</p>
      </div>
      <StatusBadge status={v.estado} kind="video" />
      <Link className="button button-secondary" to={`/videoconsultas/${v.id}`}><Video size={16} aria-hidden="true" />{t(v.estado === "programada" ? "joinRoom" : "view")}</Link>
    </article>
  ));

  return (
    <>
      <PageHeading title={t("videoCalls")} description={t("videoIntro")}>
        {canEdit && <button className="button button-primary" onClick={() => setCreating(true)}><Video size={16} aria-hidden="true" />{t("newVideo")}</button>}
      </PageHeading>
      <section className="panel mb-6"><div className="panel-heading"><h2>{t("upcoming")}</h2></div>{list(upcoming)}</section>
      <section className="panel"><div className="panel-heading"><h2>{t("pastVideos")}</h2></div>{list(past)}</section>
      {creating && <VideoForm onClose={() => setCreating(false)} onSaved={(video) => navigate(`/videoconsultas/${video.id}`)} />}
    </>
  );
}
