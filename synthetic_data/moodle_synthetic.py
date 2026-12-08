#!/usr/bin/env python3
"""Moodle 5.3 analytics fixture. Generate an editable plan, then transactionally load it.
See README.md. Only for a disposable, offline clone of an installed Moodle site.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import html
import json
import math
import os
from pathlib import Path
import random
import re
import sys
import tempfile
import time
from zoneinfo import ZoneInfo

DAY = 86400
VERSION = 1  # JSON plan format, unchanged from the 4.5 edition.
TARGET_MOODLE_BUILD = 2026100500
MIN_MARIADB = (11, 4, 0)
QUESTIONS = [
    ('AI-generated information should be checked against reliable sources.', 1),
    ('A confident AI response is always factually correct.', 0),
    ('Personal data should only be used with an appropriate legal basis.', 1),
    ('An AI tool eliminates the need for human oversight.', 0),
    ('Clear instructions can improve the relevance of AI outputs.', 1),
    ('Training data can introduce bias into AI systems.', 1),
    ('All AI-generated references are guaranteed to exist.', 0),
    ('AI outputs may require accessibility and quality review.', 1),
    ('Sensitive institutional data can always be uploaded to public tools.', 0),
    ('Documenting the use of AI can support transparency.', 1),
]
CATEGORIES = ['AI foundations', 'AI in teaching', 'Responsible AI and research']
COURSES = [
    'Introduction to artificial intelligence', 'Generative AI essentials',
    'Prompt design fundamentals', 'AI literacy for higher education',
    'AI-assisted lesson planning', 'Assessment and feedback with AI',
    'AI-supported accessibility', 'Teaching with language models',
    'Privacy and data protection', 'AI ethics and bias',
    'Research workflows with AI', 'Evaluating AI-generated information',
]
PAGES = ['Getting started', 'Concepts and examples', 'Practical applications', 'Summary and further reading']
ACTIVITIES = ('p0', 'p1', 'p2', 'p3', 'quiz', 'h5p', 'cert')
DEFAULTS = dict(users=6000, staff=30, courses=12, days=365, lti_share=.40,
                seed=20261208, namespace='synthetic_ai', timezone='Europe/Zurich',
                h5p_maxscore=10, certificate_probability=.78)
# Order is a dependency order. Every flush writes pending ancestors first.
TABLES = '''course_categories course context course_sections page quiz h5pactivity
customcert_templates customcert_pages customcert_elements customcert course_modules
files user enrol user_enrolments role_assignments grade_categories grade_items
question_categories question_bank_entries question question_answers question_truefalse
question_versions quiz_sections quiz_slots question_references course_completion_criteria
course_completion_aggr_methd question_usages question_attempts question_attempt_steps
question_attempt_step_data quiz_attempts h5pactivity_attempts h5pactivity_attempts_results
quiz_grades grade_grades course_modules_completion
course_completion_crit_compl course_completions user_lastaccess customcert_issues
logstore_standard_log'''.split()
# Context is also needed by category, course, modules and user; these cyclic
# staging relationships are explicitly flushed at each scaffold boundary.


def require(condition, message):
    if not condition:
        raise ValueError(message)


def atomic_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
            f.write('\n')
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def load_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def check_config(c):
    require(isinstance(c['users'], int) and 1 <= c['users'] <= 100000, 'users must be 1..100000')
    require(isinstance(c['staff'], int) and 0 <= c['staff'] < min(40, c['users']), 'staff must be <40 and <users')
    require(isinstance(c['courses'], int) and 1 <= c['courses'] <= 60, 'courses must be 1..60')
    require(isinstance(c['days'], int) and 60 <= c['days'] <= 1500, 'days must be 60..1500')
    require(.3 <= c['lti_share'] <= .5, 'lti_share must be between .30 and .50')
    require(0 <= c['certificate_probability'] <= 1, 'certificate_probability must be 0..1')
    require(isinstance(c['h5p_maxscore'], int) and 1 <= c['h5p_maxscore'] <= 1000, 'invalid H5P maxscore')
    require(re.fullmatch(r'[a-z][a-z0-9_]{2,30}', c['namespace']), 'namespace must be lowercase ASCII, 3..31 chars')
    ZoneInfo(c['timezone'])


def weighted_timestamp(r, lo, hi, tz):
    """Draw a timestamp with weekday, daytime and evening preferences (local time)."""
    if hi <= lo:
        return lo
    for _ in range(90):
        ts = r.randint(lo, hi)
        dt = datetime.fromtimestamp(ts, tz)
        hour = dt.hour + dt.minute / 60
        density = .025 + .70 * math.exp(-((hour - 11.5) / 3.8) ** 2) + .55 * math.exp(-((hour - 19.3) / 2.8) ** 2)
        if r.random() < min(1, density) * (1 if dt.weekday() < 5 else .46):
            return ts
    return r.randint(lo, hi)


def session_times(r, lo, hi, n, tz, occupied, recent):
    if hi - lo < 3000 or n <= 0:
        return []
    result = []
    for i in range(n):
        for _ in range(40):
            # Anchor a recent visit for active profiles; otherwise spread across the enrolment.
            start = weighted_timestamp(r, max(lo, hi - 7*DAY) if recent and i == 0 else lo, hi - 3000, tz)
            end = min(hi, start + r.randint(1100, 3000))
            if all(end + 120 <= a or start >= b + 120 for a,b in occupied):
                result.append((start,end))
                occupied.append((start,end))
                break
    return sorted(result)


def assessment_times(e):
    qa = [s['quiz'] for s in e['sessions'] if 'quiz' in s]
    ha = [s['h5p'] for s in e['sessions'] if 'h5p' in s]
    qpass = [a['end'] for a in qa if a['end'] and quiz_score(a) >= 60]
    hdone = [a['end'] for a in ha if a['completion']]
    return qa, ha, min(qpass) if qpass else None, min(hdone) if hdone else None


def quiz_score(a):
    return 100 * sum(x == correct for x, (_, correct) in zip(a['answers'], QUESTIONS)) / len(QUESTIONS)


def course_completed(e):
    _, _, q, h = assessment_times(e)
    return max(q,h) if q is not None and h is not None else None


def generate(c, now):
    check_config(c)
    r = random.Random(c['seed'])
    tz = ZoneInfo(c['timezone'])
    begin = now - c['days'] * DAY
    courses = []
    for i in range(c['courses']):
        courses.append(dict(id=i+1, category=(i//4)%len(CATEGORIES),
            name=COURSES[i%len(COURSES)] + (f' - cohort {i//len(COURSES)+1}' if i>=len(COURSES) else ''),
            created=begin-r.randint(2,25)*DAY, popularity=round(r.uniform(.45,1.8),3), difficulty=round(r.uniform(-.12,.12),3)))
    count_students = c['users']-c['staff']
    nlti=round(count_students*c['lti_share'])
    if count_students>=20: nlti=max(math.ceil(.30*count_students),min(math.floor(.50*count_students),nlti))
    methods = ['lti']*nlti + ['auto']*(count_students-nlti)
    r.shuffle(methods)
    users = []
    firstnames = 'Alex Kim Sam Robin Charlie Taylor Morgan Casey Jordan Avery Jamie Riley Mika Luca Noah Mia Emma Sofia Elena Lina Amir Leila'.split()
    surnames = 'Bauer Fischer Weber Wagner Schulz Hoffmann Koch Richter Klein Wolf Neumann Braun Keller Hartmann König Meyer Berger'.split()
    for i in range(c['users']):
        staff = i < c['staff']
        role = ('manager' if i < min(5,c['staff']//5) else 'editingteacher') if staff else 'student'
        method = 'manual' if staff else methods[i-c['staff']]
        if staff:
            created = begin+r.randint(0,7)*DAY
            profile = 'staff'
        else:
            # Mixture of registration waves and a steady stream.
            age = r.choice([r.betavariate(1.05,1.45), min(1,max(0,r.gauss(.70,.055))), min(1,max(0,r.gauss(.24,.065)))])
            created = weighted_timestamp(r, max(begin, now-int(age*c['days']*DAY)-DAY), min(now-1,now-int(age*c['days']*DAY)+DAY), tz)
            profile = r.choices(['engaged','regular','sporadic','dormant','never'], [.32,.30,.17,.16,.05])[0]
        n = min(len(courses), r.choices([1,2,3,4], [46,34,15,5])[0] if not staff else r.randint(1,3))
        pool = courses[:]
        chosen = []
        for _ in range(n):
            course = r.choices(pool, [x['popularity'] for x in pool])[0]
            pool.remove(course)
            chosen.append(course)
        ability = r.betavariate(5.2,2.4)
        cutoff = now
        if profile == 'dormant':
            cutoff = now-r.randint(15,100)*DAY
        elif profile == 'sporadic':
            cutoff = now-r.randint(2,35)*DAY
        occupied = []
        enrolments = []
        for j,course in enumerate(chosen):
            earliest = max(created, course['created'])
            maxdelay = min(now-earliest, (5 if j == 0 else 45)*DAY)
            enrolled = earliest + r.randint(0,max(0,maxdelay))
            if not staff and profile == 'dormant' and cutoff > earliest:
                enrolled = min(enrolled, max(earliest, cutoff-3600))
            hi = max(enrolled, cutoff)
            counts = {'staff':(4,16), 'engaged':(8,19),'regular':(4,12),'sporadic':(1,5),'dormant':(1,7),'never':(0,0)}
            low,high=counts[profile]
            ns = r.randint(low,high)
            ns = min(ns, max(0,1+(hi-enrolled)//(DAY//2)))
            intervals = session_times(r,enrolled,hi,ns,tz,occupied,profile in ('engaged','regular','staff'))
            e = dict(course=course['id'], enrolled=enrolled, sessions=[], certificate=None)
            qn=hn=0
            qpassed=hdone=False
            for k,(start,end) in enumerate(intervals):
                s = dict(start=start, end=end, views=[])
                nv = r.choices([1,2,3,4,5], [12,26,34,21,7])[0]
                views = sorted(r.sample(range(start+20,start+min(600,(end-start)//2)),nv))
                for t in views:
                    p=r.choices(['p0','p1','p2','p3','quiz','h5p'],[27,24,18,12,10,9])[0]
                    s['views'].append([p,t])
                # Assessments are preceded by a module view, then a short work interval.
                if not staff and k>=1 and profile != 'never':
                    pq = {'engaged':.62,'regular':.40,'sporadic':.16,'dormant':.18}[profile]
                    # At most 3 quiz attempts and 2 H5P attempts; no attempt after an unfinished quiz.
                    if qn<3 and (not qpassed or r.random()<.05) and r.random()<pq:
                        qn+=1
                        astart=start+650
                        afinish=end-60
                        prob=max(.08,min(.96,ability-course['difficulty']+.065*(qn-1)))
                        answers=[correct if r.random()<prob else 1-correct for _,correct in QUESTIONS]
                        a=dict(start=astart,end=afinish,answers=answers)
                        # A small minority leave their last, recent, first quiz in progress.
                        if k==len(intervals)-1 and not qpassed and start>=now-7*DAY and r.random()<.045:
                            a['end']=None
                            a['answers']=[]
                        s['quiz']=a
                        s['views'].append(['quiz',astart-10])
                        qpassed=qpassed or bool(a['end'] and quiz_score(a)>=60)
                    elif hn<2 and (not hdone or r.random()<.12) and r.random()<min(.92,pq+.30):
                        hn+=1
                        astart=start+650
                        afinish=end-60
                        maximum=c['h5p_maxscore']
                        prob=max(.05,min(.98,ability+.08*(hn-1)))
                        complete=int(r.random()<(.91 if profile in ('engaged','regular') else .73))
                        raw=maximum if complete and r.random()<(.18+.40*prob) else min(maximum-1,round(maximum*max(0,min(1,r.gauss(prob,.15)))))
                        if not complete:
                            raw=min(raw,max(0,maximum//2))
                        s['h5p']=dict(start=astart,end=afinish,raw=raw,completion=complete)
                        s['views'].append(['h5p',astart-10])
                        hdone=hdone or bool(complete)
                # A final page interaction supplies an observable end-of-session timestamp.
                s['views'].append([r.choice(['p1','p2','p3']),end])
                s['views'].sort(key=lambda v:v[1])
                e['sessions'].append(s)
            completed=course_completed(e)
            if completed is not None and r.random()<c['certificate_probability']:
                possible=[s for s in e['sessions'] if s['end']>=completed+15]
                if possible:
                    s=r.choice(possible[:min(3,len(possible))])
                    e['certificate']=max(s['start']+5,completed+15,s['end']-15)
                    s['views'].append(['cert',e['certificate']])
                    s['views'].sort(key=lambda v:v[1])
            enrolments.append(e)
        users.append(dict(id=i+1,firstname=r.choice(firstnames),lastname=r.choice(surnames),
            role=role,method=method,created=created,profile=profile,enrolments=enrolments))
    # Keep both the user split and enrolment split in range, even at 30/50% edges.
    students=[u for u in users if u['role']=='student']
    total=sum(len(u['enrolments']) for u in students)
    if total>=100:
        lti=sum(len(u['enrolments']) for u in students if u['method']=='lti')
        low,high=math.ceil(.30*total),math.floor(.50*total)
        while lti<low or lti>high:
            sign=1 if lti<low else -1
            a=max((u for u in students if u['method']=='auto'),key=lambda u:sign*len(u['enrolments']))
            b=min((u for u in students if u['method']=='lti'),key=lambda u:sign*len(u['enrolments']))
            delta=len(a['enrolments'])-len(b['enrolments'])
            require(sign*delta>0,'cannot satisfy both enrolment and user method proportions')
            a['method'],b['method']='lti','auto'; lti+=delta
    plan=dict(version=VERSION,config=c,as_of=now,categories=CATEGORIES,courses=courses,users=users)
    validate(plan)
    return plan


def validate(p):
    require(p['version']==VERSION, 'unsupported plan version')
    c=p['config']; check_config(c); now=p['as_of']
    require(isinstance(now,int) and 946684800 <= now <= int(time.time())+5,'invalid/future as_of')
    courses={x['id']:x for x in p['courses']}
    require(len(courses)==len(p['courses'])==c['courses'],'duplicate/wrong course count')
    require(len(p['categories'])>0 and all(isinstance(s,str) and 1<=len(s)<=120 for s in p['categories']),'invalid categories')
    for x in courses.values():
        require(isinstance(x['id'],int) and x['id']>0 and isinstance(x['category'],int) and 0<=x['category']<len(p['categories']) and isinstance(x['created'],int) and 946684800<=x['created']<=now and isinstance(x['name'],str) and 0<len(x['name'])<=180,'bad course')
    seen=set(); staff=0; methods=Counter(); enrol_methods=Counter()
    require(len(p['users'])==c['users'],'wrong user count')
    for u in p['users']:
        require(isinstance(u['id'],int) and u['id']>0 and u['id'] not in seen,'duplicate/bad user id'); seen.add(u['id'])
        require(all(isinstance(u[k],str) and 0<len(u[k])<=90 for k in ('firstname','lastname')),'invalid user name')
        require(isinstance(u['created'],int) and 946684800<=u['created']<=now,'bad user creation time')
        require(u['role'] in ('student','editingteacher','manager'),'bad role')
        isstaff=u['role']!='student'; staff+=isstaff
        require(u['method'] in (('manual',) if isstaff else ('lti','auto')),'enrol method conflicts with role')
        if not isstaff:
            methods[u['method']]+=1
            enrol_methods[u['method']]+=len(u['enrolments'])
        ec=set(); occupied=[]
        require(len(u['enrolments'])>0,'every user needs an enrolment')
        for e in u['enrolments']:
            cid=e['course']; require(cid in courses and cid not in ec,'duplicate/unknown course enrolment'); ec.add(cid)
            require(isinstance(e['enrolled'],int) and max(u['created'],courses[cid]['created'])<=e['enrolled']<=now,'invalid enrolment date')
            qn=hn=0; unfinished=False; prev=e['enrolled']
            certviews=[]
            for s in e['sessions']:
                a,b=s['start'],s['end']; require(isinstance(a,int) and isinstance(b,int) and prev<=a<b<=now,'invalid session interval/order'); prev=b
                occupied.append((a,b))
                for key,t in s['views']:
                    require(key in ACTIVITIES and isinstance(t,int) and a<=t<=b,'invalid view')
                    if key=='cert': certviews.append(t)
                require(not(isstaff and ('quiz' in s or 'h5p' in s or certviews)), 'staff cannot have learning attempts/certificates')
                require(not ('quiz' in s and 'h5p' in s),'one assessment per session')
                if 'quiz' in s:
                    q=s['quiz']; qn+=1
                    require(qn<=3 and not unfinished and isinstance(q['start'],int) and a<=q['start']<b,'invalid quiz start/count')
                    if q['end'] is None:
                        require(q['answers']==[] and q['start']>=now-7*DAY,'unfinished quiz must be recent and have no submitted answers'); unfinished=True
                    else:
                        require(isinstance(q['end'],int) and q['start']<q['end']<=b and len(q['answers'])==len(QUESTIONS) and all(type(v)==int and v in (0,1) for v in q['answers']),'invalid quiz submission')
                if 'h5p' in s:
                    h=s['h5p']; hn+=1
                    require(hn<=2 and isinstance(h['start'],int) and isinstance(h['end'],int) and a<=h['start']<h['end']<=b,'bad H5P interval/count')
                    require(type(h['raw'])==int and 0<=h['raw']<=c['h5p_maxscore'] and type(h['completion'])==int and h['completion'] in (0,1),'bad H5P score/status')
                    require(h['completion'] or h['raw']<c['h5p_maxscore'],'incomplete H5P cannot be fully successful')
            completed=course_completed(e)
            if e['certificate'] is not None:
                require(not isstaff and completed is not None and completed<e['certificate']<=now and e['certificate'] in certviews,'certificate without completion or view')
            require(not certviews or (e['certificate'] is not None and min(certviews)>=completed),'certificate view without completion/issue')
        occupied.sort()
        require(all(x[1]<=y[0] for x,y in zip(occupied,occupied[1:])),'overlapping sessions across courses')
    require(staff==c['staff'] and staff<40,'wrong staff count')
    # Exact ratios cannot be imposed on very small smoke-test samples.
    if sum(methods.values())>=20:
        require(.30<=methods['lti']/sum(methods.values())<=.50,'student LTI ratio outside 30-50%')
    if sum(enrol_methods.values())>=100:
        require(.30<=enrol_methods['lti']/sum(enrol_methods.values())<=.50,'student enrolment LTI ratio outside 30-50%')


def metrics(p):
    now=p['as_of']; methods=Counter(); enrol_methods=Counter(); profiles=Counter(); days=set(); weeks=set(); months=set()
    grades=Counter(); course_enrol=Counter(); course_complete=Counter(); views=Counter(); hours=Counter(); heat_seconds=Counter(); enrol_months=Counter(); engagement_bands=Counter()
    students=enrols=staff_enrol=complete=certs=qtotal=qfinished=qpass=htotal=hsuccess=hcomplete=inactive=never=at_risk=sessions=0
    completion_days=[]; last_activity=[]; observed_seconds=0; tz=ZoneInfo(p['config']['timezone'])
    for u in p['users']:
        if u['role']!='student':
            staff_enrol+=len(u['enrolments']); continue
        students+=1; profiles[u['profile']]+=1; methods[u['method']]+=1
        latest=0; unfinished_old=False; student_sessions=0; student_minutes=0; student_attempts=0; student_completed=0
        for e in u['enrolments']:
            enrols+=1; enrol_methods[u['method']]+=1; course_enrol[e['course']]+=1
            enrol_months[datetime.fromtimestamp(e['enrolled'],tz).strftime('%Y-%m')]+=1
            qa,ha,_,_=assessment_times(e); ct=course_completed(e)
            if ct:
                complete+=1; student_completed+=1; course_complete[e['course']]+=1; completion_days.append((ct-e['enrolled'])/DAY)
            if e['certificate']: certs+=1
            student_attempts+=len(qa)+len(ha)
            qtotal+=len(qa); qfinished+=sum(a['end'] is not None for a in qa); qpass+=sum(a['end'] is not None and quiz_score(a)>=60 for a in qa)
            htotal+=len(ha); hcomplete+=sum(a['completion'] for a in ha); hsuccess+=sum(a['completion'] and a['raw']==p['config']['h5p_maxscore'] for a in ha)
            qs=[quiz_score(a) for a in qa if a['end']]; hs=[100*round(a['raw']/p['config']['h5p_maxscore'],5) for a in ha if a['completion']]
            if qs or hs:
                g=sum(([max(qs)] if qs else [])+([max(hs)] if hs else []))/((1 if qs else 0)+(1 if hs else 0))
                band=min(9,int(g//10)); grades[f'{band*10:02d}-{100 if band==9 else band*10+9:02d}']+=1
            last=max((s['end'] for s in e['sessions']),default=0)
            latest=max(latest,last)
            if not ct and e['enrolled']<=now-14*DAY and last<now-14*DAY: unfinished_old=True
            for s in e['sessions']:
                sessions+=1; observed_seconds+=s['end']-s['start']; student_sessions+=1; student_minutes+=(s['end']-s['start'])/60
                cursor=s['start']
                while cursor<s['end']:
                    stop=min(s['end'],(cursor//3600+1)*3600)
                    dt=datetime.fromtimestamp(cursor,tz); heat_seconds[f'{dt.weekday()}:{dt.hour:02d}']+=stop-cursor
                    cursor=stop
                for k,t in s['views']:
                    views[k]+=1; dt=datetime.fromtimestamp(t,tz); hours[f'{dt.weekday()}:{dt.hour:02d}']+=1
                    if t>=now-DAY: days.add(u['id'])
                    if t>=now-7*DAY: weeks.add(u['id'])
                    if t>=now-30*DAY: months.add(u['id'])
        if latest==0: never+=1
        elif latest<now-14*DAY: inactive+=1
        if unfinished_old: at_risk+=1
        last_activity.append(latest)
        # Illustrative 0..100 proxy, not Moodle's built-in engagement model.
        engagement=min(100, 2*student_sessions + .03*student_minutes + 3*student_attempts + 10*student_completed + (10 if latest>=now-7*DAY else 0))
        band=min(9,int(engagement//10)); engagement_bands[f'{band*10:02d}-{100 if band==9 else band*10+9:02d}']+=1
    return dict(as_of_utc=datetime.fromtimestamp(now,timezone.utc).isoformat(),registered_users=len(p['users']),students=students,staff=len(p['users'])-students,
        student_enrolments=enrols,manual_staff_enrolments=staff_enrol,total_enrolments=enrols+staff_enrol,
        student_methods=dict(methods),student_enrolment_methods=dict(enrol_methods),profiles=dict(profiles),completed=complete,completion_rate=round(complete/max(1,enrols),4),
        average_days_to_completion=round(sum(completion_days)/max(1,len(completion_days)),2),certificates=certs,
        certificate_rate_all_enrolments=round(certs/max(1,enrols),4),certificate_rate_completed=round(certs/max(1,complete),4),
        DAU_rolling_24h=len(days),WAU_rolling_7d=len(weeks),MAU_rolling_30d=len(months),
        inactive_over_14d_excluding_never=inactive,never_active=never,at_risk_students=at_risk,
        quiz_attempts=qtotal,quiz_finished=qfinished,quiz_passes=qpass,quiz_pass_rate_finished=round(qpass/max(1,qfinished),4),
        h5p_attempts=htotal,h5p_completed=hcomplete,h5p_successes=hsuccess,h5p_success_rate=round(hsuccess/max(1,htotal),4),
        observed_student_sessions=sessions,observed_student_hours=round(observed_seconds/3600,1),
        grade_bands=dict(sorted(grades.items())),views=dict(views),enrolments_by_month=dict(sorted(enrol_months.items())),
        course_completion_rates={str(k):round(course_complete[k]/v,4) for k,v in course_enrol.items()},
        heatmap_view_counts_weekday_hour=dict(sorted(hours.items())),
        heatmap_observed_minutes_weekday_hour={k:round(v/60,1) for k,v in sorted(heat_seconds.items())},
        engagement_score_bands=dict(sorted(engagement_bands.items())))


class Writer:
    """Schema-aware batched inserts. No DDL, no disabled FK checks, no intermediate commit."""
    def __init__(self, conn, prefix, batch):
        self.conn=conn; self.prefix=prefix; self.batch=batch
        self.meta={}; self.nextid={}; self.firstid={}; self.count=Counter(); self.buffers=defaultdict(list)
        self.checked_shapes=set()
        rows=self.query('SELECT TABLE_NAME, ENGINE, AUTO_INCREMENT FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()')
        found={x['TABLE_NAME']:x for x in rows}
        cols=self.query('SELECT TABLE_NAME,COLUMN_NAME,IS_NULLABLE,COLUMN_DEFAULT,EXTRA FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() ORDER BY ORDINAL_POSITION')
        for t in TABLES+['modules','role','config','config_plugins']:
            full=prefix+t
            require(full in found,f'Missing Moodle table: {full}')
            require(found[full]['ENGINE']=='InnoDB',f'{full} must use InnoDB')
            self.meta[t]={x['COLUMN_NAME']:x for x in cols if x['TABLE_NAME']==full}
            if t in TABLES:
                require('auto_increment' in self.meta[t]['id']['EXTRA'],f'{full}.id is not AUTO_INCREMENT')
                maximum=self.one(f'SELECT COALESCE(MAX(id),0) AS m FROM {self.t(t)}')['m']
                self.nextid[t]=self.firstid[t]=max(int(maximum)+1,int(found[full]['AUTO_INCREMENT'] or 1))
        self.order={t:i for i,t in enumerate(TABLES)}

    def t(self,t):
        require(t in TABLES+['modules','role','config','config_plugins'],'unknown table')
        return '`'+self.prefix+t+'`'

    def query(self,sql,args=()):
        with self.conn.cursor() as cur:
            cur.execute(sql,args)
            return cur.fetchall()

    def one(self,sql,args=()):
        rows=self.query(sql,args); require(len(rows)==1,f'Expected one result; got {len(rows)} for {sql}')
        return rows[0]

    def exec(self,sql,args=()):
        with self.conn.cursor() as cur: cur.execute(sql,args)

    def reserve(self,t):
        n=self.nextid[t]; self.nextid[t]+=1; return n

    def put(self,t,**row):
        if 'id' not in row: row['id']=self.reserve(t)
        shape=(t,tuple(sorted(row)))
        if shape not in self.checked_shapes:
            unknown=set(row)-set(self.meta[t])
            missing={k for k,m in self.meta[t].items() if k not in row and m['IS_NULLABLE']=='NO' and m['COLUMN_DEFAULT'] is None and not any(s in m['EXTRA'] for s in ('auto_increment','GENERATED'))}
            require(not unknown and not missing,f'Schema mismatch {t}: unknown={sorted(unknown)}, required without default={sorted(missing)}')
            self.checked_shapes.add(shape)
        for k,v in row.items():
            require(v is not None or self.meta[t][k]['IS_NULLABLE']=='YES',f'{t}.{k} cannot be NULL')
        self.buffers[t].append(row); self.count[t]+=1
        if len(self.buffers[t])>=self.batch: self.flush(t)
        return row['id']

    def flush(self, through=None):
        end=self.order[through] if through else len(TABLES)-1
        for t in TABLES[:end+1]:
            rows=self.buffers[t]
            if not rows: continue
            shapes=defaultdict(list)
            for row in rows:
                keys=tuple(sorted(row)); shapes[keys].append(tuple(row[k] for k in keys))
            with self.conn.cursor() as cur:
                for keys, values in shapes.items():
                    sql=f'INSERT INTO {self.t(t)} ('+','.join('`'+k+'`' for k in keys)+') VALUES ('+','.join(['%s']*len(keys))+')'
                    for i in range(0,len(values),self.batch): cur.executemany(sql,values[i:i+self.batch])
            rows.clear()

    def verify_counts(self):
        self.flush()
        for t,n in self.count.items():
            actual=self.one(f'SELECT COUNT(*) AS n FROM {self.t(t)} WHERE id >= %s AND id < %s',(self.firstid[t],self.nextid[t]))['n']
            require(actual==n,f'{t}: expected {n}, found {actual}')


def clone_row(row,**overrides):
    return {**{k:v for k,v in row.items() if k!='id'},**overrides}


def php_serialize(x):
    # Moodle standard logstore supports PHP serialization and JSON.
    if x is None: return 'N;'
    if type(x)==bool: return f'b:{int(x)};'
    if type(x)==int: return f'i:{x};'
    if isinstance(x,str): return f's:{len(x.encode("utf-8"))}:"{x}";'
    if isinstance(x,dict): return f'a:{len(x)}:{{'+''.join(php_serialize(k)+php_serialize(v) for k,v in x.items())+'}'
    raise TypeError(type(x))


def check_moodle_version(value):
    # Stable 5.3 point builds share the 20261005 date prefix; plus builds
    # may have a fractional build number. Do not silently accept another branch.
    from decimal import Decimal, InvalidOperation
    try:
        build = Decimal(str(value))
        valid = build.is_finite() and TARGET_MOODLE_BUILD <= build < TARGET_MOODLE_BUILD + 100
    except InvalidOperation:
        valid = False
    require(valid, f'Expected Moodle 5.3.x schema; config.version={value}')
    return str(value)


def check_mariadb_version(value):
    # MariaDB can report a legacy 5.5.5- compatibility prefix.
    match = re.match(r'^(?:5\.5\.5-)?(\d+)\.(\d+)\.(\d+).*MariaDB', str(value), re.I)
    require(match is not None, f'Expected a MariaDB server; SELECT VERSION()={value}')
    require(tuple(map(int, match.groups())) >= MIN_MARIADB,
            f'Moodle 5.3 requires MariaDB 11.4.0 or later; found {value}')
    return str(value)


def preflight(w,args,p):
    conf={x['name']:x['value'] for x in w.query(f'SELECT name,value FROM {w.t("config")}')}
    version=check_moodle_version(conf.get('version','0'))
    dbversion=check_mariadb_version(w.one('SELECT VERSION() AS serverversion')['serverversion'])
    require(conf.get('enablecompletion')=='1','Enable completion tracking in Moodle site settings')
    enabled=set(conf.get('enrol_plugins_enabled','').split(','))
    require({'manual','lti',args.auto_method}<=enabled,f'Enable manual, lti and {args.auto_method}; currently {sorted(enabled)}')
    pluginversions={}
    for plugin in ('enrol_lti','enrol_'+args.auto_method,'mod_customcert','mod_h5pactivity','mod_quiz','qtype_truefalse'):
        values=w.query(f'SELECT value FROM {w.t("config_plugins")} WHERE plugin=%s AND name=%s',(plugin,'version'))
        require(len(values)==1 and bool(values[0]['value']),f'Installed plugin version missing: {plugin}')
        pluginversions[plugin]=str(values[0]['value'])
    roles={x['shortname']:x['id'] for x in w.query(f'SELECT id,shortname FROM {w.t("role")}')}
    require({'student','editingteacher','manager'}<=roles.keys(),'standard Moodle roles missing')
    modules={x['name']:x['id'] for x in w.query(f'SELECT id,name FROM {w.t("modules")} WHERE visible=1')}
    require({'page','quiz','h5pactivity','customcert'}<=modules.keys(),'page/quiz/core H5P/customcert must be enabled')
    system=w.one(f'SELECT id,path,depth FROM {w.t("context")} WHERE contextlevel=10 AND instanceid=0')
    require(system['path'] and system['depth']==1,'system context invalid')
    admin=int(conf['siteadmins'].split(',')[0]); hostid=int(conf['mnet_localhost_id'])
    w.one(f'SELECT id FROM {w.t("user")} WHERE id=%s AND deleted=0',(admin,))
    namespace=p['config']['namespace']
    require(w.one(f'SELECT COUNT(*) n FROM {w.t("user")} WHERE LEFT(username,%s)=%s',(len(namespace)+1,namespace+'_'))['n']==0,'namespace already exists in user table; choose a fresh namespace')
    require(w.one(f'SELECT COUNT(*) n FROM {w.t("course")} WHERE LEFT(shortname,%s)=%s',(len(namespace)+1,namespace+'-'))['n']==0,'namespace already exists in course table')
    # A real, local H5P file avoids creating an activity pointing at nonexistent Moodle content.
    hcm=w.one(f'SELECT * FROM {w.t("course_modules")} WHERE id=%s AND module=%s AND deletioninprogress=0',(args.h5p_source_cmid,modules['h5pactivity']))
    hsource=w.one(f'SELECT * FROM {w.t("h5pactivity")} WHERE id=%s AND course=%s',(hcm['instance'],hcm['course']))
    hctx=w.one(f'SELECT id FROM {w.t("context")} WHERE contextlevel=70 AND instanceid=%s',(hcm['id'],))
    package=w.query(f'SELECT * FROM {w.t("files")} WHERE contextid=%s AND component=%s AND filearea=%s AND itemid=0',(hctx['id'],'mod_h5pactivity','package'))
    actual=[f for f in package if f['filename']!='.']
    require(len(actual)==1 and actual[0]['filename'].lower().endswith('.h5p') and actual[0]['filepath']=='/' and not actual[0].get('referencefileid') and actual[0]['filesize']>0,'H5P source must have one local (not alias) .h5p package')
    require(not actual[0].get('status'), 'source H5P package file has nonzero status')
    require(int(hsource['enabletracking'])==1,'H5P source must have attempt tracking enabled')
    # If moodledata is accessible, verify the content-addressed file exists and matches its hash.
    if args.moodledata:
        digest=actual[0]['contenthash']; path=Path(args.moodledata)/'filedir'/digest[:2]/digest[2:4]/digest
        require(path.is_file(),'H5P content file missing from moodledata: '+str(path))
        h=hashlib.sha1()
        with path.open('rb') as f:
            for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
        require(h.hexdigest()==digest,'H5P file hash mismatch')
    ccm=w.one(f'SELECT * FROM {w.t("course_modules")} WHERE id=%s AND module=%s AND deletioninprogress=0',(args.cert_source_cmid,modules['customcert']))
    csource=w.one(f'SELECT * FROM {w.t("customcert")} WHERE id=%s AND course=%s',(ccm['instance'],ccm['course']))
    template=w.one(f'SELECT * FROM {w.t("customcert_templates")} WHERE id=%s',(csource['templateid'],))
    pages=w.query(f'SELECT * FROM {w.t("customcert_pages")} WHERE templateid=%s ORDER BY sequence,id',(template['id'],))
    require(pages,'certificate source has no pages')
    elements={}
    for page in pages:
        elements[page['id']]=w.query(f'SELECT * FROM {w.t("customcert_elements")} WHERE pageid=%s ORDER BY sequence,id',(page['id'],))
        require(all(x['element'] in {'text','studentname','coursename','code'} for x in elements[page['id']]),'Use a simple certificate source with text/studentname/coursename/code only (no image/file references)')
    require(any(elements.values()),'certificate source has no elements')
    jsonformat=w.query(f'SELECT value FROM {w.t("config_plugins")} WHERE plugin=%s AND name=%s',('logstore_standard','jsonformat'))
    return dict(roles=roles,modules=modules,system=system,admin=admin,hostid=hostid,package=package,
                hsource=hsource,csource=csource,template=template,pages=pages,elements=elements,
                jsonlogs=bool(jsonformat and jsonformat[0]['value']=='1'),
                moodle_version=version,mariadb_version=dbversion,plugin_versions=pluginversions)


def materialize(w,p,args,env):
    c=p['config']; ns=c['namespace']; now=p['as_of']; earliest=min(x['created'] for x in p['courses']);
    roles=env['roles']; modules=env['modules']; admin=env['admin']; system=env['system']
    # Explicit, correctly nested Moodle context paths.
    def context(level,instance,parent):
        i=w.reserve('context'); path=parent['path']+'/'+str(i); depth=parent['depth']+1
        w.put('context',id=i,contextlevel=level,instanceid=instance,path=path,depth=depth)
        return dict(id=i,path=path,depth=depth,level=level,instance=instance)
    catids={}; coursemap={}
    # Choose unused sortorder bands above existing courses/categories.
    maxsort=max(w.one(f'SELECT COALESCE(MAX(sortorder),0) m FROM {w.t(t)}')['m'] for t in ('course','course_categories'))
    base=(int(maxsort)//10000+1)*10000
    for k,name in enumerate(p['categories']):
        catid=w.reserve('course_categories'); coursecount=sum(x['category']==k for x in p['courses'])
        w.put('course_categories',id=catid,name=f'[SYNTHETIC {ns}] {name}',idnumber=f'{ns}-cat-{k}',description='',descriptionformat=1,parent=0,sortorder=base+k*10000,coursecount=coursecount,visible=1,visibleold=1,timemodified=earliest,depth=1,path='/'+str(catid))
        w.flush('course_categories'); catids[k]=(catid,context(40,catid,system)); w.flush('context')
    percat=Counter()
    def cm(course,sec,key,kind,instance,created,completion=0,gradeitem=None,passgrade=0,availability=None):
        mid=w.put('course_modules',course=course['id'],module=modules[kind],instance=instance,section=sec,idnumber=f'{ns}-{course["local"]}-{key}',added=created,visible=1,visibleold=1,visibleoncoursepage=1,completion=completion,completiongradeitemnumber=gradeitem,completionpassgrade=passgrade,completionview=0,availability=availability)
        w.flush('course_modules')
        ctx=context(70,mid,course['ctx']); w.flush('context')
        info=dict(id=instance,cmid=mid,ctx=ctx,kind=kind,key=key)
        course['acts'][key]=info
        return info
    for pc in p['courses']:
        k=pc['category']; catid,catctx=catids[k]; percat[k]+=1; created=pc['created']
        cid=w.put('course',category=catid,sortorder=base+k*10000+percat[k],fullname=f'[SYNTHETIC] {pc["name"]}',shortname=f'{ns}-{pc["id"]:03d}',idnumber=f'{ns}-course-{pc["id"]}',summary='Synthetic analytics course; no real learner data.',summaryformat=1,format='topics',startdate=created,enddate=0,newsitems=0,lang='',calendartype='',theme='',timecreated=created,timemodified=created,enablecompletion=1,cacherev=created,visible=1,visibleold=1)
        w.flush('course'); ctx=context(50,cid,catctx); w.flush('context')
        co=dict(id=cid,local=pc['id'],ctx=ctx,acts={},created=created); coursemap[pc['id']]=co
        w.put('course_sections',course=cid,section=0,name='Overview',summary='',summaryformat=1,sequence='',visible=1,timemodified=created)
        sec=w.put('course_sections',course=cid,section=1,name='Learning activities',summary='',summaryformat=1,sequence='',visible=1,timemodified=created); w.flush('course_sections')
        sequence=[]
        for idx,title in enumerate(PAGES):
            inst=w.put('page',course=cid,name=title,intro='',introformat=1,content=f'<p>Synthetic learning resource: {html.escape(pc["name"])}.</p>',contentformat=1,display=5,displayoptions=php_serialize({'printintro':0,'printlastmodified':0}),revision=1,timemodified=created)
            sequence.append(cm(co,sec,'p'+str(idx),'page',inst,created)['cmid'])
        qid=w.put('quiz',course=cid,name='Knowledge check',intro='Synthetic quiz',introformat=1,preferredbehaviour='deferredfeedback',attempts=3,grademethod=1,questionsperpage=0,sumgrades=len(QUESTIONS),grade=100,timecreated=created,timemodified=created,password='',subnet='',browsersecurity='-',reviewattempt=69904,reviewcorrectness=4368,reviewmaxmarks=4368,reviewmarks=4368,duedate=0)
        q=cm(co,sec,'quiz','quiz',qid,created,2,0,1); sequence.append(q['cmid'])
        hsource=env['hsource']; hid=w.put('h5pactivity',**clone_row(hsource,course=cid,name='Interactive practice',intro='Synthetic practice activity',introformat=1,timecreated=created,timemodified=created,grade=100,enabletracking=1,grademethod=1))
        h=cm(co,sec,'h5p','h5pactivity',hid,created,2,0); sequence.append(h['cmid'])
        for f in env['package']:
            newpath=f'/{h["ctx"]["id"]}/{f["component"]}/{f["filearea"]}/{f["itemid"]}{f["filepath"]}{f["filename"]}'
            w.put('files',**clone_row(f,contextid=h['ctx']['id'],pathnamehash=hashlib.sha1(newpath.encode()).hexdigest(),userid=admin,timecreated=created,timemodified=created))
        # Template initially in course context; move to module context once CM exists.
        tid=w.put('customcert_templates',**clone_row(env['template'],name=f'{ns} certificate {pc["id"]}',contextid=ctx['id'],timecreated=created,timemodified=created))
        for pg in env['pages']:
            pid=w.put('customcert_pages',**clone_row(pg,templateid=tid,timecreated=created,timemodified=created))
            for el in env['elements'][pg['id']]:
                w.put('customcert_elements',**clone_row(el,pageid=pid,timecreated=created,timemodified=created))
        certrow=clone_row(env['csource'],course=cid,templateid=tid,name='Course certificate',intro='Synthetic certificate',introformat=1,requiredtime=0,emailstudents=0,emailteachers=0,emailothers='',verifyany=0,timecreated=created,timemodified=created)
        for flag in ('issueautomatically','completionemailed','notifystudents','usecustomfilename'):
            if flag in certrow: certrow[flag]=0
        certid=w.put('customcert',**certrow)
        availability=json.dumps({'op':'&','c':[{'type':'completion','cm':q['cmid'],'e':2},{'type':'completion','cm':h['cmid'],'e':1}],'showc':[True,True]},separators=(',',':'))
        cert=cm(co,sec,'cert','customcert',certid,created,availability=availability); sequence.append(cert['cmid'])
        w.exec(f'UPDATE {w.t("customcert_templates")} SET contextid=%s WHERE id=%s',(cert['ctx']['id'],tid))
        w.exec(f'UPDATE {w.t("course_sections")} SET sequence=%s WHERE id=%s',(','.join(map(str,sequence)),sec))
        # Use the standard installed module registry rather than inventing module IDs.
        # Moodle gradebook mean aggregation: two equally weighted 0..100 items.
        gc=w.reserve('grade_categories')
        w.put('grade_categories',id=gc,courseid=cid,parent=None,depth=1,path='/'+str(gc),fullname='?',aggregation=0,aggregateonlygraded=1,timecreated=created,timemodified=created)
        co['gradeitems']={}
        for sort,key in enumerate(('course','quiz','h5p'),1):
            common=dict(courseid=cid,categoryid=None if key=='course' else gc,itemname=None if key=='course' else ('Knowledge check' if key=='quiz' else 'Interactive practice'),itemtype='course' if key=='course' else 'mod',itemmodule=None if key=='course' else key,iteminstance=gc if key=='course' else co['acts'][key]['id'],itemnumber=None if key=='course' else 0,gradetype=1,grademax=100,grademin=0,gradepass=60 if key=='quiz' else 0,sortorder=sort,aggregationcoef2=0 if key=='course' else .5,idnumber=None if key=='course' else f'{ns}-{co["local"]}-{key}',needsupdate=0,timecreated=created,timemodified=created)
            co['gradeitems'][key]=w.put('grade_items',**common)
        # Moodle 5.3: private, versioned quiz question bank in the quiz module context.
        # Shared question banks would need a separate mod_qbank instance.
        root=w.put('question_categories',name='Top',contextid=q['ctx']['id'],info='',infoformat=1,stamp=f'{ns}-{cid}-top',parent=0,sortorder=0)
        bank=w.put('question_categories',name='Synthetic questions',contextid=q['ctx']['id'],info='',infoformat=1,stamp=f'{ns}-{cid}-bank',parent=root,sortorder=999)
        w.put('quiz_sections',quizid=qid,firstslot=1,heading='',shufflequestions=0)
        co['questions']=[]
        for slot,(text,correct) in enumerate(QUESTIONS,1):
            be=w.put('question_bank_entries',questioncategoryid=bank,idnumber=f'Q{slot}',ownerid=admin)
            question=w.put('question',name=f'Question {slot}',questiontext=text,questiontextformat=0,generalfeedback='',generalfeedbackformat=0,defaultmark=1,penalty=1,qtype='truefalse',length=1,stamp=f'{ns}-{cid}-q{slot}',timecreated=created,timemodified=created,createdby=admin,modifiedby=admin)
            ans={}
            for v,label in [(1,'True'),(0,'False')]:
                ans[v]=w.put('question_answers',question=question,answer=label,answerformat=0,fraction=int(v==correct),feedback='',feedbackformat=0)
            w.put('question_truefalse',question=question,trueanswer=ans[1],falseanswer=ans[0])
            w.put('question_versions',questionbankentryid=be,version=1,questionid=question,status='ready')
            sl=w.put('quiz_slots',quizid=qid,slot=slot,page=1,maxmark=1)
            w.put('question_references',usingcontextid=q['ctx']['id'],component='mod_quiz',questionarea='slot',itemid=sl,questionbankentryid=be,version=1)
            co['questions'].append(question)
        co['criteria']={}
        for key in ('quiz','h5p'):
            co['criteria'][key]=w.put('course_completion_criteria',course=cid,criteriatype=4,module=key,moduleinstance=co['acts'][key]['cmid'])
        w.put('course_completion_aggr_methd',course=cid,criteriatype=4,method=1)
        w.put('course_completion_aggr_methd',course=cid,criteriatype=None,method=1)
        co['enrols']={}
        for idx,method in enumerate(('manual','lti','auto')):
            actual=args.auto_method if method=='auto' else method
            co['enrols'][method]=w.put('enrol',enrol=actual,status=0,courseid=cid,sortorder=idx,name=f'Synthetic {actual}',enrolstartdate=0,enrolenddate=0,enrolperiod=0,roleid=roles['student'] if method!='manual' else roles['editingteacher'],timecreated=created,timemodified=created)
        w.flush()
    # Users and user contexts. All are deliberately non-authenticating synthetic accounts.
    usermap={}
    for u in p['users']:
        sessions=sorted([s for e in u['enrolments'] for s in e['sessions']],key=lambda s:s['start'])
        first=sessions[0]['start'] if sessions else 0; last=max((s['end'] for s in sessions),default=0)
        username=f'{ns}_{u["id"]:06d}'
        uid=w.put('user',auth='nologin',confirmed=1,deleted=0,suspended=0,mnethostid=env['hostid'],username=username,password='not cached',idnumber=username,firstname=u['firstname'],lastname=u['lastname'],email=username+'@example.invalid',city='Synthetic',country='DE',lang='en',phone1='',phone2='',institution='',department='',address='',theme='',secret='',emailstop=1,timezone=c['timezone'],firstaccess=first,lastaccess=last,lastlogin=sessions[-2]['start'] if len(sessions)>1 else 0,currentlogin=sessions[-1]['start'] if sessions else 0,lastip='192.0.2.1' if sessions else '',timecreated=u['created'],timemodified=u['created'],maildisplay=0,description='Synthetic test user')
        # User context only after user insert; flush in chunks below to preserve ordering.
        usermap[u['id']]=uid
    w.flush('user')
    for u in p['users']: context(30,usermap[u['id']],system)
    w.flush('context')
    for u in p['users']:
        uid=usermap[u['id']]
        for e in u['enrolments']:
            co=coursemap[e['course']]; method=u['method']; eid=co['enrols'][method]; enrolled=e['enrolled']
            w.put('user_enrolments',status=0,enrolid=eid,userid=uid,timestart=enrolled,timeend=0,modifierid=admin,timecreated=enrolled,timemodified=enrolled)
            component='' if method=='manual' else 'enrol_'+('lti' if method=='lti' else args.auto_method)
            w.put('role_assignments',roleid=roles[u['role']],contextid=co['ctx']['id'],userid=uid,component=component,itemid=0 if method=='manual' else eid,timemodified=enrolled,modifierid=admin)
    w.flush()
    # Log event fields correspond to Moodle's actual event classes. 'other' uses site format.
    def log(uid,co,ctx,event,stamp,table=None,obj=None,crud='r',related=None,other=None,level=2):
        comp,name=event.split(':'); action=name.rsplit('_',1)[-1]; target=name.rsplit('_',1)[0]
        namespace='core' if comp=='core' else comp
        other=other or {}
        encoded=json.dumps(other,separators=(',',':')) if env['jsonlogs'] else php_serialize(other)
        w.put('logstore_standard_log',eventname='\\'+namespace+'\\event\\'+name,component=comp,action=action,target=target,objecttable=table,objectid=obj,crud=crud,edulevel=level,contextid=ctx['id'],contextlevel=ctx['level'],contextinstanceid=ctx['instance'],userid=uid,courseid=co['id'],relateduserid=related,anonymous=0,other=encoded,timecreated=stamp,origin='web',ip=f'192.0.2.{1+uid%253}',realuserid=None)
    def view(uid,co,key,t):
        a=co['acts'][key]; log(uid,co,a['ctx'],'mod_'+a['kind']+':course_module_viewed',t,a['kind'],a['id'])
    def grade(uid,co,key,value,t,aggweight=None):
        mx=100
        vals=dict(itemid=co['gradeitems'][key],userid=uid,rawgrade=None if key=='course' else value,rawgrademax=mx,rawgrademin=0,finalgrade=value,usermodified=admin,timecreated=t,timemodified=t)
        if aggweight is not None:
            vals.update(aggregationstatus='used',aggregationweight=aggweight)
        w.put('grade_grades',**vals)
    def completion_module(uid,co,key,state,t):
        w.put('course_modules_completion',coursemoduleid=co['acts'][key]['cmid'],userid=uid,completionstate=state,overrideby=None,timemodified=t)
    def qattempt(uid,co,a,num):
        q=co['acts']['quiz']; started=a['start']; finished=a['end']; modified=finished or started
        usage=w.put('question_usages',contextid=q['ctx']['id'],component='mod_quiz',preferredbehaviour='deferredfeedback')
        for slot,(question,(text,correct)) in enumerate(zip(co['questions'],QUESTIONS),1):
            answer=a['answers'][slot-1] if finished else None
            aid=w.put('question_attempts',questionusageid=usage,slot=slot,behaviour='deferredfeedback',questionid=question,variant=1,maxmark=1,minfraction=0,maxfraction=1,flagged=0,questionsummary=text,rightanswer='True' if correct else 'False',responsesummary=None if answer is None else ('True' if answer else 'False'),timemodified=modified)
            w.put('question_attempt_steps',questionattemptid=aid,sequencenumber=0,state='todo',fraction=None,timecreated=started,userid=uid)
            if finished:
                answerat=started+(finished-started)*slot//(len(QUESTIONS)+1)
                step=w.put('question_attempt_steps',questionattemptid=aid,sequencenumber=1,state='complete',fraction=None,timecreated=answerat,userid=uid)
                w.put('question_attempt_step_data',attemptstepid=step,name='answer',value=str(answer))
                right=int(answer==correct)
                step=w.put('question_attempt_steps',questionattemptid=aid,sequencenumber=2,state='gradedright' if right else 'gradedwrong',fraction=right,timecreated=finished,userid=uid)
                w.put('question_attempt_step_data',attemptstepid=step,name='-finish',value='1')
        qaid=w.put('quiz_attempts',quiz=q['id'],userid=uid,attempt=num,uniqueid=usage,layout=','.join(map(str,range(1,len(QUESTIONS)+1)))+',0',currentpage=0,preview=0,state='finished' if finished else 'inprogress',timestart=started,timefinish=finished or 0,timemodified=modified,timecheckstate=None,sumgrades=quiz_score(a)*len(QUESTIONS)/100 if finished else None)
        log(uid,co,q['ctx'],'mod_quiz:attempt_started',started,'quiz_attempts',qaid,'c',uid,{'quizid':q['id']})
        if finished: log(uid,co,q['ctx'],'mod_quiz:attempt_submitted',finished,'quiz_attempts',qaid,'u',uid,{'quizid':q['id'],'submitterid':uid,'studentisonline':True})
    def hattempt(uid,co,a,num):
        h=co['acts']['h5p']; maximum=c['h5p_maxscore']; success=int(a['completion'] and a['raw']==maximum)
        hid=w.put('h5pactivity_attempts',h5pactivityid=h['id'],userid=uid,timecreated=a['start'],timemodified=a['end'],attempt=num,rawscore=a['raw'],maxscore=maximum,scaled=round(a['raw']/maximum,5),duration=a['end']-a['start'],completion=a['completion'],success=success)
        # Overall xAPI result, not fabricated per-question H5P interaction IDs.
        w.put('h5pactivity_attempts_results',attemptid=hid,subcontent=None,timecreated=a['end'],interactiontype=None,description='Synthetic overall practice result',correctpattern=None,response='',additionals=None,rawscore=a['raw'],maxscore=maximum,duration=a['end']-a['start'],completion=a['completion'],success=success)
    certificate_codes=set()
    for i,u in enumerate(p['users'],1):
        uid=usermap[u['id']]
        for e in u['enrolments']:
            co=coursemap[e['course']]; ss=e['sessions']; qa,ha,qpass,hdone=assessment_times(e); ct=course_completed(e)
            qn=hn=0
            for s in ss:
                log(uid,co,co['ctx'],'core:course_viewed',s['start'],other={'coursesectionnumber':1})
                for key,t in s['views']: view(uid,co,key,t)
                if 'quiz' in s: qn+=1; qattempt(uid,co,s['quiz'],qn)
                if 'h5p' in s: hn+=1; hattempt(uid,co,s['h5p'],hn)
            if ss:
                w.put('user_lastaccess',userid=uid,courseid=co['id'],timeaccess=max(s['end'] for s in ss))
            if u['role']!='student': continue
            # Completion tracking: passing quiz plus completed H5P. Gradebook reflects best attempts.
            qs=[(quiz_score(a),a['end']) for a in qa if a['end']]
            hs=[(round(100*round(a['raw']/c['h5p_maxscore'],5),5),a['end']) for a in ha if a['completion']]
            scores=[]; times=[]
            if qs:
                best=max(v for v,t in qs); t=max(t for v,t in qs)
                w.put('quiz_grades',quiz=co['acts']['quiz']['id'],userid=uid,grade=best,timemodified=t)
                grade(uid,co,'quiz',best,t,.5 if hs else 1); scores.append(best); times.append(t)
                completion_module(uid,co,'quiz',2 if best>=60 else 3,qpass or t)
            if hs:
                best=max(v for v,t in hs); t=max(t for v,t in hs if v==best)
                grade(uid,co,'h5p',best,t,.5 if qs else 1); scores.append(best); times.append(t)
                completion_module(uid,co,'h5p',1,hdone)
            if scores: grade(uid,co,'course',round(sum(scores)/len(scores),5),max(times))
            for key,stamp in [('quiz',qpass),('h5p',hdone)]:
                if stamp: w.put('course_completion_crit_compl',userid=uid,course=co['id'],criteriaid=co['criteria'][key],timecompleted=stamp)
            ccid=w.put('course_completions',userid=uid,course=co['id'],timeenrolled=e['enrolled'],timestarted=ss[0]['start'] if ss else 0,timecompleted=ct,reaggregate=0)
            if ct:
                log(uid,co,co['ctx'],'core:course_completed',ct,'course_completions',ccid,'u',uid,{'relateduserid':uid})
            if e['certificate']:
                cert=co['acts']['cert']; code=hashlib.sha256(f'{ns}:{uid}:{cert["id"]}'.encode()).hexdigest()[:10]
                require(code not in certificate_codes and w.one(f'SELECT COUNT(*) n FROM {w.t("customcert_issues")} WHERE code=%s',(code,))['n']==0,'certificate code collision')
                certificate_codes.add(code)
                issue=dict(userid=uid,customcertid=cert['id'],code=code,emailed=0,timecreated=e['certificate'])
                # Recent Custom certificate 5.3 builds distinguish student email
                # state from the legacy emailed flag. No emails have been sent.
                if 'studentemailed' in w.meta['customcert_issues']:
                    issue['studentemailed']=0
                w.put('customcert_issues',**issue)
        if i%1000==0: print(f'  prepared {i}/{len(p["users"])} users',flush=True)
    w.verify_counts()
    # Verify both physical and Moodle's logical relationships for the new namespace.
    validate_db(w,p,coursemap,usermap)
    return dict(counts=dict(w.count),course_ids={str(k):v['id'] for k,v in coursemap.items()},user_id_min=min(usermap.values()),user_id_max=max(usermap.values()))


def validate_db(w,p,coursemap,usermap):
    umin,umax=min(usermap.values()),max(usermap.values())
    t=w.t; bounds=(umin,umax)
    expected=metrics(p)
    def number(sql,args=bounds): return int(w.one(sql,args)['n'])
    checks=[
        ('enrolments',f'SELECT COUNT(*) n FROM {t("user_enrolments")} ue WHERE ue.userid BETWEEN %s AND %s',expected['total_enrolments']),
        ('student completion rows',f'SELECT COUNT(*) n FROM {t("course_completions")} WHERE userid BETWEEN %s AND %s',expected['student_enrolments']),
        ('completed courses',f'SELECT COUNT(*) n FROM {t("course_completions")} WHERE userid BETWEEN %s AND %s AND timecompleted>0',expected['completed']),
        ('certificates',f'SELECT COUNT(*) n FROM {t("customcert_issues")} WHERE userid BETWEEN %s AND %s',expected['certificates']),
        ('quiz attempts',f'SELECT COUNT(*) n FROM {t("quiz_attempts")} WHERE userid BETWEEN %s AND %s',expected['quiz_attempts']),
        ('H5P attempts',f'SELECT COUNT(*) n FROM {t("h5pactivity_attempts")} WHERE userid BETWEEN %s AND %s',expected['h5p_attempts']),
        ('orphan user enrolments',f'SELECT COUNT(*) n FROM {t("user_enrolments")} ue LEFT JOIN {t("enrol")} e ON e.id=ue.enrolid LEFT JOIN {t("user")} u ON u.id=ue.userid LEFT JOIN {t("course")} c ON c.id=e.courseid WHERE ue.userid BETWEEN %s AND %s AND (e.id IS NULL OR u.id IS NULL OR c.id IS NULL)',0),
        ('missing quiz usage/questions',f'SELECT COUNT(*) n FROM {t("quiz_attempts")} a LEFT JOIN {t("question_usages")} qu ON qu.id=a.uniqueid WHERE a.userid BETWEEN %s AND %s AND (qu.id IS NULL OR (SELECT COUNT(*) FROM {t("question_attempts")} qa WHERE qa.questionusageid=qu.id)<>{len(QUESTIONS)})',0),
        ('orphan log context',f'SELECT COUNT(*) n FROM {t("logstore_standard_log")} l LEFT JOIN {t("context")} x ON x.id=l.contextid WHERE l.userid BETWEEN %s AND %s AND (x.id IS NULL OR x.contextlevel<>l.contextlevel OR x.instanceid<>l.contextinstanceid)',0),
        ('certificate before completion',f'SELECT COUNT(*) n FROM {t("customcert_issues")} i JOIN {t("customcert")} cc ON cc.id=i.customcertid LEFT JOIN {t("course_completions")} c ON c.course=cc.course AND c.userid=i.userid WHERE i.userid BETWEEN %s AND %s AND (c.timecompleted IS NULL OR c.timecompleted=0 OR i.timecreated<c.timecompleted)',0),
        ('user lastaccess differs from course lastaccess',f'SELECT COUNT(*) n FROM {t("user")} u LEFT JOIN (SELECT userid,MAX(timeaccess) lastaccess FROM {t("user_lastaccess")} WHERE userid BETWEEN %s AND %s GROUP BY userid) a ON a.userid=u.id WHERE u.id BETWEEN %s AND %s AND u.lastaccess<>COALESCE(a.lastaccess,0)',0),
    ]
    for label,sql,desired in checks:
        args=bounds*2 if label.startswith('user lastaccess') else bounds
        actual=number(sql,args); require(actual==desired,f'DB validation {label}: expected {desired}, got {actual}')
    require(number(f'SELECT COUNT(*) n FROM {t("logstore_standard_log")} WHERE userid BETWEEN %s AND %s AND timecreated>%s',bounds+(p['as_of'],))==0,'future log events')
    # Moodle XMLDB foreign relationships are often logical, not physical SQL constraints.
    links = {
        'course': [('category','course_categories')],
        'course_sections': [('course','course')],
        'course_modules': [('course','course'),('section','course_sections'),('module','modules')],
        'page': [('course','course')], 'quiz': [('course','course')],
        'h5pactivity': [('course','course')], 'customcert': [('course','course'),('templateid','customcert_templates')],
        'customcert_templates': [('contextid','context')], 'customcert_pages': [('templateid','customcert_templates')],
        'customcert_elements': [('pageid','customcert_pages')], 'files': [('contextid','context'),('userid','user')],
        'enrol': [('courseid','course'),('roleid','role')],
        'user_enrolments': [('userid','user'),('enrolid','enrol'),('modifierid','user')],
        'role_assignments': [('userid','user'),('contextid','context'),('roleid','role'),('modifierid','user')],
        'grade_categories': [('courseid','course')], 'grade_items': [('courseid','course'),('categoryid','grade_categories')],
        'question_categories': [('contextid','context')], 'question_bank_entries': [('questioncategoryid','question_categories'),('ownerid','user')],
        'question_versions': [('questionbankentryid','question_bank_entries'),('questionid','question')],
        'question_answers': [('question','question')], 'question_truefalse': [('question','question'),('trueanswer','question_answers'),('falseanswer','question_answers')],
        'quiz_slots': [('quizid','quiz')], 'quiz_sections': [('quizid','quiz')],
        'question_references': [('usingcontextid','context'),('itemid','quiz_slots'),('questionbankentryid','question_bank_entries')],
        'question_usages': [('contextid','context')], 'question_attempts': [('questionusageid','question_usages'),('questionid','question')],
        'question_attempt_steps': [('questionattemptid','question_attempts'),('userid','user')],
        'question_attempt_step_data': [('attemptstepid','question_attempt_steps')],
        'quiz_attempts': [('userid','user'),('quiz','quiz'),('uniqueid','question_usages')], 'quiz_grades': [('userid','user'),('quiz','quiz')],
        'h5pactivity_attempts': [('userid','user'),('h5pactivityid','h5pactivity')], 'h5pactivity_attempts_results': [('attemptid','h5pactivity_attempts')],
        'grade_grades': [('userid','user'),('itemid','grade_items')],
        'course_modules_completion': [('userid','user'),('coursemoduleid','course_modules')],
        'course_completion_criteria': [('course','course'),('moduleinstance','course_modules')],
        'course_completion_crit_compl': [('userid','user'),('course','course'),('criteriaid','course_completion_criteria')],
        'course_completions': [('userid','user'),('course','course')], 'user_lastaccess': [('userid','user'),('courseid','course')],
        'customcert_issues': [('userid','user'),('customcertid','customcert')],
        'logstore_standard_log': [('userid','user'),('courseid','course'),('contextid','context'),('relateduserid','user')],
    }
    for child, references in links.items():
        if not w.count[child]: continue
        for column,parent in references:
            bad=number(f'SELECT COUNT(*) n FROM {t(child)} c LEFT JOIN {t(parent)} p ON p.id=c.`{column}` WHERE c.id >= %s AND c.id < %s AND c.`{column}` IS NOT NULL AND p.id IS NULL', (w.firstid[child],w.nextid[child]))
            require(bad==0,f'Logical reference failure: {child}.{column} -> {parent}.id ({bad})')
    for level,parent in [(30,'user'),(40,'course_categories'),(50,'course'),(70,'course_modules')]:
        bad=number(f'SELECT COUNT(*) n FROM {t("context")} c LEFT JOIN {t(parent)} p ON p.id=c.instanceid WHERE c.id >= %s AND c.id < %s AND c.contextlevel=%s AND p.id IS NULL',(w.firstid['context'],w.nextid['context'],level))
        require(bad==0,f'Context level {level} has orphan instance')
    # Every generated question belongs to its own quiz's private question bank.
    bad=number(f'SELECT COUNT(*) n FROM {t("question_references")} r JOIN {t("question_bank_entries")} b ON b.id=r.questionbankentryid JOIN {t("question_categories")} qc ON qc.id=b.questioncategoryid JOIN {t("context")} x ON x.id=r.usingcontextid WHERE r.id >= %s AND r.id < %s AND (qc.contextid<>r.usingcontextid OR x.contextlevel<>70)',(w.firstid['question_references'],w.nextid['question_references']))
    require(bad==0,'question bank does not belong to quiz activity context')
    for kind in ('page','quiz','h5pactivity','customcert'):
        bad=number(f'SELECT COUNT(*) n FROM {t("course_modules")} cm JOIN {t("modules")} m ON m.id=cm.module LEFT JOIN {t(kind)} a ON a.id=cm.instance AND a.course=cm.course WHERE cm.id >= %s AND cm.id < %s AND m.name=%s AND a.id IS NULL',(w.firstid['course_modules'],w.nextid['course_modules'],kind))
        require(bad==0,f'Invalid {kind} module instance/course')



def apply(p,args):
    validate(p)
    require(args.staging,'Use --staging only for an offline disposable Moodle clone')
    require(re.fullmatch(r'[A-Za-z0-9_]{0,20}',args.prefix) is not None,'invalid prefix')
    require(re.fullmatch(r'[a-z][a-z0-9_]{0,30}',args.auto_method) and args.auto_method not in {'lti','manual'},'invalid auto method')
    require(10<=args.batch<=5000,'batch must be 10..5000')
    require(args.db and args.db_user,'provide --db and --db-user or MOODLE_DB_NAME and MOODLE_DB_USER')
    if args.commit:
        require(args.confirm_database==args.db,'--commit requires --confirm-database matching the database name')
        require(args.moodledata or args.accept_unverified_h5p_file,'commit requires --moodledata or --accept-unverified-h5p-file')
    try: import pymysql
    except ImportError as e: raise RuntimeError('Install dependency: python -m pip install PyMySQL') from e
    pw=os.environ.get('MOODLE_DB_PASSWORD')
    require(pw is not None,'Set MOODLE_DB_PASSWORD (empty string permitted for local socket auth)')
    opts=dict(host=args.host,port=args.port,user=args.db_user,password=pw,database=args.db,charset='utf8mb4',autocommit=False,cursorclass=pymysql.cursors.DictCursor,connect_timeout=15,read_timeout=600,write_timeout=600)
    if args.socket: opts['unix_socket']=args.socket
    if args.ssl_ca: opts.update(ssl_ca=args.ssl_ca,ssl_verify_cert=True,ssl_verify_identity=True)
    require(args.socket or args.host in ('localhost','127.0.0.1','::1') or args.ssl_ca,'remote DB requires --ssl-ca (verified TLS)')
    conn=pymysql.connect(**opts); lock='moodle-seed-'+hashlib.sha256((args.db+':'+args.prefix).encode()).hexdigest()[:40]
    locked=False
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT GET_LOCK(%s,0) acquired',(lock,)); locked=cur.fetchone()['acquired']==1
            require(locked,'another seeder holds the database lock')
            cur.execute("SET SESSION sql_mode='STRICT_ALL_TABLES,NO_ENGINE_SUBSTITUTION'")
            cur.execute('SET SESSION time_zone = \'+00:00\'')
            cur.execute('SET SESSION foreign_key_checks=1')
        conn.begin()
        w=Writer(conn,args.prefix,args.batch)
        env=preflight(w,args,p)
        report=materialize(w,p,args,env)
        report.update(namespace=p['config']['namespace'],database=args.db,prefix=args.prefix,committed=bool(args.commit),metrics=metrics(p),moodle_version=env['moodle_version'],mariadb_version=env['mariadb_version'],plugin_versions=env['plugin_versions'])
        if args.commit:
            conn.commit(); print('COMMITTED: all rows and validation checks succeeded.')
        else:
            conn.rollback(); print('ROLLED BACK: SQL rehearsal succeeded; no fixture rows retained.')
        if args.report: atomic_json(args.report,report)
        print(json.dumps(report,indent=2,ensure_ascii=False))
    except BaseException:
        conn.rollback(); raise
    finally:
        if locked:
            try:
                with conn.cursor() as cur: cur.execute('SELECT RELEASE_LOCK(%s)',(lock,))
            except Exception: pass
        conn.close()


def cli():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    g=sub.add_parser('generate',help='generate editable JSON without a database')
    g.add_argument('--config',help='JSON overrides for DEFAULTS'); g.add_argument('--out',default='moodle_plan.json'); g.add_argument('--summary',default='moodle_preview.json')
    g.add_argument('--as-of',help='ISO-8601 datetime including offset; default current time')
    for k,v in DEFAULTS.items():
        g.add_argument('--'+k.replace('_','-'),type=type(v),default=None)
    v=sub.add_parser('validate',help='validate an edited plan and print metrics'); v.add_argument('--plan',required=True)
    a=sub.add_parser('apply',help='insert transactionally; rollback unless --commit')
    a.add_argument('--plan',required=True); a.add_argument('--staging',action='store_true'); a.add_argument('--commit',action='store_true'); a.add_argument('--confirm-database')
    a.add_argument('--db',default=os.getenv('MOODLE_DB_NAME')); a.add_argument('--db-user',default=os.getenv('MOODLE_DB_USER')); a.add_argument('--host',default=os.getenv('MOODLE_DB_HOST','127.0.0.1')); a.add_argument('--port',type=int,default=int(os.getenv('MOODLE_DB_PORT','3306'))); a.add_argument('--socket'); a.add_argument('--ssl-ca')
    a.add_argument('--prefix',default='mdl_'); a.add_argument('--batch',type=int,default=750); a.add_argument('--auto-method',default='autoenrol'); a.add_argument('--h5p-source-cmid',type=int,required=True); a.add_argument('--cert-source-cmid',type=int,required=True); a.add_argument('--moodledata'); a.add_argument('--accept-unverified-h5p-file',action='store_true'); a.add_argument('--report',default='moodle_load_report.json')
    sub.add_parser('self-test',help='offline deterministic generator tests')
    args=parser.parse_args()
    if args.command=='generate':
        c=DEFAULTS.copy()
        if args.config:
            overrides=load_json(args.config); require(set(overrides)<=set(c),'unknown config keys: '+str(set(overrides)-set(c))); c.update(overrides)
        for k in c:
            if getattr(args,k) is not None: c[k]=getattr(args,k)
        if args.as_of:
            d=datetime.fromisoformat(args.as_of); require(d.tzinfo is not None,'--as-of requires a timezone offset'); now=int(d.timestamp())
        else: now=int(time.time())
        p=generate(c,now); atomic_json(args.out,p); summary=metrics(p); atomic_json(args.summary,summary)
        print(json.dumps(summary,indent=2,ensure_ascii=False)); print(f'Wrote {args.out} and {args.summary}')
    elif args.command=='validate':
        p=load_json(args.plan); validate(p); print(json.dumps(metrics(p),indent=2,ensure_ascii=False))
    elif args.command=='apply': apply(load_json(args.plan),args)
    else:
        c={**DEFAULTS,'users':120,'staff':6,'courses':5}; now=1767225600
        p=generate(c,now); require(p==generate(c,now),'not deterministic'); m=metrics(p)
        require(m['registered_users']==120 and m['staff']==6 and m['student_enrolments']>=114,'population check failed')
        require(m['DAU_rolling_24h']<=m['WAU_rolling_7d']<=m['MAU_rolling_30d'] and m['certificates']<=m['completed']<=m['student_enrolments'],'metric ordering failed')
        require(m['quiz_attempts']>=m['quiz_finished']>=m['quiz_passes'] and m['h5p_attempts']>=m['h5p_completed']>=m['h5p_successes'],'attempt metric ordering failed')
        p['users'][0]['method']='lti'
        try: validate(p)
        except ValueError: pass
        else: raise AssertionError('invalid staff method accepted')
        for version in ('2026100500','2026100502','2026100502.01'):
            check_moodle_version(version)
        for version in ('2024100700','2026042000','2027041900','NaN','bad'):
            try: check_moodle_version(version)
            except ValueError: pass
            else: raise AssertionError(f'Unsupported Moodle accepted: {version}')
        for version in ('11.4.0-MariaDB','11.8.3-MariaDB-ubu2404','5.5.5-11.4.5-MariaDB'):
            check_mariadb_version(version)
        for version in ('10.11.9-MariaDB','11.3.2-MariaDB','8.4.0','invalid'):
            try: check_mariadb_version(version)
            except ValueError: pass
            else: raise AssertionError(f'Unsupported MariaDB accepted: {version}')
        print('Offline self-test passed (determinism, metrics, invalid-data rejection, Moodle 5.3 and MariaDB version gates).')


if __name__=='__main__':
    try: cli()
    except (ValueError,RuntimeError,KeyError,TypeError) as e:
        print(f'ERROR: {e}',file=sys.stderr); sys.exit(1)
