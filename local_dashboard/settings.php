<?php
// This file defines the settings for the Moodle Platform Dashboard plugin.

defined('MOODLE_INTERNAL') || die();

if ($hassiteconfig) {
    $ADMIN->add('localplugins', new admin_category('local_dashboard', get_string('pluginname', 'local_dashboard')));

    // The page name must differ from the category name; Moodle admin nodes are unique.
    $ADMIN->add('local_dashboard', new admin_externalpage(
        'local_dashboard_view',
        get_string('pluginname', 'local_dashboard'),
        new moodle_url('/local/dashboard/index.php'),
        'local/dashboard:view'
    ));

    $settings = new admin_settingpage(
        'local_dashboard_settings',
        get_string('settings', 'local_dashboard'),
        'local/dashboard:manage'
    );

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/enabled',
        get_string('enabled', 'local_dashboard'),
        get_string('enabled_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_total_users',
        get_string('show_total_users', 'local_dashboard'),
        get_string('show_total_users_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_total_enrolments',
        get_string('show_total_enrolments', 'local_dashboard'),
        get_string('show_total_enrolments_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_new_enrolments',
        get_string('show_new_enrolments', 'local_dashboard'),
        get_string('show_new_enrolments_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_most_viewed_activities',
        get_string('show_most_viewed_activities', 'local_dashboard'),
        get_string('show_most_viewed_activities_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_average_time_to_completion',
        get_string('show_average_time_to_completion', 'local_dashboard'),
        get_string('show_average_time_to_completion_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_course_completion_rate',
        get_string('show_course_completion_rate', 'local_dashboard'),
        get_string('show_course_completion_rate_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_certification_rate',
        get_string('show_certification_rate', 'local_dashboard'),
        get_string('show_certification_rate_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_grade_distribution',
        get_string('show_grade_distribution', 'local_dashboard'),
        get_string('show_grade_distribution_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_active_users',
        get_string('show_active_users', 'local_dashboard'),
        get_string('show_active_users_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_at_risk_students',
        get_string('show_at_risk_students', 'local_dashboard'),
        get_string('show_at_risk_students_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_engagement_score',
        get_string('show_engagement_score', 'local_dashboard'),
        get_string('show_engagement_score_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_learning_time_heatmap',
        get_string('show_learning_time_heatmap', 'local_dashboard'),
        get_string('show_learning_time_heatmap_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_quiz_attempt_success_rates',
        get_string('show_quiz_attempt_success_rates', 'local_dashboard'),
        get_string('show_quiz_attempt_success_rates_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_h5p_attempt_success_rates',
        get_string('show_h5p_attempt_success_rates', 'local_dashboard'),
        get_string('show_h5p_attempt_success_rates_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configcheckbox(
        'local_dashboard/show_issued_certificates',
        get_string('show_issued_certificates', 'local_dashboard'),
        get_string('show_issued_certificates_desc', 'local_dashboard'),
        1
    ));

    $settings->add(new admin_setting_configtext(
        'local_dashboard/timezone',
        get_string('timezone', 'local_dashboard'),
        get_string('timezone_desc', 'local_dashboard'),
        'UTC'
    ));

    $settings->add(new admin_setting_configtext(
        'local_dashboard/date_format',
        get_string('date_format', 'local_dashboard'),
        get_string('date_format_desc', 'local_dashboard'),
        'Y-m-d'
    ));

    $settings->add(new admin_setting_configtext(
        'local_dashboard/time_format',
        get_string('time_format', 'local_dashboard'),
        get_string('time_format_desc', 'local_dashboard'),
        'H:i'
    ));

    $ADMIN->add('local_dashboard', $settings);
}
