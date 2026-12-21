<?php
// This file is the main entry point for the Moodle Platform Dashboard plugin.

defined('MOODLE_INTERNAL') || die();

require_once($CFG->libdir . '/adminlib.php');
<<<<<<< HEAD
require_once($CFG->dirroot . '/local/dashboard/lib.php');
=======
require_once($CFG->dirroot . '/local/dashboard/classes/dashboard_data_provider.php');
>>>>>>> b8121651c19654ef1ac21afcf62c980856a75696

admin_externalpage_setup('local_dashboard');

// Fetch and display the dashboard data.
<<<<<<< HEAD
$dashboardData = local_dashboard_get_dashboard_data();
=======
$dataProvider = new \local_dashboard\dashboard_data_provider();
$dashboardData = $dataProvider->get_dashboard_data();
>>>>>>> b8121651c19654ef1ac21afcf62c980856a75696

echo $OUTPUT->header();
echo $OUTPUT->heading(get_string('pluginname', 'local_dashboard'));

<<<<<<< HEAD
// Display the dashboard data in a more readable format
echo html_writer::start_tag('div', ['class' => 'dashboard-data']);
echo html_writer::start_tag('pre');
echo htmlspecialchars(print_r($dashboardData, true));
echo html_writer::end_tag('pre');
echo html_writer::end_tag('div');

echo $OUTPUT->footer();
=======
echo html_writer::tag('div', print_r($dashboardData, true), ['class' => 'dashboard-data']);

echo $OUTPUT->footer();
>>>>>>> b8121651c19654ef1ac21afcf62c980856a75696
