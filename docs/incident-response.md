# Incident response

## Website unavailable

Check `/health/live`, `/health/ready`, and the operator-authenticated dependency endpoint. Keep detailed responses private. Inspect `data/logs/server.err.log` for the native Windows launcher or container logs for Docker. A listening port is not sufficient evidence of a working HTTP service. Restart only the identified studio process. The launcher reports a port held by an unresponsive process instead of killing an unknown application.

## Recording processing failed

Record project ID and stage; keep audio/transcript content and keys out of issue bodies. Check FFmpeg availability, file validity/duration, storage space, and provider HTTP status. Correct credentials or quota and use retry. Preserve completed chunks. Do not delete or reupload the only copy as a recovery step. Private-mode cloud blocking is intended behavior.

## Bad release

The current production gate prevents public deployment. No tested cloud rollback exists yet. Once deployment is implemented, retain exact commit IDs, image digest, provider/model versions, frontend artifact ID, schema version, backup ID, and smoke-test results. Restore an older application only if its schema compatibility is known; never automatically revert a database containing new user data. Validate the running commit and downloads before declaring recovery.

## Credential exposure

Revoke the affected credential at its provider, replace it in secret settings, and inspect access logs. Do not put the replacement into Git or chat. Restrict any deployed affected service while investigating data access. This local repository ignores `.env`, runtime data, backup archives, and test traces.

## Monitoring

The daily health workflow runs only if the operator configures `STUDIO_BASE_URL`. It is a diagnostic, not a keep-alive loop to evade free-tier inactivity. Notifications use repository workflow failure notifications; no external alert account has been configured. Dependency scanning runs weekly. No live-provider conversion is scheduled without an explicit budget and consented fixtures.
