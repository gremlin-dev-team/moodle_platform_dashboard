<?php
// This file is the main entry point for the Moodle Platform Dashboard plugin.

require_once(__DIR__ . '/../../config.php');
require_once($CFG->libdir . '/adminlib.php');
require_once(__DIR__ . '/lib.php');

admin_externalpage_setup('local_dashboard_view');

$PAGE->set_title(get_string('pluginname', 'local_dashboard'));
$PAGE->set_heading(get_string('pluginname', 'local_dashboard'));

echo $OUTPUT->header();

$enabled = get_config('local_dashboard', 'enabled');
if ($enabled !== false && (string) $enabled === '0') {
    echo $OUTPUT->notification(get_string('dashboarddisabled', 'local_dashboard'), 'warning');
    echo $OUTPUT->footer();
    exit;
}

$data = local_dashboard_get_dashboard_data();

$mostviewed = [];
if (!empty($data['most_viewed']) && is_array($data['most_viewed']) && empty($data['most_viewed']['error'])) {
    $rank = 1;
    foreach ($data['most_viewed'] as $item) {
        $mostviewed[] = [
            'rank' => $rank++,
            'name' => $item['name'],
            'course' => $item['course'] ?? '',
            'type' => $item['type'],
            'views' => local_dashboard_format_number($item['views']),
        ];
    }
}

$activeusers = [];
if (!empty($data['active_users']) && is_array($data['active_users']) && empty($data['active_users']['error'])) {
    $activeusers = [
        ['label' => get_string('dailyactiveusers', 'local_dashboard'), 'value' => local_dashboard_format_number($data['active_users']['dau'] ?? 0)],
        ['label' => get_string('weeklyactiveusers', 'local_dashboard'), 'value' => local_dashboard_format_number($data['active_users']['wau'] ?? 0)],
        ['label' => get_string('monthlyactiveusers', 'local_dashboard'), 'value' => local_dashboard_format_number($data['active_users']['mau'] ?? 0)],
    ];
}

$quizattempts = [];
if (!empty($data['quiz_attempts']) && is_array($data['quiz_attempts']) && empty($data['quiz_attempts']['error'])) {
    $quizattempts = [
        ['label' => get_string('numberofquizattempts', 'local_dashboard'), 'value' => local_dashboard_format_number($data['quiz_attempts']['total_attempts'] ?? 0)],
        ['label' => get_string('successrate', 'local_dashboard'), 'value' => local_dashboard_format_number($data['quiz_attempts']['success_rate'] ?? 0, 2) . '%'],
    ];
}

$h5pattempts = [];
if (!empty($data['h5p_attempts']) && is_array($data['h5p_attempts']) && empty($data['h5p_attempts']['error'])) {
    $h5pattempts = [
        ['label' => get_string('numberofh5pattempts', 'local_dashboard'), 'value' => local_dashboard_format_number($data['h5p_attempts']['total_attempts'] ?? 0)],
        ['label' => get_string('successrate', 'local_dashboard'), 'value' => local_dashboard_format_number($data['h5p_attempts']['success_rate'] ?? 0, 2) . '%'],
    ];
}

$grades = (!empty($data['grade_distribution']) && is_array($data['grade_distribution']) && empty($data['grade_distribution']['error']))
    ? $data['grade_distribution']
    : [];

$heatmap = local_dashboard_build_heatmap($data['learning_time_heatmap'] ?? []);

