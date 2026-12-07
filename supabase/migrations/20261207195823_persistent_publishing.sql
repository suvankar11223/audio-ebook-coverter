-- Initial schema: authenticated ownership, private objects, and durable job checkpoints.


CREATE TABLE projects (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	title VARCHAR(240) NOT NULL,
	category VARCHAR(60) NOT NULL,
	style VARCHAR(60) NOT NULL,
	template VARCHAR(60) NOT NULL,
	original_filename VARCHAR(255) NOT NULL,
	original_path TEXT NOT NULL,
	normalized_path TEXT,
	duration_seconds FLOAT,
	audio_codec VARCHAR(60),
	audio_sample_rate INTEGER,
	channels INTEGER,
	file_size INTEGER NOT NULL,
	status VARCHAR(40) NOT NULL,
	stage VARCHAR(60) NOT NULL,
	stage_message TEXT NOT NULL,
	error_message TEXT,
	chunks JSON NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
)

;

CREATE INDEX ix_projects_user_id ON projects (user_id);


CREATE TABLE chapters (
	id VARCHAR(36) NOT NULL,
	project_id VARCHAR(36) NOT NULL,
	position INTEGER NOT NULL,
	title VARCHAR(240) NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE
)

;

CREATE INDEX ix_chapters_project_id ON chapters (project_id);


CREATE TABLE editorial_versions (
	id VARCHAR(36) NOT NULL,
	project_id VARCHAR(36) NOT NULL,
	target_id VARCHAR(36) NOT NULL,
	kind VARCHAR(20) NOT NULL,
	snapshot JSON NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(project_id) REFERENCES projects (id)
)

;

CREATE INDEX ix_editorial_versions_target_id ON editorial_versions (target_id);

CREATE INDEX ix_editorial_versions_project_id ON editorial_versions (project_id);


CREATE TABLE knowledge_units (
	id VARCHAR(36) NOT NULL,
	project_id VARCHAR(36) NOT NULL,
	kind VARCHAR(40) NOT NULL,
	content TEXT NOT NULL,
	source_segment_ids JSON NOT NULL,
	start_seconds FLOAT,
	end_seconds FLOAT,
	verification_status VARCHAR(30) NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE
)

;

CREATE INDEX ix_knowledge_units_project_id ON knowledge_units (project_id);


CREATE TABLE processing_jobs (
	id VARCHAR(36) NOT NULL,
	project_id VARCHAR(36) NOT NULL,
	kind VARCHAR(40) NOT NULL,
	status VARCHAR(30) NOT NULL,
	attempts INTEGER NOT NULL,
	lease_token VARCHAR(36),
	lease_until TIMESTAMP WITH TIME ZONE,
	error TEXT,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE
)

;

CREATE INDEX ix_processing_jobs_status ON processing_jobs (status);

CREATE INDEX ix_processing_jobs_project_id ON processing_jobs (project_id);


CREATE TABLE project_preferences (
	project_id VARCHAR(36) NOT NULL,
	speaker VARCHAR(240) NOT NULL,
	occasion VARCHAR(240) NOT NULL,
	glossary TEXT NOT NULL,
	local_only BOOLEAN NOT NULL,
	rights_confirmed BOOLEAN NOT NULL,
	PRIMARY KEY (project_id),
	FOREIGN KEY(project_id) REFERENCES projects (id)
)

;


CREATE TABLE storage_assets (
	id VARCHAR(36) NOT NULL,
	project_id VARCHAR(36) NOT NULL,
	kind VARCHAR(80) NOT NULL,
	manifest JSON NOT NULL,
	byte_count INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE
)

;

CREATE INDEX ix_storage_assets_project_id ON storage_assets (project_id);


CREATE TABLE transcript_segments (
	id VARCHAR(36) NOT NULL,
	project_id VARCHAR(36) NOT NULL,
	sequence INTEGER NOT NULL,
	start_seconds FLOAT NOT NULL,
	end_seconds FLOAT NOT NULL,
	text TEXT NOT NULL,
	confidence FLOAT,
	review_status VARCHAR(30) NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE
)

;

CREATE INDEX ix_transcript_segments_project_id ON transcript_segments (project_id);


CREATE TABLE content_blocks (
	id VARCHAR(36) NOT NULL,
	chapter_id VARCHAR(36) NOT NULL,
	position INTEGER NOT NULL,
	text TEXT NOT NULL,
	source_segment_ids JSON NOT NULL,
	review_status VARCHAR(30) NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(chapter_id) REFERENCES chapters (id) ON DELETE CASCADE
)

;

CREATE INDEX ix_content_blocks_chapter_id ON content_blocks (chapter_id);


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


