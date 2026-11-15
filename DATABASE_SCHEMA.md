# HelpFlare database schema

The application uses SQLAlchemy. SQLite is the local default; MySQL is supported through PyMySQL. Run `python manage_db.py` once before serving after a new install or schema migration. Application startup does not change the schema.

The current local database contains schema version 1 and four published records. Schema version numbers are deployment-specific records; the project migration history should be treated as the source of truth.

## Tables

### `support_programs`

Catalogue entries contain `id`, `name`, `description`, `category`, `needs`, `regions`, `eligibility_checks`, `documents`, `deadline_notes`, `application_steps`, `source_name`, `source_url`, `last_verified_on`, `status`, `is_demo`, `updated_at`, and `screening_profile`. Structured list fields are stored in JSON-compatible form. Published entries require an official HTTPS source and verification date. `status` controls whether an entry is returned to users.

### `user_accounts`

Stores `id`, normalized `username`, password hash, and creation timestamp. Passwords are hashed using Werkzeug; plaintext passwords are not stored. Email verification and self-service password reset are not implemented.

### `helpflare_schema_version`

Tracks the applied schema revision for explicit migration/bootstrap management.

## Data retention behavior

Recommendation descriptions and eligibility answers are request-scoped and are not saved in application tables. The offline evaluation tool reads the published catalogue only and emits aggregate metrics and opaque case IDs. Keep completed review files outside the project and out of application logs.

## Backup

Back up the database using a database-consistent method and test restoration before handling sensitive or production data. A unit test covers SQLite's online backup API with synthetic temporary data only. Production MySQL backup, restore, retention, and access controls remain unverified.
