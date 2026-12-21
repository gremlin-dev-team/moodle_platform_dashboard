<?php
// This file contains the dashboard data provider class for the Platform Dashboard plugin.

namespace local_dashboard;

defined('MOODLE_INTERNAL') || die();

/**
 * Provides methods to fetch and process dashboard metrics data.
 *
 * Global filter for user-based metrics:
 * role = student AND (enrol = autoenrol OR enrol = lti)
 */
class dashboard_data_provider {

    /** @var string Enrolment methods included by the global filter. */
    private const ENROL_METHODS_SQL = "'autoenrol', 'lti'";

    /**
     * Get all dashboard data.
     *
     * @return array
     */
    public function get_dashboard_data() {
        $metrics = [
            'total_users' => 'get_total_users',
            'total_enrolments' => 'get_total_enrolments',
            'new_enrolments' => 'get_new_enrolments',
            'most_viewed' => 'get_most_viewed_activities',
            'avg_completion_time' => 'get_average_completion_time',
            'completion_rate' => 'get_completion_rate',
            'certification_rate' => 'get_certification_rate',
            'grade_distribution' => 'get_grade_distribution',
            'active_users' => 'get_active_users',
            'at_risk_students' => 'get_at_risk_students',
            'engagement_score' => 'get_engagement_score',
            'learning_time_heatmap' => 'get_learning_time_heatmap',
            'quiz_attempts' => 'get_quiz_attempts',
            'h5p_attempts' => 'get_h5p_attempts',
            'issued_certificates' => 'get_issued_certificates',
        ];

        $data = [];
        foreach ($metrics as $key => $method) {
            try {
                $data[$key] = $this->{$method}();
            } catch (\Throwable $e) {
                $data[$key] = [
                    'error' => $e->getMessage(),
                ];
            }
        }

        return $data;
    }

    /**
     * FROM/JOIN clause for filtered student enrolments.
     *
     * Aliases: u, ue, e, ctx, ra, r.
     *
     * @return string
     */
    private function filtered_enrolment_from_sql() {
        return "FROM {user} u
                JOIN {user_enrolments} ue ON ue.userid = u.id
                JOIN {enrol} e ON e.id = ue.enrolid
                JOIN {context} ctx ON ctx.instanceid = e.courseid AND ctx.contextlevel = " . CONTEXT_COURSE . "
                JOIN {role_assignments} ra ON ra.contextid = ctx.id AND ra.userid = u.id
                JOIN {role} r ON r.id = ra.roleid";
    }

    /**
     * WHERE clause for the global student + autoenrol/LTI filter.
     *
     * @return string
     */
    private function filtered_enrolment_where_sql() {
        return "u.deleted = 0
                AND ue.status = 0
                AND e.enrol IN (" . self::ENROL_METHODS_SQL . ")
                AND r.shortname = 'student'";
    }

    /**
     * Subquery returning distinct filtered student user ids.
     *
     * @return string
     */
    private function filtered_user_ids_sql() {
        return "SELECT DISTINCT u.id
                " . $this->filtered_enrolment_from_sql() . "
                WHERE " . $this->filtered_enrolment_where_sql();
    }

    /**
     * Whether a table exists in the current Moodle database.
     *
     * @param string $tablename
     * @return bool
     */
    private function table_exists($tablename) {
        global $DB;
        return $DB->get_manager()->table_exists($tablename);
    }

    /**
     * Total registered students matching the global filter.
     *
     * @return int
     */
    private function get_total_users() {
        global $DB;
        $sql = "SELECT COUNT(DISTINCT u.id)
                " . $this->filtered_enrolment_from_sql() . "
                WHERE " . $this->filtered_enrolment_where_sql();
        return (int) $DB->count_records_sql($sql);
    }

    /**
     * Total active enrolments matching the global filter.
     *
     * @return int
     */
    private function get_total_enrolments() {
        global $DB;
        $sql = "SELECT COUNT(DISTINCT ue.id)
                " . $this->filtered_enrolment_from_sql() . "
                WHERE " . $this->filtered_enrolment_where_sql();
        return (int) $DB->count_records_sql($sql);
    }

