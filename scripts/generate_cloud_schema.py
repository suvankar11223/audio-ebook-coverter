"""Populate a CLI-created initial migration from models plus explicit RLS policies."""
import os
from pathlib import Path
import sys

os.environ["DATA_BACKEND"]="local"
os.environ["DATABASE_URL"]="sqlite://"
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy.schema import CreateTable, CreateIndex
from sqlalchemy.dialects import postgresql
from app.database import Base
import app.models

ROOT_POLICIES = """
CREATE TABLE public.profiles (
 id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
 display_name text NOT NULL DEFAULT '', created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE public.user_preferences (
 user_id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
 reading_size integer NOT NULL DEFAULT 20 CHECK(reading_size IN(20,22,24,28)),
 language text NOT NULL DEFAULT 'or', updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE public.user_feedback (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
 project_id varchar(36) REFERENCES public.projects(id) ON DELETE CASCADE,
 content text NOT NULL CHECK(length(content) BETWEEN 1 AND 4000), created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE public.usage_events (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), project_id varchar(36) REFERENCES public.projects(id) ON DELETE CASCADE,
 user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
 event text NOT NULL, units bigint NOT NULL DEFAULT 0, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX usage_events_user_idx ON public.usage_events(user_id);
CREATE INDEX user_feedback_user_idx ON public.user_feedback(user_id);
CREATE INDEX user_feedback_project_idx ON public.user_feedback(project_id);
CREATE INDEX usage_events_project_idx ON public.usage_events(project_id);
CREATE UNIQUE INDEX one_active_job_per_project ON public.processing_jobs(project_id) WHERE status IN ('queued','running');
CREATE INDEX jobs_claim_idx ON public.processing_jobs(status,lease_until,created_at);
CREATE UNIQUE INDEX one_storage_asset_per_kind ON public.storage_assets(project_id,kind);
CREATE TABLE public.schema_revisions(version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now());
INSERT INTO public.schema_revisions(version) VALUES('persistent_publishing_v1');
"""


def policy(table, expression, read_only=False):
    statements=[f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;",f"REVOKE ALL ON public.{table} FROM anon, authenticated;",f"GRANT SELECT ON public.{table} TO authenticated;",f'CREATE POLICY "own_rows_select" ON public.{table} FOR SELECT TO authenticated USING ({expression});']
    if not read_only:
        statements.extend([f"GRANT INSERT,UPDATE,DELETE ON public.{table} TO authenticated;",f'CREATE POLICY "own_rows_insert" ON public.{table} FOR INSERT TO authenticated WITH CHECK ({expression});',f'CREATE POLICY "own_rows_update" ON public.{table} FOR UPDATE TO authenticated USING ({expression}) WITH CHECK ({expression});',f'CREATE POLICY "own_rows_delete" ON public.{table} FOR DELETE TO authenticated USING ({expression});'])
    statements.append(f"GRANT ALL ON public.{table} TO service_role;")
    return "\n".join(statements)


def schema():
    dialect=postgresql.dialect()
    sections=["-- Initial schema: authenticated ownership, private objects, and durable job checkpoints."]
    for table in Base.metadata.sorted_tables:
        sections.append(str(CreateTable(table).compile(dialect=dialect))+";")
        sections.extend(str(CreateIndex(index).compile(dialect=dialect))+";" for index in table.indexes)
    sections.append(ROOT_POLICIES)
    sections.append(policy("projects","user_id = (select auth.uid())::text"))
    for name in ["transcript_segments","chapters","knowledge_units","project_preferences","editorial_versions","storage_assets","processing_jobs"]:
        expression=f"EXISTS (SELECT 1 FROM public.projects p WHERE p.id = {name}.project_id AND p.user_id = (select auth.uid())::text)"
        sections.append(policy(name,expression,read_only=name in {"storage_assets","processing_jobs"}))
    sections.append(policy("content_blocks","EXISTS (SELECT 1 FROM public.chapters c JOIN public.projects p ON p.id=c.project_id WHERE c.id=content_blocks.chapter_id AND p.user_id=(select auth.uid())::text)"))
    for table,column,read_only in [("profiles","id",False),("user_preferences","user_id",False),("user_feedback","user_id",False),("usage_events","user_id",True)]:
        expression=f"{column} = (select auth.uid())"
        if table=="user_feedback":expression+=" AND (project_id IS NULL OR EXISTS(SELECT 1 FROM public.projects p WHERE p.id=project_id AND p.user_id=(select auth.uid())::text))"
        sections.append(policy(table,expression,read_only))
    sections.append("ALTER TABLE public.schema_revisions ENABLE ROW LEVEL SECURITY; REVOKE ALL ON public.schema_revisions FROM anon, authenticated; GRANT SELECT ON public.schema_revisions TO service_role;")
    for bucket in ["recordings","audio-chunks","ebooks","covers","manuscripts"]:
        sections.append(f"INSERT INTO storage.buckets(id,name,public,file_size_limit) VALUES('{bucket}','{bucket}',false,41943040) ON CONFLICT(id) DO NOTHING;")
    expression="bucket_id IN ('recordings','audio-chunks','ebooks','covers','manuscripts') AND (storage.foldername(name))[1] = (select auth.uid())::text"
    sections.append(f'''CREATE POLICY "studio_objects_select" ON storage.objects FOR SELECT TO authenticated USING ({expression});''')
    # Object mutation is worker-only; clients cannot forge a complete manifest or exceed quotas directly.
    sections.append("GRANT USAGE ON SCHEMA public TO authenticated, service_role;")
    sections.append("ALTER PUBLICATION supabase_realtime ADD TABLE public.projects, public.processing_jobs;")
    sections.append("COMMENT ON TABLE public.processing_jobs IS 'Persistent lease-based jobs; only the worker writes states. User access is read-only under RLS.';")
    return "\n\n".join(sections)+"\n"


if __name__=="__main__":
    target=next(Path("supabase/migrations").glob("*_persistent_publishing.sql"))
    target.write_text("\n".join(line.rstrip() for line in schema().splitlines())+"\n",encoding="utf-8")
    print(f"Generated reviewed model schema and ownership policies in {target.name}")
