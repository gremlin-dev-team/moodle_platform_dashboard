<?php
// This file is the main entry point for the Moodle Platform Dashboard plugin.

defined('MOODLE_INTERNAL') || die();

require_once($CFG->libdir . '/adminlib.php');
require_once($CFG->dirroot . '/local/dashboard/lib.php');

admin_externalpage_setup('local_dashboard');

// Fetch and display the dashboard data.
$dashboardData = local_dashboard_get_dashboard_data();

echo $OUTPUT->header();
echo $OUTPUT->heading(get_string('pluginname', 'local_dashboard'));

// Display the dashboard data in a more readable format
echo html_writer::start_tag('div', ['class' => 'dashboard-data']);
echo html_writer::start_tag('pre');
echo htmlspecialchars(print_r($dashboardData, true));
echo html_writer::end_tag('pre');
echo html_writer::end_tag('div');

echo $OUTPUT->footer();