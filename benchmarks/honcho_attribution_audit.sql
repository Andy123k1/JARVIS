-- Read-only audit of Honcho conclusions: perspectives, labels, cited speakers, lineage keys
-- and suspected misattributions. Run with psql inside the Honcho database container.
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '20s';
WITH docs AS (
    SELECT d.id, d.observer, d.observed, coalesce(d.level, '?') AS level,
           coalesce(substring(d.content from '^\s*\[([a-z]+)\]'), 'unlabelled') AS label,
           d.content, d.created_at, coalesce(d.internal_metadata, '{}'::jsonb) AS meta
    FROM documents d
    WHERE d.workspace_name = 'jarvis-experimental' AND d.deleted_at IS NULL
), sourced AS (
    SELECT l.id, coalesce(string_agg(DISTINCT m.peer_name, '+'), 'no cited message') AS cited
    FROM docs l
    LEFT JOIN LATERAL jsonb_array_elements_text(CASE WHEN jsonb_typeof(l.meta->'message_ids')
        = 'array' THEN l.meta->'message_ids' END) AS mid ON true
    LEFT JOIN messages m ON mid ~ '^[0-9]+$' AND m.id = mid::bigint AND m.deleted_at IS NULL
    GROUP BY l.id
), d AS (SELECT * FROM docs JOIN sourced USING (id)),
lines AS (
    SELECT 1 AS part, observer || observed || level AS k, 'Perspective ' || json_build_object(
        'observer', observer, 'observed', observed, 'level', level, 'count', count(*)) AS line
    FROM d GROUP BY observer, observed, level
    UNION ALL
    SELECT 2, observed || label, 'Label ' || json_build_object(
        'observed', observed, 'label', label, 'count', count(*))
    FROM d GROUP BY observed, label
    UNION ALL
    SELECT 3, observed || level || cited, 'Cited speakers ' || json_build_object(
        'observed', observed, 'level', level, 'cited', cited, 'count', count(*))
    FROM d GROUP BY observed, level, cited
    UNION ALL
    SELECT 4, level || coalesce(keys, ''), 'Metadata keys ' || json_build_object(
        'level', level, 'keys', keys, 'count', count(*))
    FROM (SELECT level, (SELECT string_agg(k, ',' ORDER BY k) FROM jsonb_object_keys(meta) k)
          AS keys FROM d) x GROUP BY level, keys
    UNION ALL
    SELECT 5, created_at::text, 'Suspect ' || json_build_object('id', id,
        'view', observer || ' -> ' || observed, 'level', level, 'cited', cited,
        'created', left(created_at::text, 16), 'text', left(content, 160))
    FROM (SELECT * FROM d
          WHERE (observed = 'jarvis-user' AND level = 'explicit' AND cited = 'jarvis-assistant')
             OR (observed = 'jarvis-assistant' AND label IN ('preference', 'unlabelled')
                 AND content ~* '(prefer|like|enjoy|interest)')
          ORDER BY created_at DESC LIMIT 15) s
)
SELECT line FROM lines ORDER BY part, k;
SELECT 'Audit done';
ROLLBACK;
