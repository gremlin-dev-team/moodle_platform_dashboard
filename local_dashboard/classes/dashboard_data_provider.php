<?php
// This file contains the dashboard data provider class for the Platform Dashboard plugin.

namespace local_dashboard;

defined('MOODLE_INTERNAL') || die();

require_once($CFG->libdir . '/gradelib.php');
require_once($CFG->dirroot . '/course/lib.php');

/**
 * Class dashboard_data_provider
 *
 * Provides methods to fetch and process dashboard metrics data.
 */
class dashboard_data_provider {

    /**
     * Get all dashboard data
     *
     * @return array
     */
    public function get_dashboard_data() {
        global $DB;

        $data = array();

        // Apply global filter: role = student AND (enrol = autoenrol OR enrol = LTI)
        $userfilter = $this->get_user_filter();

        // Total registered users
        $data['total_users'] = $this->get_total_users();

        // Total enrolments
        $data['total_enrolments'] = $this->get_total_enrolments();

        // New enrolments over time (last 7 days)
        $data['new_enrolments'] = $this->get_new_enrolments();

        // Most viewed activities/resources
        $data['most_viewed'] = $this->get_most_viewed_activities();

        // Average time to completion (hrs)
        $data['avg_completion_time'] = $this->get_average_completion_time();

        // Course completion rate
        $data['completion_rate'] = $this->get_completion_rate();

        // Certification rate
        $data['certification_rate'] = $this->get_certification_rate();

        // Grade distribution
        $data['grade_distribution'] = $this->get_grade_distribution();

        // Active users (DAU)
        $data['active_users'] = $this->get_active_users();

        // At-risk students
        $data['at_risk_students'] = $this->get_at_risk_students();

        // Engagement score
        $data['engagement_score'] = $this->get_engagement_score();

        // Learning time heatmap
        $data['learning_time_heatmap'] = $this->get_learning_time_heatmap();

        // Quiz attempt/success rates
        $data['quiz_attempts'] = $this->get_quiz_attempts();

        // H5P attempt/success rates
        $data['h5p_attempts'] = $this->get_h5p_attempts();

        // Issued certificates
        $data['issued_certificates'] = $this->get_issued_certificates();

        return $data;
    }

    /**
     * Get user filter criteria
     *
     * @return string
     */
    private function get_user_filter() {
        // Filter for students with autoenrol or LTI enrolment methods
        // This query joins user_enrolments with enrol to check the enrol method
        return "u.deleted = 0 AND ue.status = 0 AND e.enrol IN ('auto', 'lti')";
    }

    /**
     * Get total number of registered users
     *
     * @return int
     */
    private function get_total_users() {
        global $DB;
        $sql = "SELECT COUNT(DISTINCT u.id) 
                FROM {user} u
                JOIN {user_enrolments} ue ON u.id = ue.userid
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE " . $this->get_user_filter();
        return $DB->count_records_sql($sql);
    }

    /**
     * Get total number of enrolments
     *
     * @return int
     */
    private function get_total_enrolments() {
        global $DB;
        $sql = "SELECT COUNT(*) 
                FROM {user_enrolments} ue
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE ue.status = 0 AND e.enrol IN ('auto', 'lti')";
        return $DB->count_records_sql($sql);
    }

    /**
     * Get new enrolments in the last 7 days
     *
     * @return int
     */
    private function get_new_enrolments() {
        global $DB;
        $weekago = time() - (7 * 24 * 60 * 60);
        $sql = "SELECT COUNT(*) 
                FROM {user_enrolments} ue
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE ue.timecreated >= ? AND e.enrol IN ('auto', 'lti')";
        return $DB->count_records_sql($sql, array($weekago));
    }

    /**
     * Get most viewed activities/resources
     *
     * @return array
     */
    private function get_most_viewed_activities() {
        global $DB;
        $sql = "SELECT 
                    l.contextinstanceid,
                    l.component,
                    l.action,
                    COUNT(*) as view_count
                FROM {logstore_standard_log} l
                WHERE l.action = 'viewed'
                GROUP BY l.contextinstanceid, l.component, l.action
                ORDER BY view_count DESC
                LIMIT 10";
        return $DB->get_records_sql($sql);
    }

