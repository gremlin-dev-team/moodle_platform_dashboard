# FEEDBACK.md — local_dashboard review

Reviewed branch: `feature/dashboard-implementation`
Date: 2026-12-21

## Blocking issues (fix these first)

### 1. No link to the dashboard page
`settings.php` creates an `admin_category` and a settings page, but never registers an `admin_externalpage`.

`index.php` calls `admin_externalpage_setup('local_dashboard')`, which fails or redirects because that page does not exist in the admin tree.

**Fix in `settings.php`:** after creating the category, add:

```php
$ADMIN->add('local_dashboard', new admin_externalpage(
    'local_dashboard',
    get_string('pluginname', 'local_dashboard'),
    new moodle_url('/local/dashboard/index.php'),
    'local/dashboard:view'
));
```

Then purge caches. The dashboard link should appear under Site administration → Plugins → Local plugins.

### 2. Missing language strings
`settings.php` calls many strings that are not defined in `lang/en/local_dashboard.php`:

- `enabled`, `enabled_desc`
- `show_total_users`, `show_total_users_desc`
- `show_total_enrolments`, `show_total_enrolments_desc`
- (and the same pattern for every other metric checkbox)
- `timezone`, `timezone_desc`, `date_format`, `date_format_desc`, `time_format`, `time_format_desc`

This is why the settings page shows `[[enabled]]` placeholders.

**Fix:** add every missing key to `lang/en/local_dashboard.php`.

### 3. User filter is not applied
`dashboard_data_provider::get_user_filter()` is a stub (`"u.deleted = 0"`) and is never used in the actual queries.

Per METRICS.md the filter must be:
- role = student
- enrol method = autoenrol OR lti

**Fix:** implement the filter properly and apply it to every metric query that counts users or enrolments.

## Important issues

### 4. Queries ignore the student + enrol filter
Most methods (`get_total_users`, `get_total_enrolments`, `get_active_users`, `get_at_risk_students`, etc.) count all users/enrolments. They need the filter from item 3.

### 5. Potential SQL problems
- `get_average_completion_time`: the JOIN between `course_completions` and `user_enrolments` may produce duplicates if a user has multiple enrolments in the same course. Use a cleaner join or DISTINCT.
- `get_h5p_attempts`: assumes a `status` column on `h5pactivity_attempts`. Verify the actual column name in this Moodle version (often completion is tracked differently).
- `get_certification_rate` and `get_issued_certificates`: fine if `customcert_issues` exists; add a table_exists check or try/catch so a missing table does not white-screen the page.

### 6. version.php is old
`$plugin->version = 2023100100` and `$plugin->requires = 2023041100`. Update to a current date-based version and a requires value that matches the Moodle 5.x series you are running.

### 7. index.php output
Currently dumps the raw array in a `<pre>`. Acceptable for the first working version. After the page loads, replace it with proper HTML/cards per metric.

## Non-blocking / later

- No custom DB tables are required (confirmed). Do not add `install.php` unless you later decide to cache results.
- `lib.php` helper functions (`get_courses`, `get_users`, `get_recent_activity`) are unused by the data provider. Remove or start using them.
- Add basic error handling around DB calls so one bad query does not blank the whole page.

## Suggested order for the local agent

1. Add the `admin_externalpage` in `settings.php`.
2. Fill in all missing language strings.
3. Implement and apply the student + autoenrol/LTI filter.
4. Fix the SQL edge cases and add table-exists guards.
5. Update `version.php`.
6. Purge caches, confirm the dashboard link appears and the page renders data.