ALTER TABLE public.projects ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.projects FROM anon, authenticated;
GRANT SELECT ON public.projects TO authenticated;
CREATE POLICY "own_rows_select" ON public.projects FOR SELECT TO authenticated USING (user_id = (select auth.uid())::text);
GRANT INSERT,UPDATE,DELETE ON public.projects TO authenticated;
CREATE POLICY "own_rows_insert" ON public.projects FOR INSERT TO authenticated WITH CHECK (user_id = (select auth.uid())::text);
CREATE POLICY "own_rows_update" ON public.projects FOR UPDATE TO authenticated USING (user_id = (select auth.uid())::text) WITH CHECK (user_id = (select auth.uid())::text);
CREATE POLICY "own_rows_delete" ON public.projects FOR DELETE TO authenticated USING (user_id = (select auth.uid())::text);
GRANT ALL ON public.projects TO service_role;

ALTER TABLE public.transcript_segments ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.transcript_segments FROM anon, authenticated;
GRANT SELECT ON public.transcript_segments TO authenticated;
CREATE POLICY "own_rows_select" ON public.transcript_segments FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = transcript_segments.project_id AND p.user_id = (select auth.uid())::text));
GRANT INSERT,UPDATE,DELETE ON public.transcript_segments TO authenticated;
CREATE POLICY "own_rows_insert" ON public.transcript_segments FOR INSERT TO authenticated WITH CHECK (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = transcript_segments.project_id AND p.user_id = (select auth.uid())::text));
CREATE POLICY "own_rows_update" ON public.transcript_segments FOR UPDATE TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = transcript_segments.project_id AND p.user_id = (select auth.uid())::text)) WITH CHECK (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = transcript_segments.project_id AND p.user_id = (select auth.uid())::text));
CREATE POLICY "own_rows_delete" ON public.transcript_segments FOR DELETE TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = transcript_segments.project_id AND p.user_id = (select auth.uid())::text));
GRANT ALL ON public.transcript_segments TO service_role;

ALTER TABLE public.chapters ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.chapters FROM anon, authenticated;
GRANT SELECT ON public.chapters TO authenticated;
CREATE POLICY "own_rows_select" ON public.chapters FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = chapters.project_id AND p.user_id = (select auth.uid())::text));
GRANT INSERT,UPDATE,DELETE ON public.chapters TO authenticated;
CREATE POLICY "own_rows_insert" ON public.chapters FOR INSERT TO authenticated WITH CHECK (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = chapters.project_id AND p.user_id = (select auth.uid())::text));
CREATE POLICY "own_rows_update" ON public.chapters FOR UPDATE TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = chapters.project_id AND p.user_id = (select auth.uid())::text)) WITH CHECK (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = chapters.project_id AND p.user_id = (select auth.uid())::text));
CREATE POLICY "own_rows_delete" ON public.chapters FOR DELETE TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = chapters.project_id AND p.user_id = (select auth.uid())::text));
GRANT ALL ON public.chapters TO service_role;

ALTER TABLE public.knowledge_units ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.knowledge_units FROM anon, authenticated;
GRANT SELECT ON public.knowledge_units TO authenticated;
CREATE POLICY "own_rows_select" ON public.knowledge_units FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = knowledge_units.project_id AND p.user_id = (select auth.uid())::text));
GRANT INSERT,UPDATE,DELETE ON public.knowledge_units TO authenticated;
CREATE POLICY "own_rows_insert" ON public.knowledge_units FOR INSERT TO authenticated WITH CHECK (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = knowledge_units.project_id AND p.user_id = (select auth.uid())::text));
CREATE POLICY "own_rows_update" ON public.knowledge_units FOR UPDATE TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = knowledge_units.project_id AND p.user_id = (select auth.uid())::text)) WITH CHECK (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = knowledge_units.project_id AND p.user_id = (select auth.uid())::text));
CREATE POLICY "own_rows_delete" ON public.knowledge_units FOR DELETE TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = knowledge_units.project_id AND p.user_id = (select auth.uid())::text));
GRANT ALL ON public.knowledge_units TO service_role;

ALTER TABLE public.project_preferences ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.project_preferences FROM anon, authenticated;
GRANT SELECT ON public.project_preferences TO authenticated;
CREATE POLICY "own_rows_select" ON public.project_preferences FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = project_preferences.project_id AND p.user_id = (select auth.uid())::text));
GRANT INSERT,UPDATE,DELETE ON public.project_preferences TO authenticated;
CREATE POLICY "own_rows_insert" ON public.project_preferences FOR INSERT TO authenticated WITH CHECK (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = project_preferences.project_id AND p.user_id = (select auth.uid())::text));
CREATE POLICY "own_rows_update" ON public.project_preferences FOR UPDATE TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = project_preferences.project_id AND p.user_id = (select auth.uid())::text)) WITH CHECK (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = project_preferences.project_id AND p.user_id = (select auth.uid())::text));
CREATE POLICY "own_rows_delete" ON public.project_preferences FOR DELETE TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = project_preferences.project_id AND p.user_id = (select auth.uid())::text));
GRANT ALL ON public.project_preferences TO service_role;

