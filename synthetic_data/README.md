# Moodle synthetic analytics data seeder

Target: installed Moodle 5.3.x on MariaDB 11.4.0+ (InnoDB), Python 3.10+ and PyMySQL. This is a **database analytics fixture for a disposable staging clone**, not a production data migration or an end-to-end LTI test harness.


## Changes for Moodle 5.3

This edition replaces the earlier 4.5 loader; do not bypass the old loader's version guard. The JSON plan format and generation defaults are unchanged, so previously generated plans can be reused (subject to normal validation).

- Accepts Moodle 5.3.x stable build numbers beginning `20261005`, including fractional plus builds. Rejects other branches and MariaDB versions below 11.4.0. Reports actual Moodle, MariaDB and prerequisite plugin versions.
- Stores question categories in the private quiz module context instead of the old course context. No shared `mod_qbank` instance is needed. Checks that generated question references use the same quiz context as their bank.
- Uses `course_modules_completion.overrideby` and omits the removed `viewed` column. No view-based completion criterion is configured for these activities.
- Uses the quiz's `reviewmaxmarks` and `duedate` fields; one overall quiz grade, with no custom question numbering or quiz subgrades.
- Writes `customcert_issues.studentemailed=0` when the installed plugin has the field (no synthetic emails were actually sent), and disables certificate notifications and automatic issuance. Use a Custom certificate release compatible with 5.3 and an installed/enabled autoenrol plugin. Plugin availability and field shapes are checked against the actual installation.
- Explicitly populates required user text columns and sets `emailstop=1` in addition to `nologin` authentication.

The 5.3 updates have been source-reviewed and the offline generator/version tests pass. No live Moodle 5.3 database was available, so this is not a certified database integration test. The transactional SQL rehearsal remains mandatory before committing on an offline staging clone.


## Setup and safety

1. Back up the database and moodledata. Use a disposable clone, isolated from production and outbound integrations. Stop **all** Moodle web processes, cron, workers and other database writers during import. Maintenance mode alone is insufficient. The seeder's advisory lock coordinates only other seeders, not Moodle itself. Do not enable cron on the fixture before assessing plugin side effects.
2. Install Python dependencies (`python -m pip install -r requirements.txt`). The generator/validator need only the standard library. On systems without the IANA timezone database, install `tzdata`.
3. Enable completion tracking and ensure the manual, LTI (Publish as LTI tool) and autoenrol enrolment plugins are installed and enabled. `autoenrol` is not a standard Moodle core enrolment method; supply `--auto-method` if your installed automatic enrolment plugin uses another identifier. The standard `student`, `editingteacher`, `manager` roles and enabled `page`, `quiz`, `h5pactivity`, `customcert` modules are required.
4. Provide two existing source activities in the cloned site. Use **course module IDs**, i.e. the `id` parameter in `/mod/h5pactivity/view.php?id=123` and `/mod/customcert/view.php?id=124`, not the activity-instance IDs. The H5P source must use core H5P, have tracking enabled and have a single local non-alias `.h5p` file. Choose a package with scoreable interactions; set `h5p_maxscore` to match its maximum raw score. The Custom certificate source must have a template containing at least one page and element, using only text, studentname, coursename or code elements (no external image/file references). The source activities are not modified; the script clones their required records and shares the existing content-addressed H5P file.

## Generate and edit the dataset

```bash
python moodle_synthetic.py self-test
python moodle_synthetic.py generate --config example_config.json \
    --out moodle_plan.json --summary moodle_preview.json
python moodle_synthetic.py validate --plan moodle_plan.json
```

The plan is an ordinary JSON file containing `config`, `as_of` (Unix seconds), course and category definitions, and users with nested enrolments and sessions. The sessions contain view events and optional quiz or H5P attempts. Certificate issuance timestamps are stored per enrolment. Edit names, course assignments, activity times, answers and raw scores, then validate again. Database IDs are allocated at import, not embedded in the plan. Editing dependent data may require editing/removing a certificate timestamp; the validator rejects inconsistent chronologies and other invalid plans. Plan files are written atomically. Use a JSON-aware editor for the full dataset (approximately 13 MB with the default seed).

Configuration keys and CLI overrides are shown in `example_config.json` and `generate --help`. Each run uses a deterministic seed and an as-of time (defaults to current time). To reproduce the bundled preview:

```bash
python moodle_synthetic.py generate --as-of 2026-12-08T15:00:00+00:00
```

Start with a small smoke dataset:

```bash
python moodle_synthetic.py generate --users 200 --staff 8 --courses 4 \
    --namespace synthetic_smoke --out smoke.json --summary smoke_preview.json
```

## Rehearse the import (no commit)

```bash
export MOODLE_DB_PASSWORD='YOUR_STAGING_PASSWORD'
python moodle_synthetic.py apply --plan moodle_plan.json --staging \
    --db moodle_staging --db-user moodle_seed --host 127.0.0.1 \
    --h5p-source-cmid 123 --cert-source-cmid 124 \
    --moodledata /path/to/staging/moodledata --batch 750
```

Replace the database, user, source IDs and path. The DB account needs SELECT, INSERT and UPDATE access to the relevant schema, access to information_schema metadata, and the ability to acquire a named advisory lock. No DDL or global changes are performed. Remote DB connections require `--ssl-ca` for verified TLS. `--socket`, `--port`, `--prefix` and `--auto-method` are available. The prefix defaults to `mdl_` (the misspellings in the original table list are normalized).

