# Here are the metrics that needs to be shown on the dashboard:
* Filter: role = `student` and enrol = `autoenrol`or `LTI`
- Total registered users -- source: `mdl_user`
- Total enrolments -- source: `mdl_user_enrolments`, `mdl_enrol`
- New enrolments over time -- count of new enrolments in the past 7 days rolling window, source: 
- Most viewed activities/resources -- name and activity type of the most viewed activity, source: 
- Average time to completion (hrs) —- the duration between enrolment timestamp and timestamp of course completion, source: 
- Course completion rate -- the percentage of the count of course completion over total enrolment, source: 'mdl_course_completions'
- Certification rate -- the number of issued course certificate, source: 
- Grade distribution - the distribution of the grades of all courses, source: mdl_grade_grades
- Active users (DAU / WAU / MAU): unique users with ≥1 meaningful log event in the window (exclude pure login), source: `mdl_logstore_standard_log`. 
- At-risk students -- users that has no activity in 14 days, source: `mdl_user_lastaccess`
- Engagement score —- raw qualifying log events per user per 7-day window, source: 
- Learning time heatmap -- learner learning time bucked by hour of day and weekday, source: `mdl_logstore_standard_log`
- Quiz attempt/success rates -- the number of attempts from moodle quiz and the success rates, source: `mdl_quiz_attempts`
- H5P (core) attempt/success rates -- the number of attempts from H5P core and the success rates, source: 
- Issued certificates -- the number of issued certificate, source: `mod_customcert`
