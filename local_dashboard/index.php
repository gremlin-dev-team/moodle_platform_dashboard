<?php
// This file is the main entry point for the Moodle Platform Dashboard plugin.

defined('MOODLE_INTERNAL') || die();

require_once($CFG->libdir . '/adminlib.php');
require_once($CFG->dirroot . '/local/dashboard/classes/dashboard_data_provider.php');

admin_externalpage_setup('local_dashboard');

// Fetch and display the dashboard data.
$dataProvider = new \local_dashboard\dashboard_data_provider();
$dashboardData = $dataProvider->get_dashboard_data();

echo $OUTPUT->header();
echo $OUTPUT->heading(get_string('pluginname', 'local_dashboard'));

echo html_writer::tag('div', print_r($dashboardData, true), ['class' => 'dashboard-data']);

echo $OUTPUT->footer();