    /**
     * Get average time to completion in hours
     *
     * @return float
     */
    private function get_average_completion_time() {
        global $DB;
        $sql = "SELECT AVG(c.timecompleted - ue.timecreated) as avg_time
                FROM {course_completions} c
                JOIN {user_enrolments} ue ON c.userid = ue.userid AND c.course = ue.courseid
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE c.timecompleted IS NOT NULL AND e.enrol IN ('auto', 'lti')";
        $result = $DB->get_record_sql($sql);
        return $result ? $result->avg_time / 3600 : 0;
    }

    /**
     * Get course completion rate
     *
     * @return float
     */
    private function get_completion_rate() {
        global $DB;
        $total_enrolments = $this->get_total_enrolments();
        if ($total_enrolments == 0) {
            return 0;
        }

        $sql = "SELECT COUNT(*) as completed
                FROM {course_completions} c
                JOIN {user_enrolments} ue ON c.userid = ue.userid AND c.course = ue.courseid
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE c.timecompleted IS NOT NULL AND e.enrol IN ('auto', 'lti')";
        $result = $DB->get_record_sql($sql);
        return $result ? ($result->completed / $total_enrolments) * 100 : 0;
    }

    /**
     * Get certification rate
     *
     * @return float
     */
    private function get_certification_rate() {
        global $DB;
        $total_enrolments = $this->get_total_enrolments();
        if ($total_enrolments == 0) {
            return 0;
        }

        // Assuming customcert_issues table exists
        $sql = "SELECT COUNT(*) as issued
                FROM {customcert_issues} ci
                JOIN {user_enrolments} ue ON ci.userid = ue.userid
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE e.enrol IN ('auto', 'lti')";
        $result = $DB->get_record_sql($sql);
        return $result ? ($result->issued / $total_enrolments) * 100 : 0;
    }

    /**
     * Get grade distribution
     *
     * @return array
     */
    private function get_grade_distribution() {
        global $DB;
        $sql = "SELECT 
                    CASE 
                        WHEN g.finalgrade >= 90 THEN '90-100%'
                        WHEN g.finalgrade >= 80 THEN '80-89%'
                        WHEN g.finalgrade >= 70 THEN '70-79%'
                        WHEN g.finalgrade >= 60 THEN '60-69%'
                        WHEN g.finalgrade >= 50 THEN '50-59%'
                        ELSE 'Below 50%'
                    END as grade_range,
                    COUNT(*) as count
                FROM {grade_grades} g
                JOIN {grade_items} gi ON g.itemid = gi.id
                JOIN {user_enrolments} ue ON g.userid = ue.userid
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE gi.itemtype = 'course' AND e.enrol IN ('auto', 'lti')
                GROUP BY 
                    CASE 
                        WHEN g.finalgrade >= 90 THEN '90-100%'
                        WHEN g.finalgrade >= 80 THEN '80-89%'
                        WHEN g.finalgrade >= 70 THEN '70-79%'
                        WHEN g.finalgrade >= 60 THEN '60-69%'
                        WHEN g.finalgrade >= 50 THEN '50-59%'
                        ELSE 'Below 50%'
                    END
                ORDER BY 
                    CASE 
                        WHEN g.finalgrade >= 90 THEN 1
                        WHEN g.finalgrade >= 80 THEN 2
                        WHEN g.finalgrade >= 70 THEN 3
                        WHEN g.finalgrade >= 60 THEN 4
                        WHEN g.finalgrade >= 50 THEN 5
                        ELSE 6
                    END";
        return $DB->get_records_sql($sql);
    }

