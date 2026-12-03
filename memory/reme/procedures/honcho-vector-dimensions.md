Honcho v3.8.0 API startup fails because the database embedding column has the wrong dimensions

Verified on December 2, 2026 in Proxmox guest 107 and reproduced with the pinned images in a disposable stack. See PROJECT_STATUS.md under Honcho live deployment.

Recognize the failure by the startup log reporting that `public.documents.embedding` has dimension 1536 while `EMBEDDING_VECTOR_DIMENSIONS` is 1024. Check the API container status and the recent Honcho API logs for that exact mismatch before applying the repair. The project's Ollama model `qwen3-embedding:0.6b` returned 1024 dimensions.

The verified repair runs Honcho's bundled `scripts/configure_embeddings.py --yes` after database provisioning and before starting the API. On the initial empty database, this changed both embedding columns to 1024, then the API and deriver became healthy. The tool skips an already matching schema and refuses to resize populated embedding tables. Back up the configuration and review the database before applying any change to an existing deployment.
