# Metrics for the dashboard
**Global filter (apply to every user-based metric):**  
role = student AND (enrol = autoenrol OR enrol = LTI)

- Total registered users  
  Source: `mdl_user` (count where deleted = 0)

- Total enrolments  
  Source: `mdl_user_enrolments` JOIN `mdl_enrol`  
  (count of active enrolments matching the filter)

- New enrolments over time  
  Count of new enrolments in a rolling 7-day window.  
  Source: `mdl_user_enrolments.timecreated`

- Most viewed activities/resources  
  Top activities/resources by view count (name + activity type).  
  Source: `mdl_logstore_standard_log` (filter component + action = viewed, group by contextinstanceid / cmid)

- Average time to completion (hrs)  
  Average duration between enrolment timestamp and course completion timestamp.  
  Source: `mdl_user_enrolments.timecreated` → `mdl_course_completions.timecompleted`

- Course completion rate  
  Percentage of filtered enrolled users who have a completion record.  
  Source: `mdl_course_completions` / total filtered enrolments

- Certification rate  
  Percentage of filtered enrolled users who received a certificate.  
  Source: customcert issue table (usually `mdl_customcert_issues`) / total filtered enrolments

- Grade distribution  
  Distribution of final grades across all courses.  
  Source: `mdl_grade_grades` (finalgrade where itemtype = course)

- Active users (DAU / WAU / MAU)  
  Unique users with ≥1 meaningful log event in the window (exclude pure login events).  
  Source: `mdl_logstore_standard_log`

- At-risk students  
  Users with no activity in the last 14 days.  
  Source: `mdl_user_lastaccess` (or latest log timestamp)

- Engagement score  
  Raw count of qualifying log events per user per 7-day window.  
  Source: `mdl_logstore_standard_log`

- Learning time heatmap  
  Learner activity bucketed by hour of day and weekday (estimated from log timestamps).  
  Source: `mdl_logstore_standard_log`

- Quiz attempt/success rates  
  Number of quiz attempts and success rate (passed / total attempts).  
  Source: `mdl_quiz_attempts` + related grade tables

- H5P (core) attempt/success rates  
  Number of H5P attempts and success rate.  
  Source: core H5P tables (typically `mdl_h5pactivity_attempts` or equivalent)

- Issued certificates  
  Total number of certificates issued.  
  Source: customcert issue table (`mdl_customcert_issues` or similar)
