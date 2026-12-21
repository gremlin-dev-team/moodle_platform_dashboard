<?php
// This file contains helper functions for the Moodle Platform Dashboard plugin.

defined('MOODLE_INTERNAL') || die();

<<<<<<< HEAD
/**
 * Get all courses
 *
 * @return array
 */
=======
>>>>>>> b8121651c19654ef1ac21afcf62c980856a75696
function local_dashboard_get_courses() {
    global $DB;
    return $DB->get_records('course', null, 'fullname');
}

<<<<<<< HEAD
/**
 * Get all users
 *
 * @return array
 */
=======
>>>>>>> b8121651c19654ef1ac21afcf62c980856a75696
function local_dashboard_get_users() {
    global $DB;
    return $DB->get_records('user', null, 'lastname, firstname');
}

<<<<<<< HEAD
/**
 * Get recent activity
 *
 * @return array
 */
=======
>>>>>>> b8121651c19654ef1ac21afcf62c980856a75696
function local_dashboard_get_recent_activity() {
    global $DB;
    $sql = "SELECT * FROM {logstore_standard_log} WHERE timecreated > ? ORDER BY timecreated DESC LIMIT 10";
    return $DB->get_records_sql($sql, [time() - 86400]);
}
<<<<<<< HEAD

/**
 * Get dashboard data
 *
 * @return array
 */
function local_dashboard_get_dashboard_data() {
    global $CFG;
    require_once($CFG->dirroot . '/local/dashboard/classes/dashboard_data_provider.php');
    
    $dataProvider = new \local_dashboard\dashboard_data_provider();
    return $dataProvider->get_dashboard_data();
}
=======
>>>>>>> b8121651c19654ef1ac21afcf62c980856a75696
