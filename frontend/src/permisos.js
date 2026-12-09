import { messages } from "./translations";
import { useUsuario } from "./usuarioContext";

// ---------- Permisos ----------

export const OPERATIONAL_ROLES = ["admin", "coordinador", "administrativo"];

/** true si el usuario puede crear y modificar datos (mismo criterio que `puede_actuar` en la API). */
export function useCanEdit() {
  const user = useUsuario();
  return OPERATIONAL_ROLES.includes(user?.rol);
}



/** Texto claro y traducido para un error de la API. */
export function errorText(error, t) {
  const code = error?.detail?.codigo;
  if (code && messages[`err_${code}`]) return t(`err_${code}`);
  if (error?.status === 403) return t("accessDenied");
  if (error?.status === 422) return t("invalidFields");
  if (error?.status === 404) return t("notFound");
  return t("saveError");
}