The script opens a single transaction, checks actual table/column metadata and the Moodle 5.3.x build and MariaDB 11.4.0+ server version, validates prerequisite plugins and source activities, allocates IDs, inserts batches, and checks row counts and explicit logical references. Physical FK checks remain on. A failure rolls back the transaction; a successful rehearsal also rolls back. InnoDB auto-increment counters can advance even after rollback. `moodle_load_report.json` records counts, course IDs, metrics, and whether the transaction committed. Inspect the report and errors. The rehearsal is essential because no live Moodle/MariaDB instance was available for integration testing.

## Commit only after a successful rehearsal

Run the same `apply` command with `--commit --confirm-database moodle_staging` appended (the confirmation must equal the actual database name). For a commit, the script requires access to moodledata for SHA-1 verification of the H5P file, or an explicit `--accept-unverified-h5p-file` override (not recommended). Do not use the override unless the package's existence has been independently verified. Purge Moodle caches afterward from the Moodle root directory (`php admin/cli/purge_caches.php`), before reopening the isolated site. Verify the fixture in your dashboards. Use a new namespace for a separate run; the script refuses duplicate user/course namespaces. There is no destructive cleanup command; restore the staging snapshot to remove a fixture.

## Scope and metric definitions

Defaults: 6,000 new accounts (5,970 students; 30 staff with course-level teacher/manager roles), 12 courses in 3 categories, 365 days of history, LTI/autoenrol split 40/60, and four page resources, one ten-question true/false quiz, one core H5P activity, and one certificate activity per course. Staff have manual enrolments only; each student uses one consistent enrolment method across their courses. Student-level and enrolment-level ratios are validated within 30–50% LTI. Existing site records are not included in the offline preview.

The generator creates different learner profiles (engaged, regular, sporadic, dormant, never active), varying course popularity, enrolment waves, weekday/hour rhythms, multiple enrolments, repeated assessments, and completion-dependent certificate issuance. All accounts use `nologin`, reserved example.invalid emails and test-network IPs. They are intentionally not usable real accounts.

- Course completion = passing quiz (>=60/100) AND at least one completed H5P attempt. Completion time is the later of the two first qualifying timestamps. Course grade = mean of available best activity grades, normalized to 100. No activity grade is invented before a completed attempt.
- Certificate rate = issued certificates / student enrolments (and separately / completed enrolments). Each issuance has a unique code and follows course completion. No PDF files or actual emails are generated.
- Quiz pass rate = passing finished attempts / finished attempts. H5P completion and success are separate; H5P success uses a completed attempt with raw score equal to maximum raw score, matching core H5P's overall result calculation. H5P result records represent overall attempts, not real package-specific per-question xAPI interactions.
- DAU/WAU/MAU in the preview are distinct student users with view events in rolling 24-hour/7-day/30-day windows relative to `as_of`. The inactive count excludes never-active students; at risk = student with at least one incomplete enrolment at least 14 days old and no course session in the last 14 days.
- The plan preview includes a session-duration heatmap and view-event heatmap in the configured timezone. Moodle standard logs have no native session duration; a database dashboard must estimate learning time from adjacent events (with an inactivity cap) or use H5P duration. The preview session duration is synthetic ground truth and is not stored as a separate duration column in standard logs. Engagement is an illustrative 0–100 proxy (2 per session + .03 per minute + 3 per attempt + 10 per completed course + 10 for activity within 7 days, capped at 100), not an official Moodle engagement metric. Dashboard definitions can differ.

All requested Moodle tables are populated except `mdl_modules`, which is deliberately read-only: it is Moodle's installed module registry. Course module instances reference its existing IDs. Extra supporting tables are required for valid Moodle records, including course sections, role assignments, grade categories/items, question bank/version/usage/attempt/step tables, H5P attempt results, module/course completion criteria, certificate templates/pages/elements and Moodle file metadata.

## Known limitations and verification status

- Generation, determinism, edited-plan validation and full 6,000-user metrics were tested offline. No real MariaDB/Moodle installation was available; the actual INSERT statements, plugin-specific requirements, Moodle UI rendering and cron behaviour have not been integration-tested. Treat the loader as a staging fixture and use the SQL rehearsal before committing. A different Moodle release or plugin schema may be rejected.
- SQL bypasses Moodle's PHP APIs, hooks, plugin provisioning and event processing. The synthetic LTI/autoenrol enrolments and roles are intended for analytics, not working LTI registrations, LTI deployments, tool launches, or automatic enrolment triggers. The H5P activity points to real source package content, but its generated attempts are not actual xAPI events. Custom certificate issue rows are synthetic; rendering PDFs is not tested. No grade history is generated. Do not run these records on a live learning system.
- Course completion tracking and course module availability are seeded for the selected criteria; Moodle plugin-specific derived data may be rebuilt or changed by scheduled tasks. Logs are synthetic event rows, not actions performed through the Moodle UI. User statistics, activity views and preview metrics can differ from sitewide reports that include existing users, apply other filters or count activity differently.
- The 5.3 XMLDB schemas are the reference, with installed-schema inspection at runtime. Full MySQL/MariaDB compatibility depends on your actual plugin versions and configuration.

Reference schema sources (Moodle 5.3):
- Core: https://github.com/moodle/moodle/blob/MOODLE_503_STABLE/public/lib/db/install.xml
- Quiz: https://github.com/moodle/moodle/blob/MOODLE_503_STABLE/public/mod/quiz/db/install.xml
- H5P: https://github.com/moodle/moodle/blob/MOODLE_503_STABLE/public/mod/h5pactivity/db/install.xml
- Custom certificate: https://github.com/mdjnelson/moodle-mod_customcert/blob/MOODLE_503_STABLE/db/install.xml

- Moodle 5.3 requirements and releases: https://moodledev.io/general/releases/5.3
- Private quiz question banks: https://docs.moodle.org/503/en/Question_banks
- Custom certificate releases: https://marketplace.moodle.com/plugins/mod_customcert/versions
