import { useState } from "react";
import { Routes, Route, Link, Navigate } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { getToken, login } from "./apiClient";
import { useLocale } from "./localeContext";
import LanguageSelector from "./LanguageSelector";
import { Brand, Notice, PageHeading } from "./Ui";
import Inicio from "./Inicio";
import Asistente from "./Asistente";
import Mensajes from "./Mensajes";
import Buzon from "./Buzon";
import Pacientes from "./Pacientes";
import PacienteFicha from "./PacienteFicha";
import Calendario from "./Calendario";
import Facturacion from "./Facturacion";
import FacturaDetalle from "./FacturaDetalle";
import Videoconsultas from "./Videoconsultas";
import VideoSala from "./VideoSala";
import Estadisticas from "./Estadisticas";
import Ajustes from "./Ajustes";
import Auditoria from "./Auditoria";
import Layout from "./Layout";

const DEMO_EMAIL = "coordinador@anisa.dev";
const DEMO_PASSWORD = "coord123";

function App() {
  const { t } = useLocale();
  const [token, setToken] = useState(getToken());
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  async function entrar(correo, clave) {
    if (loading) return;
    setError(null);
    setLoading(true);
    try {
      await login(correo, clave);
      setToken(getToken());
    } catch (err) {
      setError(err.status === 401 ? "invalidLogin" : "loginError");
    } finally {
      setLoading(false);
    }
  }

  function manejarLogin(evento) {
    evento.preventDefault();
    entrar(email, password);
  }

  // Cuenta pública de demostración (rol coordinador): permite probar la demo con un clic.
  function entrarComoDemo() {
    entrar(DEMO_EMAIL, DEMO_PASSWORD);
  }

  if (!token) return (
    <div className="login-shell">
      <section className="login-story">
        <Brand />
        <div><h1>{t("loginTitle")}</h1><p>{t("loginIntro")}</p></div>
        <p className="meta">{t("demoNote")}</p>
      </section>
      <div className="login-form-area">
        <div className="login-toolbar"><Brand /><LanguageSelector /></div>
        <form onSubmit={manejarLogin} className="login-form" aria-busy={loading}>
          <h2>{t("signIn")}</h2>
          <p className="muted">{t("signInIntro")}</p>
          <div className="login-fields">
            <button type="button" onClick={entrarComoDemo} disabled={loading} className="button button-primary">
              {t("demoAccess")}<ArrowRight className="direction-arrow" size={16} aria-hidden="true" />
            </button>
            <p className="meta login-divider">{t("orSignIn")}</p>
            <div>
              <label className="field-label" htmlFor="login-email">{t("email")}</label>
              <input id="login-email" type="email" autoComplete="username" required dir="ltr"
                value={email} onChange={(e) => setEmail(e.target.value)} className="field" />
            </div>
            <div>
              <label className="field-label" htmlFor="login-password">{t("password")}</label>
              <input id="login-password" type="password" autoComplete="current-password" required
                value={password} onChange={(e) => setPassword(e.target.value)} className="field" />
            </div>
            {error && <Notice>{t(error)}</Notice>}
            <button type="submit" disabled={loading} className="button button-secondary">
              {t(loading ? "signingIn" : "signIn")}<ArrowRight className="direction-arrow" size={16} aria-hidden="true" />
            </button>
            {loading && <p role="status" className="meta">{t("coldStart")}</p>}
          </div>
        </form>
      </div>
    </div>
  );

  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Inicio />} />
        <Route path="/pacientes" element={<Pacientes />} />
        <Route path="/pacientes/:id" element={<PacienteFicha />} />
        <Route path="/citas" element={<Calendario />} />
        <Route path="/calendario" element={<Navigate to="/citas" replace />} />
        <Route path="/videoconsultas" element={<Videoconsultas />} />
        <Route path="/videoconsultas/:id" element={<VideoSala />} />
        <Route path="/buzon" element={<Buzon />} />
        <Route path="/mensajes" element={<Mensajes />} />
        <Route path="/asistente" element={<Asistente />} />
        <Route path="/facturacion" element={<Facturacion />} />
        <Route path="/facturas/:id" element={<FacturaDetalle />} />
        <Route path="/estadisticas" element={<Estadisticas />} />
        <Route path="/auditoria" element={<Auditoria />} />
        <Route path="/ajustes" element={<Ajustes />} />
        <Route path="*" element={<><PageHeading title={t("notFound")} /><Link className="button button-primary" to="/">{t("goHome")}</Link></>} />
      </Routes>
    </Layout>
  );
}

export default App;
