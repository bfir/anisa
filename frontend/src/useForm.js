import { useState } from "react";
import { fieldErrors } from "./apiClient";
import { useLocale } from "./localeContext";
import { errorText } from "./permisos";

/**
 * Estado y envío de un formulario: valores, errores por campo y error general.
 * `submit` recibe los valores y devuelve una promesa (la llamada a la API).
 */
export function useForm(initial, submit, onSaved) {
  const { t } = useLocale();
  const [values, setValues] = useState(initial);
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState(null);
  const [saving, setSaving] = useState(false);

  function bind(name) {
    return {
      name,
      value: values[name] ?? "",
      onChange: (event) => setValues((current) => ({ ...current, [name]: event.target.value })),
      "aria-invalid": errors[name] ? true : undefined,
    };
  }

  async function onSubmit(event) {
    event.preventDefault();
    if (saving) return;
    setSaving(true); setErrors({}); setFormError(null);
    try {
      const result = await submit(values);
      onSaved?.(result);
    } catch (error) {
      setErrors(fieldErrors(error));
      setFormError(errorText(error, t));
    } finally {
      setSaving(false);
    }
  }

  return { values, setValues, errors, formError, saving, bind, onSubmit };
}
