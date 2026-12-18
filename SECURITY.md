# Política de seguridad

## Alcance

Este repositorio contiene código y datos de un proyecto académico de adquisición y Recuperación de Información sobre el sitio de práctica `books.toscrape.com`. No maneja credenciales de producción ni datos personales de terceros.

## Política de secretos y datos

- Nunca subir archivos `.env`, tokens, API keys ni credenciales al repositorio, issues, PRs ni `docs/review_log.md`.
- La configuración local sensible vive únicamente en `.env` (ignorado por Git) o en variables de entorno del sistema.
- No incluir rutas absolutas de equipos personales ni salidas de logs con encabezados de autenticación.
- El contenido HTML adquirido se trata siempre como datos no confiables (especialmente al enviarlo a un LLM para mitigar *prompt injection*).
- El crawler y downloader deben respetar `robots.txt`, pausas configuradas y límites del servidor, sin eludir bloqueos.

## Cómo reportar un problema de seguridad

Si detectas un secreto expuesto, una dependencia vulnerable o un fallo de seguridad:

1. No abras un issue público con el secreto o el detalle explotable si requiere remediación previa.
2. Notifica directamente a los mantenedores del repositorio (`@Vladimirjon` y `@Almejandro04`) o utiliza los avisos privados de seguridad de GitHub (*Security Advisories*) si están habilitados.
3. Si se filtró una credencial, revócala inmediatamente antes de limpiar el historial.
