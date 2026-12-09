import { useEffect, useState } from "react";
import { apiFetch } from "./apiClient";

const EVENTO = "anisa:buzon";

/** Avisa a la barra lateral y al Inicio de que el buzón ha cambiado (p. ej. un correo leído). */
export const avisarCambioBuzon = () => window.dispatchEvent(new Event(EVENTO));

/** Recuento de correos sin leer. Si el buzón no está disponible (API sin la migración, sin
 * permisos…) devuelve null y la interfaz simplemente no muestra el contador. */
export function useBuzonResumen() {
  const [resumen, setResumen] = useState(null);
  useEffect(() => {
    let activo = true;
    const cargar = () => apiFetch("/buzon/resumen").then((datos) => activo && setResumen(datos)).catch(() => activo && setResumen(null));
    cargar();
    const intervalo = setInterval(cargar, 60000);
    window.addEventListener(EVENTO, cargar);
    return () => { activo = false; clearInterval(intervalo); window.removeEventListener(EVENTO, cargar); };
  }, []);
  return resumen;
}
