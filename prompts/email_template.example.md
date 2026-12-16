<!--
Plantilla del correo que envía 'kepler send'.

- La primera línea "Asunto:" es el asunto; todo lo que sigue es el cuerpo.
- Para personalizarla ejecuta 'kepler config --email-template': se creará una copia
  en ~/.kepler/email_template.md que no se pierde al actualizar Kepler.
- Este bloque de comentario no se envía.

Variables disponibles:
  {greeting}      buenos días / buenas tardes / buenas noches (según la hora de envío)
  {month}         mes del reporte en minúsculas (noviembre)
  {month_title}   mes del reporte con mayúscula (Noviembre)
  {year}          año del reporte (2026)
  {sender_name}   tu nombre configurado en 'kepler config --email-setup'
  {company_name}  empresa configurada en 'kepler config --company'
  {attachments}   lista de archivos adjuntos (uno por línea)
-->
Asunto: Resumen de actividades - {month_title} {year} - {sender_name}

Estimados, {greeting}.

Adjunto el resumen de actividades correspondiente al mes de {month} de {year}.

Quedo atento(a) ante cualquier consulta.

Saludos,
{sender_name}