ALTER TABLE public.editorial_versions ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.editorial_versions FROM anon, authenticated;
GRANT SELECT ON public.editorial_versions TO authenticated;
CREATE POLICY "own_rows_select" ON public.editorial_versions FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = editorial_versions.project_id AND p.user_id = (select auth.uid())::text));
GRANT INSERT,UPDATE,DELETE ON public.editorial_versions TO authenticated;
CREATE POLICY "own_rows_insert" ON public.editorial_versions FOR INSERT TO authenticated WITH CHECK (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = editorial_versions.project_id AND p.user_id = (select auth.uid())::text));
CREATE POLICY "own_rows_update" ON public.editorial_versions FOR UPDATE TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = editorial_versions.project_id AND p.user_id = (select auth.uid())::text)) WITH CHECK (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = editorial_versions.project_id AND p.user_id = (select auth.uid())::text));
CREATE POLICY "own_rows_delete" ON public.editorial_versions FOR DELETE TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = editorial_versions.project_id AND p.user_id = (select auth.uid())::text));
GRANT ALL ON public.editorial_versions TO service_role;

ALTER TABLE public.storage_assets ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.storage_assets FROM anon, authenticated;
GRANT SELECT ON public.storage_assets TO authenticated;
CREATE POLICY "own_rows_select" ON public.storage_assets FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = storage_assets.project_id AND p.user_id = (select auth.uid())::text));
GRANT ALL ON public.storage_assets TO service_role;

ALTER TABLE public.processing_jobs ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.processing_jobs FROM anon, authenticated;
GRANT SELECT ON public.processing_jobs TO authenticated;
CREATE POLICY "own_rows_select" ON public.processing_jobs FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM public.projects p WHERE p.id = processing_jobs.project_id AND p.user_id = (select auth.uid())::text));
GRANT ALL ON public.processing_jobs TO service_role;

ALTER TABLE public.content_blocks ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.content_blocks FROM anon, authenticated;
GRANT SELECT ON public.content_blocks TO authenticated;
CREATE POLICY "own_rows_select" ON public.content_blocks FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM public.chapters c JOIN public.projects p ON p.id=c.project_id WHERE c.id=content_blocks.chapter_id AND p.user_id=(select auth.uid())::text));
GRANT INSERT,UPDATE,DELETE ON public.content_blocks TO authenticated;
CREATE POLICY "own_rows_insert" ON public.content_blocks FOR INSERT TO authenticated WITH CHECK (EXISTS (SELECT 1 FROM public.chapters c JOIN public.projects p ON p.id=c.project_id WHERE c.id=content_blocks.chapter_id AND p.user_id=(select auth.uid())::text));
CREATE POLICY "own_rows_update" ON public.content_blocks FOR UPDATE TO authenticated USING (EXISTS (SELECT 1 FROM public.chapters c JOIN public.projects p ON p.id=c.project_id WHERE c.id=content_blocks.chapter_id AND p.user_id=(select auth.uid())::text)) WITH CHECK (EXISTS (SELECT 1 FROM public.chapters c JOIN public.projects p ON p.id=c.project_id WHERE c.id=content_blocks.chapter_id AND p.user_id=(select auth.uid())::text));
CREATE POLICY "own_rows_delete" ON public.content_blocks FOR DELETE TO authenticated USING (EXISTS (SELECT 1 FROM public.chapters c JOIN public.projects p ON p.id=c.project_id WHERE c.id=content_blocks.chapter_id AND p.user_id=(select auth.uid())::text));
GRANT ALL ON public.content_blocks TO service_role;

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.profiles FROM anon, authenticated;
GRANT SELECT ON public.profiles TO authenticated;
CREATE POLICY "own_rows_select" ON public.profiles FOR SELECT TO authenticated USING (id = (select auth.uid()));
GRANT INSERT,UPDATE,DELETE ON public.profiles TO authenticated;
CREATE POLICY "own_rows_insert" ON public.profiles FOR INSERT TO authenticated WITH CHECK (id = (select auth.uid()));
CREATE POLICY "own_rows_update" ON public.profiles FOR UPDATE TO authenticated USING (id = (select auth.uid())) WITH CHECK (id = (select auth.uid()));
CREATE POLICY "own_rows_delete" ON public.profiles FOR DELETE TO authenticated USING (id = (select auth.uid()));
GRANT ALL ON public.profiles TO service_role;

