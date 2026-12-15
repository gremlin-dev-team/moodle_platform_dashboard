<?php
// This file contains helper functions for the Moodle Platform Dashboard plugin.

defined('MOODLE_INTERNAL') || die();

function local_dashboard_get_courses() {
    global $DB;
    return $DB->get_records('course', null, 'fullname');
}

function local_dashboard_get_users() {
    global $DB;
    return $DB->get_records('user', null, 'lastname, firstname');
}

function local_dashboard_get_recent_activity() {
    global $DB;
    $sql = "SELECT * FROM {logstore_standard_log} WHERE timecreated > ? ORDER BY timecreated DESC LIMIT 10";
    return $DB->get_records_sql($sql, [time() - 86400]);
}
