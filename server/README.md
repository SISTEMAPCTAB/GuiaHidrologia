# Despliegue aislado — Guía Hidrología

**No ejecutar sobre el servidor productivo sin pruebas previas.** No modificar configuración, servicios, puertos ni directorios del Modelo Hidrológico.

- Instalar en un usuario de servicio independiente y directorio /opt/guia-hidrologia.
- Base SQLite fuera del directorio web: /var/lib/guia-hidrologia/guia.sqlite3.
- Crear entorno virtual e instalar server/requirements.txt.
- Configurar variables GUIA_DB, GUIA_PREFIX=/guia-hidrologia, GUIA_ORIGIN=https://modhidrologicotabrsamh.tech y GUIA_EXAM_KEY (20 respuestas vigentes, archivo privado con permisos 0600; extraer de la función académica anterior).
- Arrancar desde el repositorio: uvicorn server.app:app --host 127.0.0.1 --port 8765. Antes verificar que el puerto esté libre.
- En entorno de pruebas HTTPS, publicar únicamente los recursos estáticos necesarios y enviar /guia-hidrologia/api/ al servicio local, quitando ese prefijo de la URL upstream. No publicar el repositorio entero, .git, SQL, código servidor ni archivos de configuración privada.
- Verificar /api/health y las operaciones con una cuenta ficticia.
- Configurar GA4 con el ID real únicamente después de validar consentimiento y aviso de privacidad.
- Antes de producción, exportar de Supabase usuarios, avances, intentos y certificados; reconciliar folios históricos y preparar recuperación de cuentas. No eliminar la instancia anterior.
- Pendiente: integración de interfaz, migración histórica, pruebas de navegador y revisión de seguridad. El API no debe considerarse listo para producción. Las actividades siguen el contrato del cliente anterior y requieren revisión de integridad académica.
