-- SOLO LECTURA. Ejecutar en SQL Editor del proyecto original.
-- Exportar el resultado a un archivo privado. No subirlo a GitHub.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT jsonb_build_object(
 'format', 'amh-hidrologia-export-v1',
 'exported_at', now(),
 'profiles', coalesce((SELECT jsonb_agg(jsonb_build_object(
   'id', p.id, 'email', u.email, 'full_name', p.full_name,
   'institution', p.institution, 'municipality', p.municipality,
   'is_admin', p.is_admin, 'created_at', p.created_at,
   'last_access_at', p.last_access_at
 )) FROM public.profiles p JOIN auth.users u ON u.id=p.id), '[]'::jsonb),
 'progress', coalesce((SELECT jsonb_agg(to_jsonb(p)) FROM public.course_progress p), '[]'::jsonb),
 'activities', coalesce((SELECT jsonb_agg(to_jsonb(a)) FROM public.activity_completions a), '[]'::jsonb),
 'attempts', coalesce((SELECT jsonb_agg(to_jsonb(a)-'answers') FROM public.exam_attempts a), '[]'::jsonb),
 'certificates', coalesce((SELECT jsonb_agg(to_jsonb(c)) FROM public.certificates c), '[]'::jsonb)
) AS export_json;
COMMIT;
