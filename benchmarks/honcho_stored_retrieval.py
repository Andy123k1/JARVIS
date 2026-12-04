#!/usr/bin/env python3
"""Compare Ollama query rankings over the existing Honcho vectors without writing."""

import argparse
import json
import subprocess
from pathlib import Path

from ollama_embeddings import cosine, embed, model_info, residency


QUERIES = {
    "desktop": "Linux desktop workflow and interface preferences",
    "music": "Personal music collection and self-hosted media streaming",
    "voice": "Hands-free voice, wake phrase, interruptions and standby",
    "checkpoints": "Saving project progress and finding the next task",
}

SQL = """
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '5s';
WITH workspace AS (
    SELECT min(tenant_id) AS tenant_id, min(name) AS name
    FROM workspaces
    WHERE name = 'jarvis-experimental' AND deleted_at IS NULL
    HAVING count(*) = 1
), probes(topic, desktop, cpu) AS (VALUES {vectors}),
eligible AS MATERIALIZED (
    SELECT d.observer AS collection, d.id, d.embedding, 3 AS depth, 0.45 AS cutoff
    FROM documents d
    JOIN workspace w ON w.tenant_id = d.tenant_id AND w.name = d.workspace_name
    JOIN peers p ON p.tenant_id = d.tenant_id AND p.workspace_name = d.workspace_name
      AND p.name = d.observer AND p.deleted_at IS NULL
    LEFT JOIN sessions s ON s.tenant_id = d.tenant_id AND s.workspace_name = d.workspace_name
      AND s.name = d.session_name
    WHERE d.observer = d.observed AND d.observer IN ('jarvis-user', 'jarvis-assistant')
      AND d.deleted_at IS NULL AND d.embedding IS NOT NULL
      AND (d.session_name IS NULL OR (s.name IS NOT NULL AND s.deleted_at IS NULL))
    UNION ALL
    SELECT 'messages', m.public_id, e.embedding, 8, NULL
    FROM message_embeddings e
    JOIN workspace w ON w.tenant_id = e.tenant_id AND w.name = e.workspace_name
    JOIN messages m ON m.tenant_id = e.tenant_id AND m.workspace_name = e.workspace_name
      AND m.public_id = e.message_id AND m.deleted_at IS NULL
    JOIN peers p ON p.tenant_id = m.tenant_id AND p.workspace_name = m.workspace_name
      AND p.name = m.peer_name AND p.deleted_at IS NULL
    JOIN sessions s ON s.tenant_id = m.tenant_id AND s.workspace_name = m.workspace_name
      AND s.name = m.session_name AND s.deleted_at IS NULL
    WHERE e.embedding IS NOT NULL AND m.peer_name IN ('jarvis-user', 'jarvis-assistant')
), scored AS (
    SELECT topic, collection, id, depth, cutoff,
           min(embedding <=> desktop) AS desktop_distance, min(embedding <=> cpu) AS cpu_distance
    FROM eligible CROSS JOIN probes
    GROUP BY topic, collection, id, depth, cutoff
), ranked AS (
    SELECT *, row_number() OVER (PARTITION BY topic, collection ORDER BY desktop_distance, id) AS desktop_rank,
              row_number() OVER (PARTITION BY topic, collection ORDER BY cpu_distance, id) AS cpu_rank
    FROM scored
), hits AS (
    SELECT *, desktop_rank <= depth AND (cutoff IS NULL OR desktop_distance <= cutoff) AS desktop_hit,
              cpu_rank <= depth AND (cutoff IS NULL OR cpu_distance <= cutoff) AS cpu_hit
    FROM ranked
)
SELECT json_build_object(
    'topic', topic, 'collection', collection, 'eligible', count(*),
    'desktop_hits', count(*) FILTER (WHERE desktop_hit),
    'cpu_hits', count(*) FILTER (WHERE cpu_hit),
    'shared_hits', count(*) FILTER (WHERE desktop_hit AND cpu_hit),
    'same_first', bool_or(desktop_hit AND cpu_hit AND desktop_rank = 1 AND cpu_rank = 1),
    'max_distance_delta', max(abs(desktop_distance - cpu_distance)) FILTER (WHERE desktop_hit OR cpu_hit)
)
FROM hits GROUP BY topic, collection ORDER BY topic, collection;
ROLLBACK;
"""


def vector_sql(vector):
    # embed() validates dimensions and finite numbers before interpolation.
    return "'[" + ",".join(format(value, ".9g") for value in vector) + "]'::vector"


def compare_stored_vectors(directory, vectors):
    command = ["docker", "compose", "--env-file", "honcho.env", "-f", "compose.yaml",
               "exec", "-T", "database", "psql", "-XAtq", "-U", "honcho", "-d", "honcho",
               "-v", "ON_ERROR_STOP=1", "-v", "VERBOSITY=terse"]
    result = subprocess.run(command, cwd=directory, input=SQL.format(vectors=",\n".join(vectors)),
                            capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise RuntimeError("The read-only pgvector query failed. Check the Honcho database and schema.")
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("desktop", help="Existing desktop Ollama URL")
    parser.add_argument("cpu", help="Isolated CPU-only Ollama URL")
    parser.add_argument("--honcho-dir", type=Path, default=Path("/opt/jarvis-honcho"))
    args = parser.parse_args()
    desktop, cpu = args.desktop.rstrip("/"), args.cpu.rstrip("/")
    if desktop == cpu:
        parser.error("provide distinct endpoints")
    if not (args.honcho_dir / "compose.yaml").is_file():
        raise ValueError("The live Honcho Compose directory was not found.")
    desktop_version, desktop_digest = model_info(desktop)
    cpu_version, cpu_digest = model_info(cpu)
    if cpu_digest != desktop_digest:
        raise ValueError("The CPU and desktop embedding model digests differ.")
    print(f"Matching model digest {desktop_digest}; desktop and CPU Ollama versions "
          f"{desktop_version} / {cpu_version}", flush=True)

    vectors = []
    for topic, query in QUERIES.items():
        (a,), desktop_ms = embed(desktop, [query])
        (b,), cpu_ms = embed(cpu, [query])
        vectors.append(f"('{topic}', {vector_sql(a)}, {vector_sql(b)})")
        print(f"{topic}: desktop {desktop_ms:.1f} ms, CPU {cpu_ms:.1f} ms, cosine {cosine(a, b):.8f}", flush=True)
    desktop_ps, cpu_ps = residency(desktop), residency(cpu)
    if not desktop_ps or not desktop_ps.get("size_vram") or not cpu_ps or cpu_ps.get("size_vram") != 0:
        raise RuntimeError("Expected desktop GPU residency and zero VRAM on the candidate CPU endpoint.")

    rows = compare_stored_vectors(args.honcho_dir, vectors)
    if not rows:
        raise RuntimeError("No eligible vectors in a unique active JARVIS workspace. The comparison is inconclusive.")
    for row in rows:
        print(json.dumps(row, separators=(",", ":")))
    nonempty = [row for row in rows if row["desktop_hits"] or row["cpu_hits"]]
    matching = sum(row["same_first"] and row["desktop_hits"] == row["cpu_hits"] == row["shared_hits"] for row in nonempty)
    print(f"Same top result and hit set: {matching}/{len(nonempty)} nonempty cases.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        raise SystemExit(f"Stored-vector comparison stopped: {error}") from error
