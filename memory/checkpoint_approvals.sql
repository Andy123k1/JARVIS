BEGIN;

CREATE TABLE IF NOT EXISTS jarvis_memory.checkpoint_proposals (
    proposal_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_key text NOT NULL CHECK (btrim(project_key) <> ''),
    project_name text NOT NULL CHECK (btrim(project_name) <> ''),
    completed text NOT NULL CHECK (btrim(completed) <> ''),
    next_task text NOT NULL CHECK (btrim(next_task) <> ''),
    expected_revision bigint NOT NULL CHECK (expected_revision >= 0),
    proposed_at timestamptz NOT NULL DEFAULT now(),
    applied_revision bigint CHECK (applied_revision > 0),
    applied_at timestamptz,
    CHECK ((applied_revision IS NULL) = (applied_at IS NULL))
);

CREATE OR REPLACE FUNCTION jarvis_memory.propose_project_checkpoint(
    p_project_key text,
    p_project_name text,
    p_completed text,
    p_next_task text,
    p_expected_revision bigint
)
RETURNS jarvis_memory.checkpoint_proposals
LANGUAGE sql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    INSERT INTO jarvis_memory.checkpoint_proposals (
        project_key, project_name, completed, next_task, expected_revision
    ) VALUES (p_project_key, p_project_name, p_completed, p_next_task, p_expected_revision)
    RETURNING *;
$$;

CREATE OR REPLACE FUNCTION jarvis_memory.approve_project_checkpoint(p_proposal_id uuid)
RETURNS jarvis_memory.checkpoint_proposals
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    proposal jarvis_memory.checkpoint_proposals%ROWTYPE;
    saved_revision bigint;
BEGIN
    SELECT * INTO proposal
    FROM jarvis_memory.checkpoint_proposals
    WHERE proposal_id = p_proposal_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Checkpoint proposal not found' USING ERRCODE = 'P0002';
    END IF;
    IF proposal.applied_revision IS NOT NULL THEN
        RETURN proposal;
    END IF;

    SELECT checkpoint.revision INTO saved_revision
    FROM jarvis_memory.save_project_checkpoint(
        proposal.project_key, proposal.project_name, proposal.completed,
        proposal.next_task, proposal.expected_revision
    ) AS checkpoint;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Checkpoint changed since this proposal was drafted'
            USING ERRCODE = '40001';
    END IF;

    UPDATE jarvis_memory.checkpoint_proposals
    SET applied_revision = saved_revision, applied_at = now()
    WHERE proposal_id = p_proposal_id
    RETURNING * INTO proposal;

    RETURN proposal;
END;
$$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jarvis_checkpoint_drafter') THEN
        CREATE ROLE jarvis_checkpoint_drafter NOLOGIN;
    END IF;
END;
$$;

REVOKE EXECUTE ON FUNCTION jarvis_memory.propose_project_checkpoint(text, text, text, text, bigint)
FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION jarvis_memory.approve_project_checkpoint(uuid) FROM PUBLIC;

GRANT USAGE ON SCHEMA jarvis_memory TO jarvis_checkpoint_drafter;
GRANT SELECT ON jarvis_memory.project_checkpoints TO jarvis_checkpoint_drafter;
GRANT EXECUTE ON FUNCTION jarvis_memory.propose_project_checkpoint(text, text, text, text, bigint)
TO jarvis_checkpoint_drafter;
GRANT SELECT ON jarvis_memory.checkpoint_proposals TO jarvis_n8n;
GRANT EXECUTE ON FUNCTION jarvis_memory.approve_project_checkpoint(uuid) TO jarvis_n8n;

COMMIT;