    /**
     * Get active users (DAU)
     *
     * @return int
     */
    private function get_active_users() {
        global $DB;
        $weekago = time() - (7 * 24 * 60 * 60);
        $sql = "SELECT COUNT(DISTINCT l.userid) as active_users
                FROM {logstore_standard_log} l
                JOIN {user_enrolments} ue ON l.userid = ue.userid
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE l.timecreated >= ? AND e.enrol IN ('auto', 'lti')
                AND l.action != 'login'"; // Exclude pure login events
        return $DB->count_records_sql($sql, array($weekago));
    }

    /**
     * Get at-risk students (no activity in last 14 days)
     *
     * @return int
     */
    private function get_at_risk_students() {
        global $DB;
        $two_weeks_ago = time() - (14 * 24 * 60 * 60);
        $sql = "SELECT COUNT(DISTINCT u.id) as at_risk_count
                FROM {user} u
                JOIN {user_enrolments} ue ON u.id = ue.userid
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE u.deleted = 0 AND u.lastaccess < ? AND e.enrol IN ('auto', 'lti')";
        return $DB->count_records_sql($sql, array($two_weeks_ago));
    }

    /**
     * Get engagement score
     *
     * @return array
     */
    private function get_engagement_score() {
        global $DB;
        $weekago = time() - (7 * 24 * 60 * 60);
        $sql = "SELECT 
                    l.userid,
                    COUNT(*) as engagement_score
                FROM {logstore_standard_log} l
                JOIN {user_enrolments} ue ON l.userid = ue.userid
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE l.timecreated >= ? AND e.enrol IN ('auto', 'lti')
                AND l.action != 'login'
                GROUP BY l.userid
                ORDER BY engagement_score DESC
                LIMIT 10";
        return $DB->get_records_sql($sql, array($weekago));
    }

    /**
     * Get learning time heatmap
     *
     * @return array
     */
    private function get_learning_time_heatmap() {
        global $DB;
        $sql = "SELECT 
                    DAYOFWEEK(FROM_UNIXTIME(l.timecreated)) as day_of_week,
                    HOUR(FROM_UNIXTIME(l.timecreated)) as hour_of_day,
                    COUNT(*) as activity_count
                FROM {logstore_standard_log} l
                JOIN {user_enrolments} ue ON l.userid = ue.userid
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE e.enrol IN ('auto', 'lti')
                GROUP BY 
                    DAYOFWEEK(FROM_UNIXTIME(l.timecreated)),
                    HOUR(FROM_UNIXTIME(l.timecreated))
                ORDER BY day_of_week, hour_of_day";
        return $DB->get_records_sql($sql);
    }

    /**
     * Get quiz attempt/success rates
     *
     * @return array
     */
    private function get_quiz_attempts() {
        global $DB;
        $sql = "SELECT 
                    COUNT(*) as total_attempts,
                    SUM(CASE WHEN qa.sumgrades > 0 THEN 1 ELSE 0 END) as passed_attempts
                FROM {quiz_attempts} qa
                JOIN {quiz} q ON qa.quiz = q.id
                JOIN {user_enrolments} ue ON qa.userid = ue.userid
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE e.enrol IN ('auto', 'lti')";
        return $DB->get_record_sql($sql);
    }

    /**
     * Get H5P attempt/success rates
     *
     * @return array
     */
    private function get_h5p_attempts() {
        global $DB;
        // This assumes H5P tables exist in Moodle
        $sql = "SELECT 
                    COUNT(*) as total_attempts,
                    SUM(CASE WHEN h5p.status = 'completed' THEN 1 ELSE 0 END) as completed_attempts
                FROM {h5pactivity_attempts} h5p
                JOIN {user_enrolments} ue ON h5p.userid = ue.userid
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE e.enrol IN ('auto', 'lti')";
        return $DB->get_record_sql($sql);
    }

    /**
     * Get issued certificates count
     *
     * @return int
     */
    private function get_issued_certificates() {
        global $DB;
        $sql = "SELECT COUNT(*) as issued
                FROM {customcert_issues} ci
                JOIN {user_enrolments} ue ON ci.userid = ue.userid
                JOIN {enrol} e ON ue.enrolid = e.id
                WHERE e.enrol IN ('auto', 'lti')";
        return $DB->count_records_sql($sql);
    }
}