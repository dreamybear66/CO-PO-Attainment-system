-- 007_security.sql
-- Faculty-only access, row-level security and indexes.
--
-- The API logs in as copo_api (NOINHERIT) and, per request, runs
--   SET LOCAL ROLE copo_faculty;  set_config('app.faculty_id' | 'app.user' | 'app.trace', ..., true)
-- copo_owner owns every object and bypasses RLS; it is used only by migrations and jobs.
--
-- What a faculty member can do:
--   read      the department, programme, POs, the course catalogue and its COs, the rules
--   add       courses, their own classes (offerings) and class lists
--   change    COs and CO-PO maps of courses they teach; everything inside their own classes
--   never     see or change another faculty member's classes, marks or results; change the rules

-- ---------------------------------------------------------------- the caller's own rows

-- As sets: policies use `col IN (SELECT fn_my_x())`, which the planner runs once per query.
-- They run as owner so a policy never recurses through another table's policy.
CREATE FUNCTION fn_my_offerings() RETURNS SETOF int
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT offering_id FROM course_offering WHERE faculty_id = fn_my_faculty()
$$;

CREATE FUNCTION fn_my_enrollments() RETURNS SETOF int
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT e.enrollment_id FROM enrollment e JOIN course_offering o ON o.offering_id = e.offering_id
    WHERE o.faculty_id = fn_my_faculty()
$$;

CREATE FUNCTION fn_my_students() RETURNS SETOF varchar
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT DISTINCT e.usn FROM enrollment e JOIN course_offering o ON o.offering_id = e.offering_id
    WHERE o.faculty_id = fn_my_faculty()
$$;

CREATE FUNCTION fn_my_assessments() RETURNS SETOF int
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT assessment_id FROM assessment WHERE offering_id IN (SELECT fn_my_offerings())
$$;

CREATE FUNCTION fn_my_questions() RETURNS SETOF int
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT question_id FROM assessment_question WHERE assessment_id IN (SELECT fn_my_assessments())
$$;

CREATE FUNCTION fn_my_courses() RETURNS SETOF int
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT DISTINCT course_id FROM course_offering WHERE faculty_id = fn_my_faculty()
$$;

CREATE FUNCTION fn_my_cos() RETURNS SETOF int
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT co_id FROM course_outcome WHERE course_id IN (SELECT fn_my_courses())
$$;

CREATE FUNCTION fn_my_scenarios() RETURNS SETOF int
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT scenario_id FROM whatif_scenario WHERE offering_id IN (SELECT fn_my_offerings())
$$;

-- Login: the only way to read password hashes, granted to the API login alone.
CREATE FUNCTION fn_login_lookup(p_username text)
RETURNS TABLE (user_id int, password_hash text, faculty_id int, name text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT u.user_id, u.password_hash, u.faculty_id, f.name
    FROM app_user u JOIN faculty f ON f.faculty_id = u.faculty_id
    WHERE u.username = p_username
$$;

-- ---------------------------------------------------------------- privileges

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
REVOKE EXECUTE ON ALL PROCEDURES IN SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO copo_faculty, copo_api;

GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO copo_faculty;
REVOKE EXECUTE ON FUNCTION fn_login_lookup(text), fn_co_attainment_calc(attainment_rules[]),
    fn_sync_evaluation(int[]) FROM copo_faculty;
GRANT EXECUTE ON FUNCTION fn_login_lookup(text) TO copo_api;
GRANT EXECUTE ON PROCEDURE sp_compute_attainment(int, int) TO copo_faculty;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO copo_faculty;

-- read-only reference data
GRANT SELECT ON department, program, faculty, program_outcome, attainment_config,
    config_component_weight, audit_anchor TO copo_faculty;
-- catalogue: read all, add courses, prerequisites and CO links
GRANT SELECT, INSERT ON course, course_prerequisite TO copo_faculty;
GRANT UPDATE (title, credits, semester) ON course TO copo_faculty;
GRANT SELECT, INSERT, UPDATE, DELETE ON course_outcome, co_po_map, co_dependency TO copo_faculty;
-- own classes
GRANT SELECT, DELETE ON course_offering, enrollment TO copo_faculty;
-- column-level INSERT: a new class cannot start EL-locked, and an enrolment cannot bring its own SEE total or EL
-- mark (see_marks is filled only by the evaluation trigger from the scanned SEE marks)
GRANT INSERT (course_id, academic_year, term, faculty_id, section, el_max) ON course_offering TO copo_faculty;
GRANT INSERT (offering_id, usn) ON enrollment TO copo_faculty;
GRANT UPDATE (el_max, el_locked_at) ON course_offering TO copo_faculty;
GRANT UPDATE (el_marks, el_absent) ON enrollment TO copo_faculty;
GRANT SELECT, INSERT, UPDATE (name) ON student TO copo_faculty;
GRANT SELECT, INSERT, UPDATE, DELETE ON assessment, assessment_question, question_co_map,
    student_question_mark, whatif_scenario, early_warning_run, early_warning TO copo_faculty;
GRANT SELECT ON evaluation, co_attainment, po_attainment, whatif_result, whatif_po_result TO copo_faculty;
GRANT SELECT, INSERT ON unlock_log TO copo_faculty;
-- views (security_invoker, so RLS still applies)
GRANT SELECT ON v_offering_config, v_scoring_config, student_co_marks, student_component_co_pct,
    student_co_score_by_config, student_co_score, student_cie_result, student_final_marks TO copo_faculty;

-- ---------------------------------------------------------------- row-level security

ALTER TABLE course ENABLE ROW LEVEL SECURITY;
CREATE POLICY read_all ON course FOR SELECT TO copo_faculty USING (true);
CREATE POLICY add ON course FOR INSERT TO copo_faculty WITH CHECK (true);
CREATE POLICY edit_taught ON course FOR UPDATE TO copo_faculty
    USING (course_id IN (SELECT fn_my_courses())) WITH CHECK (course_id IN (SELECT fn_my_courses()));

ALTER TABLE course_prerequisite ENABLE ROW LEVEL SECURITY;
CREATE POLICY read_all ON course_prerequisite FOR SELECT TO copo_faculty USING (true);
CREATE POLICY add_taught ON course_prerequisite FOR INSERT TO copo_faculty
    WITH CHECK (course_id IN (SELECT fn_my_courses()));

ALTER TABLE course_offering ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON course_offering TO copo_faculty
    USING (faculty_id = fn_my_faculty()) WITH CHECK (faculty_id = fn_my_faculty());

ALTER TABLE student ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_students ON student FOR SELECT TO copo_faculty USING (usn IN (SELECT fn_my_students()));
CREATE POLICY add ON student FOR INSERT TO copo_faculty WITH CHECK (true);
CREATE POLICY edit_own ON student FOR UPDATE TO copo_faculty
    USING (usn IN (SELECT fn_my_students())) WITH CHECK (usn IN (SELECT fn_my_students()));

-- Tables scoped to the caller's classes through offering_id.
DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['enrollment', 'assessment', 'co_attainment', 'po_attainment',
                             'whatif_scenario', 'early_warning_run', 'early_warning', 'unlock_log']
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY own ON %I TO copo_faculty '
                       'USING (offering_id IN (SELECT fn_my_offerings())) '
                       'WITH CHECK (offering_id IN (SELECT fn_my_offerings()))', t);
    END LOOP;