$templatecontext = [
    'filtercaption' => get_string('filtercaption', 'local_dashboard'),
    'show_total_users' => local_dashboard_metric_enabled('show_total_users'),
    'show_total_enrolments' => local_dashboard_metric_enabled('show_total_enrolments'),
    'show_new_enrolments' => local_dashboard_metric_enabled('show_new_enrolments'),
    'show_average_time_to_completion' => local_dashboard_metric_enabled('show_average_time_to_completion'),
    'show_course_completion_rate' => local_dashboard_metric_enabled('show_course_completion_rate'),
    'show_certification_rate' => local_dashboard_metric_enabled('show_certification_rate'),
    'show_at_risk_students' => local_dashboard_metric_enabled('show_at_risk_students'),
    'show_engagement_score' => local_dashboard_metric_enabled('show_engagement_score'),
    'show_issued_certificates' => local_dashboard_metric_enabled('show_issued_certificates'),
    'show_most_viewed_activities' => local_dashboard_metric_enabled('show_most_viewed_activities'),
    'show_active_users' => local_dashboard_metric_enabled('show_active_users'),
    'show_quiz_attempt_success_rates' => local_dashboard_metric_enabled('show_quiz_attempt_success_rates'),
    'show_h5p_attempt_success_rates' => local_dashboard_metric_enabled('show_h5p_attempt_success_rates'),
    'show_grade_distribution' => local_dashboard_metric_enabled('show_grade_distribution'),
    'show_learning_time_heatmap' => local_dashboard_metric_enabled('show_learning_time_heatmap'),
    'total_users_label' => get_string('total_users', 'local_dashboard'),
    'total_enrolments_label' => get_string('total_enrolments', 'local_dashboard'),
    'new_enrolments_label' => get_string('new_enrolments', 'local_dashboard'),
    'avg_completion_time_label' => get_string('avgcompletiontime', 'local_dashboard'),
    'completion_rate_label' => get_string('completion_rate', 'local_dashboard'),
    'certification_rate_label' => get_string('certification_rate', 'local_dashboard'),
    'at_risk_students_label' => get_string('at_risk_students', 'local_dashboard'),
    'engagement_score_label' => get_string('engagement_score', 'local_dashboard'),
    'issued_certificates_label' => get_string('issued_certificates', 'local_dashboard'),
    'most_viewed_label' => get_string('most_viewed', 'local_dashboard'),
    'active_users_label' => get_string('active_users', 'local_dashboard'),
    'quiz_attempts_label' => get_string('quiz_attempts', 'local_dashboard'),
    'h5p_attempts_label' => get_string('h5p_attempts', 'local_dashboard'),
    'grade_distribution_label' => get_string('grade_distribution', 'local_dashboard'),
    'learning_time_label' => get_string('learning_time_heatmap', 'local_dashboard'),
    'activity_label' => get_string('activity', 'local_dashboard'),
    'course_label' => get_string('course', 'local_dashboard'),
    'type_label' => get_string('activitytype', 'local_dashboard'),
    'views_label' => get_string('views', 'local_dashboard'),
    'total_users' => local_dashboard_format_number($data['total_users'] ?? 0),
    'total_enrolments' => local_dashboard_format_number($data['total_enrolments'] ?? 0),
    'new_enrolments' => local_dashboard_format_number($data['new_enrolments'] ?? 0),
    'avg_completion_time' => local_dashboard_format_number($data['avg_completion_time'] ?? 0, 2),
    'completion_rate' => local_dashboard_format_number($data['completion_rate'] ?? 0, 2) . '%',
    'certification_rate' => local_dashboard_format_number($data['certification_rate'] ?? 0, 2) . '%',
    'at_risk_students' => local_dashboard_format_number($data['at_risk_students'] ?? 0),
    'engagement_score' => local_dashboard_format_number($data['engagement_score'] ?? 0, 2),
    'issued_certificates' => local_dashboard_format_number($data['issued_certificates'] ?? 0),
    'most_viewed' => $mostviewed,
    'has_most_viewed' => !empty($mostviewed),
    'active_users' => $activeusers,
    'quiz_attempts' => $quizattempts,
    'h5p_attempts' => $h5pattempts,
    'grade_kde' => local_dashboard_render_grade_kde($grades),
    'heatmap' => $heatmap,
    'nodata' => get_string('no_data', 'local_dashboard'),
];

echo $OUTPUT->render_from_template('local_dashboard/dashboard', $templatecontext);
echo $OUTPUT->footer();
