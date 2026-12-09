import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Copy, ExternalLink, Video } from "lucide-react";
import { apiSend } from "./apiClient";
import { useLocale } from "./localeContext";
import { useResource } from "./useResource";
import { Notice, ResourceState, StatusBadge } from "./Ui";
import { errorText, useCanEdit } from "./permisos";

export default function VideoSala() {
  const { id } = useParams();
  const { t, formatDate } = useLocale();
  const canEdit = useCanEdit();
  const resource = useResource([`/videoconsultas/${id}`]);
  const [joined, setJoined] = useState(false);
  const [notice, setNotice] = useState(null);
  if (resource.loading || resource.error) return <ResourceState resource={resource} />;
  const video = resource.data[0];
  const open = video.estado === "programada";

  async function copy() {
    try { await navigator.clipboard.writeText(video.enlace); setNotice({ tone: "success", text: t("linkCopied") }); }
    catch { setNotice({ tone: "warning", text: video.enlace }); }
  }
  async function setState(estado) {
    try { await apiSend(`/videoconsultas/${video.id}/estado`, "POST", { estado }); setJoined(false); resource.reload(); }
    catch (error) { setNotice({ tone: "error", text: errorText(error, t) }); }
  }

  return (
    <>
      <Link to="/videoconsultas" className="text-link mb-3"><ArrowLeft className="direction-arrow" size={15} aria-hidden="true" />{t("videoCalls")}</Link>
      <header className="record-header">
        <div className="min-w-0">
          <h1>{t("videoRoom")}</h1>
          <p className="meta mt-1"><Link className="row-link" to={`/pacientes/${video.paciente_id}`} dir="auto">{video.paciente_nombre}</Link> · {video.medico} · {formatDate(video.fecha)} · <StatusBadge status={video.estado} kind="video" /></p>
        </div>
        <div className="page-actions">
          <button className="button button-secondary" onClick={copy}><Copy size={16} aria-hidden="true" />{t("copyLink")}</button>
          <a className="button button-secondary" href={video.enlace} target="_blank" rel="noopener noreferrer"><ExternalLink size={16} aria-hidden="true" />{t("openNewTab")}</a>
          {canEdit && open && <button className="button button-secondary" onClick={() => setState("finalizada")}>{t("markFinished")}</button>}
          {canEdit && open && <button className="button button-danger" onClick={() => setState("cancelada")}>{t("cancelVideo")}</button>}
        </div>
      </header>
      {notice && <div className="mb-4"><Notice tone={notice.tone}>{notice.text}</Notice></div>}
      <p className="meta mb-4">{t("videoNote")}</p>
      {open && (joined ? (
        <iframe className="video-frame" src={`${video.enlace}#config.prejoinPageEnabled=true`} title={t("videoRoom")}
          allow="camera; microphone; fullscreen; display-capture; autoplay" />
      ) : (
        <div className="video-placeholder">
          <Video size={32} aria-hidden="true" />
          <button className="button button-primary" onClick={() => setJoined(true)}>{t("joinRoom")}</button>
          <p className="meta" dir="ltr">{video.enlace}</p>
        </div>
      ))}
    </>
  );
}