    /**
     * New filtered enrolments in the last 7 days.
     *
     * @return int
     */
    private function get_new_enrolments() {
        global $DB;
        $weekago = time() - (7 * DAYSECS);
        $sql = "SELECT COUNT(DISTINCT ue.id)
                " . $this->filtered_enrolment_from_sql() . "
                WHERE " . $this->filtered_enrolment_where_sql() . "
                  AND ue.timecreated >= ?";
        return (int) $DB->count_records_sql($sql, [$weekago]);
    }

    /**
     * Most viewed activities/resources by filtered students.
     *
     * @return array
     */
    private function get_most_viewed_activities() {
        global $DB;
        $sql = "SELECT CONCAT(l.component, '-', l.contextinstanceid) AS id,
                       l.contextinstanceid,
                       l.component,
                       COUNT(*) AS view_count
                  FROM {logstore_standard_log} l
                 WHERE l.action = 'viewed'
                   AND l.contextlevel = " . CONTEXT_MODULE . "
                   AND l.component LIKE 'mod_%'
                   AND l.contextinstanceid > 0
                   AND l.userid IN (" . $this->filtered_user_ids_sql() . ")
              GROUP BY l.contextinstanceid, l.component
              ORDER BY view_count DESC";
        $records = $DB->get_records_sql($sql, null, 0, 5);

        $items = [];
        foreach ($records as $record) {
            $modname = preg_replace('/^mod_/', '', $record->component);
            $name = get_string('unknownactivity', 'local_dashboard');
            $course = '';
            $cm = get_coursemodule_from_id($modname, $record->contextinstanceid, 0, false, IGNORE_MISSING);
            if ($cm && !empty($cm->name)) {
                $name = $cm->name;
            }
            if ($cm && !empty($cm->course)) {
                $courserecord = $DB->get_record('course', ['id' => $cm->course], 'id, fullname', IGNORE_MISSING);
                if ($courserecord) {
                    $course = $courserecord->fullname;
                }
            }
            $items[] = [
                'name' => $name,
                'course' => $course,
                'type' => $modname,
                'views' => (int) $record->view_count,
            ];
        }
        return $items;
    }

    /**
     * Average time to completion in hours.
     *
     * Uses the earliest matching enrolment in the completed course to avoid
     * duplicate joins when a user has more than one enrolment row.
     *
     * @return float
     */
    private function get_average_completion_time() {
        global $DB;
        $sql = "SELECT AVG(c.timecompleted - firstenrol.timecreated) AS avg_time
                  FROM {course_completions} c
                  JOIN (
                        SELECT ue.userid, e.courseid, MIN(ue.timecreated) AS timecreated
                        " . $this->filtered_enrolment_from_sql() . "
                         WHERE " . $this->filtered_enrolment_where_sql() . "
                      GROUP BY ue.userid, e.courseid
                  ) firstenrol ON firstenrol.userid = c.userid AND firstenrol.courseid = c.course
                 WHERE c.timecompleted IS NOT NULL
                   AND c.timecompleted > 0";
        $result = $DB->get_record_sql($sql);
        if (!$result || $result->avg_time === null) {
            return 0;
        }
        return round(((float) $result->avg_time) / HOURSECS, 2);
    }

    /**
     * Course completion rate for filtered enrolments.
     *
     * @return float
     */
    private function get_completion_rate() {
        global $DB;
        $totalenrolments = $this->get_total_enrolments();
        if ($totalenrolments === 0) {
            return 0;
        }

        $sql = "SELECT COUNT(DISTINCT CONCAT(c.userid, '-', c.course))
                  FROM {course_completions} c
                  JOIN (
                        SELECT DISTINCT ue.userid, e.courseid
                        " . $this->filtered_enrolment_from_sql() . "
                         WHERE " . $this->filtered_enrolment_where_sql() . "
                  ) filtered ON filtered.userid = c.userid AND filtered.courseid = c.course
                 WHERE c.timecompleted IS NOT NULL
                   AND c.timecompleted > 0";
        $completed = (int) $DB->count_records_sql($sql);
        return round(($completed / $totalenrolments) * 100, 2);
    }

