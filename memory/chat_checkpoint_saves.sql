BEGIN;

CREATE OR REPLACE FUNCTION jarvis_memory.apply_confirmed_checkpoint(
    p_proposal_id uuid,
    p_project_key text,
    p_project_name text,
    p_completed text,
    p_next_task text,
    p_expected_revision bigint
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    proposal jarvis_memory.checkpoint_proposals%ROWTYPE;
BEGIN
    IF p_proposal_id IS NULL OR coalesce(p_expected_revision, 0) < 1 THEN
        RETURN jsonb_build_object('status', 'invalid');
    END IF;

    INSERT INTO jarvis_memory.checkpoint_proposals (
        proposal_id, project_key, project_name, completed, next_task, expected_revision
    ) VALUES (
        p_proposal_id, p_project_key, p_project_name, p_completed, p_next_task, p_expected_revision
    )
    ON CONFLICT (proposal_id) DO NOTHING;

    SELECT * INTO STRICT proposal
    FROM jarvis_memory.checkpoint_proposals
    WHERE proposal_id = p_proposal_id
    FOR UPDATE;

    IF (proposal.project_key, proposal.project_name, proposal.completed, proposal.next_task, proposal.expected_revision)
       IS DISTINCT FROM (p_project_key, p_project_name, p_completed, p_next_task, p_expected_revision) THEN
        RETURN jsonb_build_object('status', 'conflict');
    END IF;

    SELECT * INTO STRICT proposal
    FROM jarvis_memory.approve_project_checkpoint(p_proposal_id);

    RETURN jsonb_build_object(
        'status', 'saved',
        'proposal_id', proposal.proposal_id,
        'project_key', proposal.project_key,
        'project_name', proposal.project_name,
        'completed', proposal.completed,
        'next_task', proposal.next_task,
        'expected_revision', proposal.expected_revision,
        'revision', proposal.applied_revision
    );
EXCEPTION WHEN serialization_failure THEN
    RETURN jsonb_build_object('status', 'stale');
END;
$$;

REVOKE EXECUTE ON FUNCTION jarvis_memory.apply_confirmed_checkpoint(uuid, text, text, text, text, bigint) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION jarvis_memory.apply_confirmed_checkpoint(uuid, text, text, text, text, bigint) TO jarvis_n8n;

COMMIT;