END $$;

-- An unlock reason is always signed by the caller; a scenario is always created by the caller.
CREATE POLICY signed ON unlock_log AS RESTRICTIVE FOR INSERT TO copo_faculty
    WITH CHECK (faculty_id = fn_my_faculty());
CREATE POLICY signed ON whatif_scenario AS RESTRICTIVE FOR INSERT TO copo_faculty
    WITH CHECK (created_by = fn_my_faculty());

ALTER TABLE assessment_question ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON assessment_question TO copo_faculty
    USING (assessment_id IN (SELECT fn_my_assessments())) WITH CHECK (assessment_id IN (SELECT fn_my_assessments()));

ALTER TABLE question_co_map ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON question_co_map TO copo_faculty
    USING (question_id IN (SELECT fn_my_questions())) WITH CHECK (question_id IN (SELECT fn_my_questions()));

ALTER TABLE student_question_mark ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON student_question_mark TO copo_faculty
    USING (enrollment_id IN (SELECT fn_my_enrollments())) WITH CHECK (enrollment_id IN (SELECT fn_my_enrollments()));

ALTER TABLE evaluation ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON evaluation FOR SELECT TO copo_faculty USING (enrollment_id IN (SELECT fn_my_enrollments()));

-- COs, CO-PO maps and CO dependencies: everyone reads; faculty edit those of courses they teach.
ALTER TABLE course_outcome ENABLE ROW LEVEL SECURITY;
CREATE POLICY read_all ON course_outcome FOR SELECT TO copo_faculty USING (true);
CREATE POLICY edit_taught ON course_outcome FOR ALL TO copo_faculty
    USING (course_id IN (SELECT fn_my_courses())) WITH CHECK (course_id IN (SELECT fn_my_courses()));

ALTER TABLE co_po_map ENABLE ROW LEVEL SECURITY;
CREATE POLICY read_all ON co_po_map FOR SELECT TO copo_faculty USING (true);
CREATE POLICY edit_taught ON co_po_map FOR ALL TO copo_faculty
    USING (co_id IN (SELECT fn_my_cos())) WITH CHECK (co_id IN (SELECT fn_my_cos()));

ALTER TABLE co_dependency ENABLE ROW LEVEL SECURITY;
CREATE POLICY read_all ON co_dependency FOR SELECT TO copo_faculty USING (true);
CREATE POLICY edit_taught ON co_dependency FOR ALL TO copo_faculty
    USING (co_id IN (SELECT fn_my_cos())) WITH CHECK (co_id IN (SELECT fn_my_cos()));

ALTER TABLE whatif_result ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON whatif_result FOR SELECT TO copo_faculty USING (scenario_id IN (SELECT fn_my_scenarios()));
ALTER TABLE whatif_po_result ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON whatif_po_result FOR SELECT TO copo_faculty USING (scenario_id IN (SELECT fn_my_scenarios()));

-- ---------------------------------------------------------------- indexes

-- Primary keys and UNIQUE constraints already index student_question_mark (enrollment_id, ...),
-- enrollment (offering_id, ...) and evaluation (enrollment_id, ...). These serve access by CO or by
-- question across classes (root cause, early-warning training) and the remaining joins.
CREATE INDEX student_question_mark_question_idx ON student_question_mark (question_id);
CREATE INDEX question_co_map_co_idx             ON question_co_map (co_id);
CREATE INDEX assessment_offering_idx            ON assessment (offering_id);
CREATE INDEX assessment_question_assessment_idx ON assessment_question (assessment_id);
CREATE INDEX course_offering_course_idx         ON course_offering (course_id);
CREATE INDEX course_offering_faculty_idx        ON course_offering (faculty_id);
CREATE INDEX co_attainment_co_idx               ON co_attainment (co_id);
CREATE INDEX enrollment_usn_idx                 ON enrollment (usn);
CREATE INDEX unlock_log_offering_idx            ON unlock_log (offering_id);
CREATE INDEX db_activity_user_idx               ON db_activity (app_user, activity_id) WHERE kind = 'action';