    /**
     * Percentage of filtered students who received a certificate.
     *
     * @return float
     */
    private function get_certification_rate() {
        global $DB;
        if (!$this->table_exists('customcert_issues')) {
            return 0;
        }

        $totalusers = $this->get_total_users();
        if ($totalusers === 0) {
            return 0;
        }

        $sql = "SELECT COUNT(DISTINCT ci.userid)
                  FROM {customcert_issues} ci
                 WHERE ci.userid IN (" . $this->filtered_user_ids_sql() . ")";
        $issued = (int) $DB->count_records_sql($sql);
        return round(($issued / $totalusers) * 100, 2);
    }

    /**
     * Final course grades for filtered students, normalised to 0-100.
     *
     * @return array
     */
    private function get_grade_distribution() {
        global $DB;
        $sql = "SELECT DISTINCT g.id, g.finalgrade, gi.grademax
                  FROM {grade_grades} g
                  JOIN {grade_items} gi ON g.itemid = gi.id
                  JOIN {user} u ON u.id = g.userid
                  JOIN {user_enrolments} ue ON ue.userid = u.id
                  JOIN {enrol} e ON e.id = ue.enrolid AND e.courseid = gi.courseid
                  JOIN {context} ctx ON ctx.instanceid = e.courseid AND ctx.contextlevel = " . CONTEXT_COURSE . "
                  JOIN {role_assignments} ra ON ra.contextid = ctx.id AND ra.userid = u.id
                  JOIN {role} r ON r.id = ra.roleid
                 WHERE gi.itemtype = 'course'
                   AND g.finalgrade IS NOT NULL
                   AND " . $this->filtered_enrolment_where_sql();
        $records = $DB->get_records_sql($sql);

        $values = [];
        foreach ($records as $record) {
            $grademax = (float) $record->grademax;
            $grade = (float) $record->finalgrade;
            if ($grademax > 0) {
                $grade = ($grade / $grademax) * 100;
            }
            $values[] = max(0, min(100, $grade));
        }
        return $values;
    }

    /**
     * Unique filtered students with meaningful activity in DAU/WAU/MAU windows.
     *
     * @return array
     */
    private function get_active_users() {
        return [
            'dau' => $this->count_active_users(DAYSECS),
            'wau' => $this->count_active_users(WEEKSECS),
            'mau' => $this->count_active_users(30 * DAYSECS),
        ];
    }

    /**
     * Count distinct filtered students with a non-login log event in a window.
     *
     * @param int $windowseconds
     * @return int
     */
    private function count_active_users($windowseconds) {
        global $DB;
        $since = time() - $windowseconds;
        $sql = "SELECT COUNT(DISTINCT l.userid)
                  FROM {logstore_standard_log} l
                 WHERE l.timecreated >= ?
                   AND l.action <> 'loggedin'
                   AND l.userid IN (" . $this->filtered_user_ids_sql() . ")";
        return (int) $DB->count_records_sql($sql, [$since]);
    }

    /**
     * Filtered students with no activity in the last 14 days.
     *
     * @return int
     */
    private function get_at_risk_students() {
        global $DB;
        $since = time() - (14 * DAYSECS);
        $sql = "SELECT COUNT(DISTINCT u.id)
                " . $this->filtered_enrolment_from_sql() . "
                 WHERE " . $this->filtered_enrolment_where_sql() . "
                   AND NOT EXISTS (
                        SELECT 1
                          FROM {logstore_standard_log} l
                         WHERE l.userid = u.id
                           AND l.timecreated >= ?
                           AND l.action <> 'loggedin'
                   )";
        return (int) $DB->count_records_sql($sql, [$since]);
    }

    /**
     * Average qualifying log events per filtered student in the last 7 days.
     *
     * Students with no qualifying events contribute a score of 0.
     *
     * @return float
     */
    private function get_engagement_score() {
        global $DB;
        $totalusers = $this->get_total_users();
        if ($totalusers === 0) {
            return 0;
        }

        $weekago = time() - WEEKSECS;
        $sql = "SELECT COUNT(*)
                  FROM {logstore_standard_log} l
                 WHERE l.timecreated >= ?
                   AND l.action <> 'loggedin'
                   AND l.userid IN (" . $this->filtered_user_ids_sql() . ")";
        $events = (int) $DB->count_records_sql($sql, [$weekago]);
        return round($events / $totalusers, 2);
    }

