# Save a checkpoint from Open WebUI

The checkpoint tool prepares the proposed completed work and next task in a saved administrator chat. The configured Ollama model interprets the immediate reply in the context of that draft. When the model recognizes approval, n8n applies the reviewed update through PostgreSQL using the revision on which the draft was based. The tool reports success after receiving the matching save receipt.

## Install in guest 107

1. Copy the current Open WebUI checkpoint tool source as a rollback copy. Import [checkpoint-save.json](checkpoint-save.json) into n8n as an unpublished workflow.
2. Copy [chat_checkpoint_saves.sql](../memory/chat_checkpoint_saves.sql) to the Proxmox host. Run the migration from that directory. It adds the entry point for recording and applying a confirmed save in one transaction.

   ```bash
   pct exec 107 -- docker exec -i jarvis-automation-postgres-1 \
     psql -X -v ON_ERROR_STOP=1 -U postgres -d jarvis < chat_checkpoint_saves.sql
   ```

3. Run the following block in the Proxmox shell to provision the separate save credential. It stores the secret on the Open WebUI data volume with mode `0600` and sends it directly to n8n. Running the block again reuses the saved secret.

   ```bash
   pct exec 107 -- bash -s <<'JARVIS_CONFIGURE_SAVE'
   set -euo pipefail
   docker exec -i open-webui python3 - <<'PYTHON' | \
     docker exec -i jarvis-automation-n8n-1 n8n import:credentials --input=/dev/stdin
   import json
   import os
   import re
   import secrets
   import tempfile
   from pathlib import Path

   path = Path('/app/backend/data/.jarvis-checkpoint-save-token')
   if not path.exists():
       with tempfile.NamedTemporaryFile(dir=path.parent) as staged:
           staged.write(secrets.token_hex(32).encode('ascii'))
           staged.flush()
           try:
               os.link(staged.name, path)
           except FileExistsError:
               pass

   token = path.read_text(encoding='ascii').strip()
   if not re.fullmatch(r'[0-9a-f]{64}', token):
       raise SystemExit('The checkpoint save credential file is invalid.')
   os.chmod(path, 0o600)
   print(json.dumps([{
       'id': 'JarvisSaveOnly01',
       'name': 'JARVIS Checkpoint Save',
       'type': 'httpHeaderAuth',
       'data': {'name': 'Authorization', 'value': 'Bearer ' + token},
   }]))
   PYTHON
   JARVIS_CONFIGURE_SAVE
   ```

4. In the imported n8n workflow, select **JARVIS Checkpoint Save** on the webhook and the existing **Postgres account** on the PostgreSQL node. Save and publish the workflow.
5. In **Open WebUI → Workspace → Tools**, replace the code in the existing **JARVIS Project Checkpoint** tool with [read_project_checkpoint.py](../integrations/read_project_checkpoint.py). Save it under the existing tool ID `jarvis_project_checkpoint`.
6. In **Open WebUI → Admin Panel → Functions**, create and enable **JARVIS Checkpoint Reply** using [checkpoint_reply.py](../integrations/checkpoint_reply.py). Select it under **Filters** in the `qwen3:14b` model editor and save the model. The filter uses the existing tool result for the live reply and automatic playback.

## Verify in chat

Use a fresh saved `qwen3:14b` chat with Native function calling, Thinking Off, and **JARVIS Project Checkpoint** enabled. Report the dusk comparison complete and warm indoor light testing next for `copper-lantern-smoke-test`. Check that the screen and automatic playback ask “Shall I save that for Copper Lantern (test), Sir?” and the stored checkpoint stays at revision 3. The complete draft appears under **View Result**. Approve in your own words in the next reply when ready to advance the fictional checkpoint to revision 4. Query it again in a fresh chat and compare the completed work and next task with the receipt.

Exercise a decline with another fictional draft and verify the stored revision is unchanged. To roll back, unpublish the save workflow, remove the reply filter from the model and restore the earlier Open WebUI tool source. The existing lookup and manual approval use their original workflows.
