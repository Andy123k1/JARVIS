BEGIN;

CREATE SCHEMA IF NOT EXISTS jarvis_memory;

CREATE TABLE IF NOT EXISTS jarvis_memory.project_checkpoints (
    project_key text PRIMARY KEY CHECK (btrim(project_key) <> ''),
    project_name text NOT NULL CHECK (btrim(project_name) <> ''),
    completed text NOT NULL CHECK (btrim(completed) <> ''),
    next_task text NOT NULL CHECK (btrim(next_task) <> ''),
    revision bigint NOT NULL DEFAULT 1 CHECK (revision > 0),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- A workflow supplies the revision the user approved, or 0 for a new project.
-- A repeat of the same write returns the existing row. A stale write that
-- would change the current checkpoint returns no rows.
CREATE OR REPLACE FUNCTION jarvis_memory.save_project_checkpoint(
    p_project_key text,
    p_project_name text,
    p_completed text,
    p_next_task text,
    p_expected_revision bigint
)
RETURNS SETOF jarvis_memory.project_checkpoints
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF p_expected_revision IS NULL OR p_expected_revision < 0 THEN
        RAISE EXCEPTION 'Expected revision must be zero or positive';
    END IF;

    IF p_expected_revision = 0 THEN
        INSERT INTO jarvis_memory.project_checkpoints (
            project_key, project_name, completed, next_task
        ) VALUES (p_project_key, p_project_name, p_completed, p_next_task)
        ON CONFLICT (project_key) DO NOTHING;
    ELSE
        UPDATE jarvis_memory.project_checkpoints AS checkpoint
        SET project_name = p_project_name,
            completed = p_completed,
            next_task = p_next_task,
            revision = checkpoint.revision + 1,
            updated_at = now()
        WHERE checkpoint.project_key = p_project_key
          AND checkpoint.revision = p_expected_revision
          AND (checkpoint.project_name, checkpoint.completed, checkpoint.next_task)
              IS DISTINCT FROM (p_project_name, p_completed, p_next_task);
    END IF;

    RETURN QUERY
    SELECT checkpoint.*
    FROM jarvis_memory.project_checkpoints AS checkpoint
    WHERE checkpoint.project_key = p_project_key
      AND checkpoint.revision - p_expected_revision IN (0, 1)
      AND (checkpoint.project_name, checkpoint.completed, checkpoint.next_task)
          IS NOT DISTINCT FROM (p_project_name, p_completed, p_next_task);
END;
$$;

REVOKE EXECUTE ON FUNCTION jarvis_memory.save_project_checkpoint(text, text, text, text, bigint)
FROM PUBLIC;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jarvis_n8n') THEN
        CREATE ROLE jarvis_n8n LOGIN;
    END IF;
END;
$$;

GRANT USAGE ON SCHEMA jarvis_memory TO jarvis_n8n;
GRANT SELECT ON jarvis_memory.project_checkpoints TO jarvis_n8n;
GRANT EXECUTE ON FUNCTION jarvis_memory.save_project_checkpoint(text, text, text, text, bigint)
TO jarvis_n8n;

COMMIT;