    /**
     * Learner activity bucketed by weekday and hour.
     *
     * @return array
     */
    private function get_learning_time_heatmap() {
        global $DB;
        $sql = "SELECT CONCAT(DAYOFWEEK(FROM_UNIXTIME(l.timecreated)), '-', HOUR(FROM_UNIXTIME(l.timecreated))) AS id,
                       DAYOFWEEK(FROM_UNIXTIME(l.timecreated)) AS day_of_week,
                       HOUR(FROM_UNIXTIME(l.timecreated)) AS hour_of_day,
                       COUNT(*) AS activity_count
                  FROM {logstore_standard_log} l
                 WHERE l.userid IN (" . $this->filtered_user_ids_sql() . ")
                   AND l.action <> 'loggedin'
              GROUP BY DAYOFWEEK(FROM_UNIXTIME(l.timecreated)),
                       HOUR(FROM_UNIXTIME(l.timecreated))
              ORDER BY day_of_week, hour_of_day";
        return $DB->get_records_sql($sql);
    }

    /**
     * Quiz attempts and success rate for filtered students.
     *
     * @return array
     */
    private function get_quiz_attempts() {
        global $DB;
        if (!$this->table_exists('quiz_attempts')) {
            return ['total_attempts' => 0, 'passed_attempts' => 0, 'success_rate' => 0];
        }

        $sql = "SELECT COUNT(DISTINCT qa.id) AS total_attempts,
                       COUNT(DISTINCT CASE
                           WHEN qa.state = 'finished'
                            AND qa.sumgrades IS NOT NULL
                            AND q.sumgrades > 0
                            AND (qa.sumgrades / q.sumgrades) >= 0.6
                           THEN qa.id
                       END) AS passed_attempts
                  FROM {quiz_attempts} qa
                  JOIN {quiz} q ON q.id = qa.quiz
                 WHERE qa.preview = 0
                   AND qa.userid IN (" . $this->filtered_user_ids_sql() . ")";
        $result = $DB->get_record_sql($sql);
        $total = (int) ($result->total_attempts ?? 0);
        $passed = (int) ($result->passed_attempts ?? 0);
        return [
            'total_attempts' => $total,
            'passed_attempts' => $passed,
            'success_rate' => $total > 0 ? round(($passed / $total) * 100, 2) : 0,
        ];
    }

    /**
     * H5P attempts and success rate for filtered students.
     *
     * @return array
     */
    private function get_h5p_attempts() {
        global $DB;
        if (!$this->table_exists('h5pactivity_attempts')) {
            return ['total_attempts' => 0, 'completed_attempts' => 0, 'successful_attempts' => 0, 'success_rate' => 0];
        }

        $sql = "SELECT COUNT(*) AS total_attempts,
                       SUM(CASE WHEN h5p.completion = 1 THEN 1 ELSE 0 END) AS completed_attempts,
                       SUM(CASE WHEN h5p.success = 1 THEN 1 ELSE 0 END) AS successful_attempts
                  FROM {h5pactivity_attempts} h5p
                 WHERE h5p.userid IN (" . $this->filtered_user_ids_sql() . ")";
        $result = $DB->get_record_sql($sql);
        $total = (int) ($result->total_attempts ?? 0);
        $successful = (int) ($result->successful_attempts ?? 0);
        return [
            'total_attempts' => $total,
            'completed_attempts' => (int) ($result->completed_attempts ?? 0),
            'successful_attempts' => $successful,
            'success_rate' => $total > 0 ? round(($successful / $total) * 100, 2) : 0,
        ];
    }

    /**
     * Certificates issued to filtered students.
     *
     * @return int
     */
    private function get_issued_certificates() {
        global $DB;
        if (!$this->table_exists('customcert_issues')) {
            return 0;
        }

        $sql = "SELECT COUNT(*)
                  FROM {customcert_issues} ci
                 WHERE ci.userid IN (" . $this->filtered_user_ids_sql() . ")";
        return (int) $DB->count_records_sql($sql);
    }
}