ALTER TABLE public.user_preferences ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.user_preferences FROM anon, authenticated;
GRANT SELECT ON public.user_preferences TO authenticated;
CREATE POLICY "own_rows_select" ON public.user_preferences FOR SELECT TO authenticated USING (user_id = (select auth.uid()));
GRANT INSERT,UPDATE,DELETE ON public.user_preferences TO authenticated;
CREATE POLICY "own_rows_insert" ON public.user_preferences FOR INSERT TO authenticated WITH CHECK (user_id = (select auth.uid()));
CREATE POLICY "own_rows_update" ON public.user_preferences FOR UPDATE TO authenticated USING (user_id = (select auth.uid())) WITH CHECK (user_id = (select auth.uid()));
CREATE POLICY "own_rows_delete" ON public.user_preferences FOR DELETE TO authenticated USING (user_id = (select auth.uid()));
GRANT ALL ON public.user_preferences TO service_role;

ALTER TABLE public.user_feedback ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.user_feedback FROM anon, authenticated;
GRANT SELECT ON public.user_feedback TO authenticated;
CREATE POLICY "own_rows_select" ON public.user_feedback FOR SELECT TO authenticated USING (user_id = (select auth.uid()) AND (project_id IS NULL OR EXISTS(SELECT 1 FROM public.projects p WHERE p.id=project_id AND p.user_id=(select auth.uid())::text)));
GRANT INSERT,UPDATE,DELETE ON public.user_feedback TO authenticated;
CREATE POLICY "own_rows_insert" ON public.user_feedback FOR INSERT TO authenticated WITH CHECK (user_id = (select auth.uid()) AND (project_id IS NULL OR EXISTS(SELECT 1 FROM public.projects p WHERE p.id=project_id AND p.user_id=(select auth.uid())::text)));
CREATE POLICY "own_rows_update" ON public.user_feedback FOR UPDATE TO authenticated USING (user_id = (select auth.uid()) AND (project_id IS NULL OR EXISTS(SELECT 1 FROM public.projects p WHERE p.id=project_id AND p.user_id=(select auth.uid())::text))) WITH CHECK (user_id = (select auth.uid()) AND (project_id IS NULL OR EXISTS(SELECT 1 FROM public.projects p WHERE p.id=project_id AND p.user_id=(select auth.uid())::text)));
CREATE POLICY "own_rows_delete" ON public.user_feedback FOR DELETE TO authenticated USING (user_id = (select auth.uid()) AND (project_id IS NULL OR EXISTS(SELECT 1 FROM public.projects p WHERE p.id=project_id AND p.user_id=(select auth.uid())::text)));
GRANT ALL ON public.user_feedback TO service_role;

ALTER TABLE public.usage_events ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.usage_events FROM anon, authenticated;
GRANT SELECT ON public.usage_events TO authenticated;
CREATE POLICY "own_rows_select" ON public.usage_events FOR SELECT TO authenticated USING (user_id = (select auth.uid()));
GRANT ALL ON public.usage_events TO service_role;

ALTER TABLE public.schema_revisions ENABLE ROW LEVEL SECURITY; REVOKE ALL ON public.schema_revisions FROM anon, authenticated; GRANT SELECT ON public.schema_revisions TO service_role;

INSERT INTO storage.buckets(id,name,public,file_size_limit) VALUES('recordings','recordings',false,41943040) ON CONFLICT(id) DO NOTHING;

INSERT INTO storage.buckets(id,name,public,file_size_limit) VALUES('audio-chunks','audio-chunks',false,41943040) ON CONFLICT(id) DO NOTHING;

INSERT INTO storage.buckets(id,name,public,file_size_limit) VALUES('ebooks','ebooks',false,41943040) ON CONFLICT(id) DO NOTHING;

INSERT INTO storage.buckets(id,name,public,file_size_limit) VALUES('covers','covers',false,41943040) ON CONFLICT(id) DO NOTHING;

INSERT INTO storage.buckets(id,name,public,file_size_limit) VALUES('manuscripts','manuscripts',false,41943040) ON CONFLICT(id) DO NOTHING;

CREATE POLICY "studio_objects_select" ON storage.objects FOR SELECT TO authenticated USING (bucket_id IN ('recordings','audio-chunks','ebooks','covers','manuscripts') AND (storage.foldername(name))[1] = (select auth.uid())::text);

GRANT USAGE ON SCHEMA public TO authenticated, service_role;

ALTER PUBLICATION supabase_realtime ADD TABLE public.projects, public.processing_jobs;

COMMENT ON TABLE public.processing_jobs IS 'Persistent lease-based jobs; only the worker writes states. User access is read-only under RLS.';
