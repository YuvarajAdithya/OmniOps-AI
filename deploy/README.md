# Cloud Run setup

These instructions prepare a real deployment; they have not been executed in this delivery. Cloud resources and Gemini usage can incur charges. Use a new database with no synthetic demo accounts for production.

The optional Windows helper `deploy/deploy.ps1` builds an immutable image and deploys the service privately. It does not create Cloud SQL, Artifact Registry, service accounts or secrets. Those resources and their IAM grants must exist first. The helper requires an installed Google Cloud CLI, an authenticated account, a billing-enabled project, and the project, region, instance and service-account values shown below.

```powershell
.\deploy\deploy.ps1 -ProjectId YOUR_PROJECT_ID -Region asia-south1 `
  -Instance YOUR_CLOUD_SQL_INSTANCE -ServiceAccount omniops-runtime@YOUR_PROJECT_ID.iam.gserviceaccount.com
```

The command builds and deploys a private Cloud Run revision. It does not grant public access. Review Cloud Build and Cloud Run costs in your Google Cloud project.

## 1. Provision the environment

Choose one Google Cloud project and region. Enable Cloud Run, Cloud Build, Artifact Registry, Secret Manager and Cloud SQL Admin APIs. Create:

- An Artifact Registry Docker repository named `omniops`.
- A Cloud SQL PostgreSQL 16 instance and an `omniops` database.
- A database owner for one-time schema initialization and a restricted runtime database role.
- A dedicated service account for Cloud Run with `roles/cloudsql.client`.
- Three Secret Manager secrets: `omniops-database-url`, `omniops-jwt-secret`, `omniops-gemini-key`.

Grant the runtime service account `roles/secretmanager.secretAccessor` on those three secrets only. Give the build identity access to push to the repository. Keep instance region and service region aligned.

The production database URL secret uses the Cloud SQL Unix socket:

```text
postgresql+psycopg://APP_USER:URL_ENCODED_PASSWORD@/omniops?host=/cloudsql/PROJECT_ID:REGION:INSTANCE
```

URL-encode password special characters. Store the complete value in Secret Manager through its secure entry flow; do not commit it. Use at least 40 randomly generated characters for the JWT signing secret. Store the Gemini API key separately. Rotate secrets and JWT signing keys through Secret Manager.

## 2. Initialize schema and accounts

Connect with Cloud SQL Auth Proxy from a trusted workstation or use a controlled initialization job. Configure a local environment with a schema-owner database URL pointing to the proxy, `SEED_DEMO=false`, `ENGINE_MODE=demo`, and the production-strength JWT secret. `APP_ENV=production` is supported for this command and prevents accidental demo seeding.

```bash
python -m scripts.bootstrap --email ops@example.com --name "Operations admin" --tenant your-business --role admin
python -m scripts.bootstrap --email support@example.com --name "Support" --tenant your-business --role agent
python -m scripts.bootstrap --email customer@example.com --name "Customer" --tenant your-business --role customer
```

Each command prompts for and hashes a password; an existing email is not overwritten. This is the initial MVP schema initializer, not a general migration framework. The schema owner must have permission to create the `vector` extension. The pgvector version bundled with your Cloud SQL instance must support the HNSW index.

Give the runtime database role only `CONNECT` on the database, `USAGE` on the schema, and `SELECT, INSERT, UPDATE, DELETE` on the application tables. It needs no permission to create extensions, change schema, or manage users. SQLAlchemy's application IDs are UUID strings and require no sequence grants. Production startup only reads the schema.

## 3. Build the container

For existing installations, run the following as the schema owner before deploying the new revision. Replace `app_runtime` with the runtime database role. Fresh installations get these tables during initialization. Conversation and queue reads use the order review table in every environment. The review actions remain disabled in production.

```sql
CREATE TABLE IF NOT EXISTS support_reads (
    viewer_id VARCHAR(36) REFERENCES users(id),
    message_id VARCHAR(36) REFERENCES messages(id),
    PRIMARY KEY (viewer_id, message_id)
);
GRANT SELECT, INSERT ON support_reads TO app_runtime;
CREATE TABLE IF NOT EXISTS ticket_priorities (
    ticket_id VARCHAR(36) PRIMARY KEY REFERENCES tickets(id),
    rank INTEGER NOT NULL,
    reason VARCHAR(160) NOT NULL,
    message_id VARCHAR(36) REFERENCES messages(id)
);
GRANT SELECT, INSERT, UPDATE ON ticket_priorities TO app_runtime;
CREATE TABLE IF NOT EXISTS order_reviews (
    ticket_id VARCHAR(36) PRIMARY KEY REFERENCES tickets(id),
    order_id VARCHAR(36) NOT NULL REFERENCES orders(id),
    number VARCHAR(30) NOT NULL,
    item VARCHAR(180) NOT NULL,
    action VARCHAR(20) NOT NULL,
    reason TEXT NOT NULL,
    status VARCHAR(20) NOT NULL,
    reviewer_id VARCHAR(36) REFERENCES users(id),
    note TEXT,
    decided_at VARCHAR(40)
);
CREATE INDEX IF NOT EXISTS ix_order_reviews_order_id ON order_reviews(order_id);
GRANT SELECT ON order_reviews TO app_runtime;
```

To classify existing open tickets, run the following once with the database connection configured. Repeating this command preserves recorded priorities.

```bash
python -m scripts.initialize_priorities
```

From the repository root, with the target project selected:

```bash
gcloud builds submit --config deploy/cloudbuild.yaml --substitutions=_REGION=asia-south1
```

Record the actual image URL and build ID returned by Cloud Build. `cloudbuild.yaml` builds and pushes the image; it does not deploy. Replace `PROJECT_ID`, `REGION`, `INSTANCE`, `SERVICE_ACCOUNT`, and the image in `deploy/cloudrun.yaml` with your real values. Use the built immutable image digest or build-ID tag, not the template's `latest` placeholder.

The Docker image reads Cloud Run's `PORT`, runs as a non-root user, and contains one Uvicorn worker. The service template caps concurrency at 8 and instances at 3; tune after measuring database pool usage and latency. It uses Secret Manager references, Cloud SQL attachment, startup readiness, and liveness probes. Set `GEMINI_MODEL` to a model enabled for your project.

## 4. Deploy privately first

```bash
gcloud run services replace deploy/cloudrun.yaml --region asia-south1
```

The YAML does not grant public invocation. Keep Cloud Run IAM authentication enabled. Grant `roles/run.invoker` only to intended testers and use the authenticated proxy to exercise the browser application:

```bash
gcloud run services proxy omniops --region asia-south1 --port 8081
```

Open `http://127.0.0.1:8081`; the proxy handles Cloud Run identity, and the application still requires its own user sign-in. Direct API calls to a private service can use `X-Serverless-Authorization` for the Cloud Run identity token and `Authorization` for the OmniOps token. Before considering public customer access, add your intended identity provider, distributed abuse controls and operational monitoring. Public invocation is an explicit infrastructure decision, not performed by these files.

## 5. Import and verify

Use the initial administrator to import customer-visible policies and structured orders via the UI/import commands. Production starts with no sample data. Switching embeddings requires `python -m scripts.reindex` from a trusted maintenance environment with the production database URL and Gemini key; do not serve mixed embedding spaces during cutover.

Verify `/health` and `/ready` through an authenticated Cloud Run route, then:

1. Sign in with customer and staff accounts; verify cross-tenant/customer denial.
2. Track an actual permitted order and inspect the citation against its stored record.
3. Ask policy questions in English, Tamil and Hinglish and review generated claims with native speakers.
4. Request a human handoff; verify queue persistence across container restarts and resolution by staff.
5. Run opt-in live integration tests against an isolated test dataset and a real HTTP benchmark against the service.
6. Check provider failures, rate limits, Cloud SQL connection limits, and absence of credentials in logs.

The included in-process demo evaluation is not a Cloud Run latency result. Capture a fresh environment-specific report before making deployment or performance claims.
