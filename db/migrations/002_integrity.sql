-- 002_integrity.sql
-- Rules a CHECK cannot express, as triggers. Errors use custom SQLSTATEs (class CP) so the API can
-- turn them into plain messages for the faculty member:
--   CP001 locked                  CP002 marks out of range      CP003 cross-course reference
--   CP004 weight sum              CP005 dependency cycle/scope  CP006 incomplete marks at lock
--   CP007 unlock without a reason
--
-- Every trigger also calls fn_trace, which records (only during API requests, app.trace = on)
-- that it ran, for the "How the system works" page.

-- ---------------------------------------------------------------- session helpers

-- Who made the change. The API sets app.user per request to the signed-in faculty member; it is
-- trusted only on the API's own login (copo_api). Every other session is recorded under its login.
CREATE FUNCTION fn_audit_user() RETURNS text LANGUAGE sql STABLE AS $$
    SELECT CASE WHEN session_user::text = 'copo_api'
                THEN coalesce(nullif(current_setting('app.user', true), ''), 'copo_api')
                ELSE session_user::text
           END
$$;

-- The signed-in faculty member: app.faculty_id, trusted only while the request runs as
-- copo_faculty (SET LOCAL ROLE). Maintenance logins (owner, superuser) get NULL.
CREATE FUNCTION fn_my_faculty() RETURNS int LANGUAGE sql STABLE AS $$
    SELECT CASE WHEN current_setting('role') = 'copo_faculty'
                THEN nullif(current_setting('app.faculty_id', true), '')::int END
$$;

-- A maintenance session (migrations, data generator, jobs): the owner or a superuser, no SET ROLE.
CREATE FUNCTION fn_is_maintenance() RETURNS boolean
LANGUAGE sql STABLE SET search_path = public, pg_temp AS $$
    SELECT current_setting('role') = 'none'
       AND (session_user::text = 'copo_owner'
            OR coalesce((SELECT rolsuper FROM pg_roles WHERE rolname = session_user), false))
$$;

-- Record one run of a trigger or procedure (or an action label) for the current transaction.
CREATE FUNCTION fn_trace(p_kind text, p_name text, p_table text DEFAULT '', p_detail jsonb DEFAULT '{}')
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    IF coalesce(current_setting('app.trace', true), '') <> 'on' THEN
        RETURN;
    END IF;
    INSERT INTO db_activity (app_user, kind, name, table_name, detail)
    VALUES (fn_audit_user(), p_kind, p_name, coalesce(p_table, ''), coalesce(p_detail, '{}'))
    ON CONFLICT (txid, kind, name, table_name)
    DO UPDATE SET runs = db_activity.runs + 1,
                  detail = CASE WHEN EXCLUDED.detail = '{}' THEN db_activity.detail ELSE EXCLUDED.detail END;
END $$;

-- ---------------------------------------------------------------- marks: mark_guard

-- The assessment behind a question, read with its row locked FOR SHARE: locking or unlocking the
-- assessment (an UPDATE) waits for in-flight mark writes, and a write after a lock sees it.
CREATE FUNCTION fn_question_assessment(p_question_id int,
    OUT locked boolean, OUT max_marks numeric, OUT offering_id int)
LANGUAGE plpgsql VOLATILE AS $$
BEGIN
    SELECT a.locked, aq.max_marks, a.offering_id INTO locked, max_marks, offering_id
    FROM assessment_question aq JOIN assessment a ON a.assessment_id = aq.assessment_id
    WHERE aq.question_id = p_question_id
    FOR SHARE OF a;
END $$;

CREATE FUNCTION trg_check_mark() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    q record;
    v_e_offering int;
BEGIN
    PERFORM fn_trace('trigger', TG_NAME, TG_TABLE_NAME);
    IF TG_OP IN ('UPDATE', 'DELETE') THEN
        q := fn_question_assessment(OLD.question_id);
        IF q.locked THEN
            RAISE EXCEPTION 'These marks are locked. Unlock them (with a reason) to make a change.'
                USING ERRCODE = 'CP001';
        END IF;
        IF TG_OP = 'DELETE' THEN
            RETURN OLD;
        END IF;
    END IF;

    q := fn_question_assessment(NEW.question_id);
    IF q.locked THEN
        RAISE EXCEPTION 'These marks are locked. Unlock them (with a reason) to make a change.'
            USING ERRCODE = 'CP001';
    END IF;
    IF NEW.marks_obtained > q.max_marks THEN
        RAISE EXCEPTION 'Marks % are more than the maximum %', NEW.marks_obtained, q.max_marks
            USING ERRCODE = 'CP002';
    END IF;

    SELECT offering_id INTO v_e_offering FROM enrollment WHERE enrollment_id = NEW.enrollment_id;
    IF v_e_offering IS DISTINCT FROM q.offering_id THEN
        RAISE EXCEPTION 'Student % is not in the class of question %', NEW.enrollment_id, NEW.question_id
            USING ERRCODE = 'CP003';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER mark_guard BEFORE INSERT OR UPDATE OR DELETE ON student_question_mark
FOR EACH ROW EXECUTE FUNCTION trg_check_mark();

-- ---------------------------------------------------------------- the EVALUATION register

-- Recompute the quiz and test totals per CIE (evaluation) and the SEE total (enrollment.see_marks)
-- of the given students from their question marks. AB counts as 0; a part with no marks is NULL.
-- Runs as owner: faculty cannot write either column themselves.
CREATE FUNCTION fn_sync_evaluation(p_enrollments int[]) RETURNS int
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_rows int;
BEGIN
    DROP TABLE IF EXISTS _eval;
    CREATE TEMP TABLE _eval ON COMMIT DROP AS
    SELECT m.enrollment_id, a.cie_no,
           CASE WHEN count(*) FILTER (WHERE a.type = 'QUIZ') > 0
                THEN sum(coalesce(m.marks_obtained, 0)) FILTER (WHERE a.type = 'QUIZ') END AS quiz_marks,
           CASE WHEN count(*) FILTER (WHERE a.type = 'TEST') > 0
                THEN sum(coalesce(m.marks_obtained, 0)) FILTER (WHERE a.type = 'TEST') END AS test_marks
    FROM student_question_mark m
    JOIN assessment_question aq ON aq.question_id = m.question_id
    JOIN assessment a           ON a.assessment_id = aq.assessment_id
    WHERE m.enrollment_id = ANY (p_enrollments) AND a.type IN ('QUIZ', 'TEST')
    GROUP BY m.enrollment_id, a.cie_no;

    DELETE FROM evaluation e
    WHERE e.enrollment_id = ANY (p_enrollments)
      AND NOT EXISTS (SELECT 1 FROM _eval x WHERE x.enrollment_id = e.enrollment_id AND x.cie_no = e.cie_no);

    INSERT INTO evaluation (enrollment_id, cie_no, quiz_marks, test_marks)
    SELECT x.enrollment_id, x.cie_no, x.quiz_marks, x.test_marks FROM _eval x
    WHERE EXISTS (SELECT 1 FROM enrollment e WHERE e.enrollment_id = x.enrollment_id)
    ON CONFLICT (enrollment_id, cie_no) DO UPDATE
    SET quiz_marks = EXCLUDED.quiz_marks, test_marks = EXCLUDED.test_marks, updated_at = now()
    WHERE (evaluation.quiz_marks, evaluation.test_marks)
          IS DISTINCT FROM (EXCLUDED.quiz_marks, EXCLUDED.test_marks);
    GET DIAGNOSTICS v_rows = ROW_COUNT;

    UPDATE enrollment e
    SET see_marks = s.see
    FROM (
        SELECT e2.enrollment_id,
               (SELECT sum(coalesce(m.marks_obtained, 0))
                FROM student_question_mark m
                JOIN assessment_question aq ON aq.question_id = m.question_id
                JOIN assessment a           ON a.assessment_id = aq.assessment_id
                WHERE m.enrollment_id = e2.enrollment_id AND a.type = 'SEE') AS see
        FROM enrollment e2
        WHERE e2.enrollment_id = ANY (p_enrollments)
    ) s
    WHERE e.enrollment_id = s.enrollment_id AND e.see_marks IS DISTINCT FROM s.see;
    RETURN v_rows;
END $$;

-- Statement-level, so saving a whole class's scan updates the register in one pass.
CREATE FUNCTION trg_sync_evaluation() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v int[];
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT array_agg(DISTINCT enrollment_id) INTO v FROM new_rows;
    ELSIF TG_OP = 'UPDATE' THEN
        SELECT array_agg(DISTINCT enrollment_id) INTO v
        FROM (SELECT enrollment_id FROM new_rows UNION SELECT enrollment_id FROM old_rows) x;
    ELSE
        SELECT array_agg(DISTINCT enrollment_id) INTO v FROM old_rows;
    END IF;
    IF v IS NOT NULL THEN
        PERFORM fn_sync_evaluation(v);
        PERFORM fn_trace('trigger', 'evaluation_sync', TG_TABLE_NAME,
                         jsonb_build_object('students', cardinality(v)));
    END IF;
    RETURN NULL;
END $$;

CREATE TRIGGER evaluation_sync_insert AFTER INSERT ON student_question_mark
REFERENCING NEW TABLE AS new_rows FOR EACH STATEMENT EXECUTE FUNCTION trg_sync_evaluation();
CREATE TRIGGER evaluation_sync_update AFTER UPDATE ON student_question_mark
REFERENCING OLD TABLE AS old_rows NEW TABLE AS new_rows FOR EACH STATEMENT EXECUTE FUNCTION trg_sync_evaluation();
CREATE TRIGGER evaluation_sync_delete AFTER DELETE ON student_question_mark
REFERENCING OLD TABLE AS old_rows FOR EACH STATEMENT EXECUTE FUNCTION trg_sync_evaluation();

-- ---------------------------------------------------------------- questions and tags frozen by lock

CREATE FUNCTION trg_question_frozen() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    v_locked boolean;
BEGIN
    PERFORM fn_trace('trigger', TG_NAME, TG_TABLE_NAME);
    IF TG_TABLE_NAME = 'assessment_question' THEN
        SELECT locked INTO v_locked FROM assessment
        WHERE assessment_id = CASE WHEN TG_OP = 'DELETE' THEN OLD.assessment_id ELSE NEW.assessment_id END
        FOR SHARE;
        IF NOT coalesce(v_locked, false) AND TG_OP = 'UPDATE' THEN
            SELECT locked INTO v_locked FROM assessment WHERE assessment_id = OLD.assessment_id FOR SHARE;
        END IF;
    ELSE
        v_locked := (fn_question_assessment(
            CASE WHEN TG_OP = 'DELETE' THEN OLD.question_id ELSE NEW.question_id END)).locked;
        IF NOT coalesce(v_locked, false) AND TG_OP = 'UPDATE' THEN
            v_locked := (fn_question_assessment(OLD.question_id)).locked;
        END IF;
    END IF;
    IF coalesce(v_locked, false) THEN
        RAISE EXCEPTION 'This paper is locked; its questions and CO tags cannot be changed'
            USING ERRCODE = 'CP001';
    END IF;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $$;

CREATE TRIGGER question_frozen BEFORE INSERT OR UPDATE OR DELETE ON assessment_question
FOR EACH ROW EXECUTE FUNCTION trg_question_frozen();
CREATE TRIGGER question_co_frozen BEFORE INSERT OR UPDATE OR DELETE ON question_co_map
FOR EACH ROW EXECUTE FUNCTION trg_question_frozen();

-- A question may only be tagged with COs of its own course.
CREATE FUNCTION trg_question_co_scope() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM fn_trace('trigger', TG_NAME, TG_TABLE_NAME);
    IF NOT EXISTS (
        SELECT 1
        FROM assessment_question aq
        JOIN assessment a       USING (assessment_id)
        JOIN course_offering o  USING (offering_id)
        JOIN course_outcome co  ON co.course_id = o.course_id
        WHERE aq.question_id = NEW.question_id AND co.co_id = NEW.co_id
    ) THEN
        RAISE EXCEPTION 'CO % is not an outcome of this course', NEW.co_id USING ERRCODE = 'CP003';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER question_co_scope BEFORE INSERT OR UPDATE ON question_co_map
FOR EACH ROW EXECUTE FUNCTION trg_question_co_scope();

-- ---------------------------------------------------------------- weight sums

-- The weights under one parent must add up to a total: a question's CO weights to 1, a rule
-- version's component weights to 100. Checked at commit, so rows can be added one by one.
-- Arguments: parent key column, weight column, total, tolerance, label for the message.
CREATE FUNCTION trg_weight_sum() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    v_key_col    text    := TG_ARGV[0];
    v_weight_col text    := TG_ARGV[1];
    v_total      numeric := TG_ARGV[2];
    v_tolerance  numeric := TG_ARGV[3];
    v_key        int;
    v_sum        numeric;
BEGIN
    FOR v_key IN
        SELECT DISTINCT k FROM unnest(ARRAY[
            CASE WHEN TG_OP <> 'INSERT' THEN (to_jsonb(OLD) ->> v_key_col)::int END,
            CASE WHEN TG_OP <> 'DELETE' THEN (to_jsonb(NEW) ->> v_key_col)::int END]) AS k
        WHERE k IS NOT NULL
    LOOP
        EXECUTE format('SELECT sum(%I) FROM %I.%I WHERE %I = $1',
                       v_weight_col, TG_TABLE_SCHEMA, TG_TABLE_NAME, v_key_col)
            INTO v_sum USING v_key;
        IF v_sum IS NOT NULL AND abs(v_sum - v_total) > v_tolerance THEN
            RAISE EXCEPTION '% % add up to %, not %', TG_ARGV[4], v_key, v_sum, v_total
                USING ERRCODE = 'CP004';
        END IF;
    END LOOP;
    RETURN NULL;
END $$;

CREATE CONSTRAINT TRIGGER question_weight_sum AFTER INSERT OR UPDATE OR DELETE ON question_co_map
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION trg_weight_sum('question_id', 'weight', '1', '0.001', 'CO weights of question');

CREATE CONSTRAINT TRIGGER component_weight_sum AFTER INSERT OR UPDATE OR DELETE ON config_component_weight
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION trg_weight_sum('config_id', 'weight_pct', '100', '0', 'Component weights of rule version');

-- ---------------------------------------------------------------- CO-PO map scope

CREATE FUNCTION trg_co_po_scope() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM fn_trace('trigger', TG_NAME, TG_TABLE_NAME);
    IF NOT EXISTS (
        SELECT 1 FROM course_outcome co
        JOIN course c ON c.course_id = co.course_id
        JOIN program_outcome po ON po.program_id = c.program_id
        WHERE co.co_id = NEW.co_id AND po.po_id = NEW.po_id
    ) THEN
        RAISE EXCEPTION 'PO % is not an outcome of this course''s programme', NEW.po_id
            USING ERRCODE = 'CP003';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER co_po_scope BEFORE INSERT OR UPDATE ON co_po_map
FOR EACH ROW EXECUTE FUNCTION trg_co_po_scope();

-- ---------------------------------------------------------------- prerequisites

-- The prerequisite graph must stay acyclic.
CREATE FUNCTION trg_course_prerequisite_acyclic() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM fn_trace('trigger', TG_NAME, TG_TABLE_NAME);
    IF EXISTS (
        WITH RECURSIVE up AS (
            SELECT cp.prereq_course_id AS course_id FROM course_prerequisite cp
            WHERE cp.course_id = NEW.prereq_course_id
            UNION
            SELECT cp.prereq_course_id FROM up JOIN course_prerequisite cp ON cp.course_id = up.course_id
        )
        SELECT 1 FROM up WHERE course_id = NEW.course_id
    ) THEN
        RAISE EXCEPTION 'That prerequisite would make a loop between courses' USING ERRCODE = 'CP005';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER course_prerequisite_acyclic BEFORE INSERT OR UPDATE ON course_prerequisite
FOR EACH ROW EXECUTE FUNCTION trg_course_prerequisite_acyclic();

-- The prerequisite CO must belong to a course reachable through course_prerequisite, and the new
-- edge must not close a cycle.
CREATE FUNCTION trg_co_dependency_check() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM fn_trace('trigger', TG_NAME, TG_TABLE_NAME);
    IF NOT EXISTS (
        WITH RECURSIVE reach AS (
            SELECT cp.prereq_course_id AS course_id
            FROM course_outcome co JOIN course_prerequisite cp ON cp.course_id = co.course_id
            WHERE co.co_id = NEW.co_id
            UNION
            SELECT cp.prereq_course_id
            FROM reach r JOIN course_prerequisite cp ON cp.course_id = r.course_id
        )
        SELECT 1 FROM reach r JOIN course_outcome p ON p.course_id = r.course_id
        WHERE p.co_id = NEW.prereq_co_id
    ) THEN
        RAISE EXCEPTION 'CO % is not in a prerequisite course', NEW.prereq_co_id USING ERRCODE = 'CP005';
    END IF;

    IF EXISTS (
        WITH RECURSIVE up AS (
            SELECT d.prereq_co_id AS co_id FROM co_dependency d WHERE d.co_id = NEW.prereq_co_id
            UNION
            SELECT d.prereq_co_id FROM up JOIN co_dependency d ON d.co_id = up.co_id
        )
        SELECT 1 FROM up WHERE co_id = NEW.co_id
    ) THEN
        RAISE EXCEPTION 'That dependency would make a loop between COs' USING ERRCODE = 'CP005';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER co_dependency_check BEFORE INSERT OR UPDATE ON co_dependency
FOR EACH ROW EXECUTE FUNCTION trg_co_dependency_check();

-- ---------------------------------------------------------------- lock / unlock a paper

-- An assessment is created unlocked. Locking needs a mark (or AB) for every enrolled student on
-- every question, every question tagged to a CO, and question maxima adding up to the paper's
-- maximum. Unlocking needs an unlock_log row (the reason) written in the same transaction, and
-- clears the class's official results, which must be computed again. A locked assessment cannot
-- be edited or deleted. Runs as owner: it counts every mark and clears results, whoever locks.
CREATE FUNCTION trg_assessment_lock() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_expected bigint;
    v_actual   bigint;
    v_untagged int;
    v_sum      numeric;
BEGIN
    PERFORM fn_trace('trigger', TG_NAME, TG_TABLE_NAME);
    IF TG_OP = 'DELETE' THEN
        IF OLD.locked THEN
            RAISE EXCEPTION '% is locked; it cannot be deleted', OLD.name USING ERRCODE = 'CP001';
        END IF;
        RETURN OLD;
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.locked THEN
            RAISE EXCEPTION 'A paper is created unlocked and locked once its marks are in'
                USING ERRCODE = 'CP006';
        END IF;
        RETURN NEW;
    END IF;

    IF NEW.locked AND NOT OLD.locked THEN
        SELECT count(*) INTO v_untagged FROM assessment_question aq
        WHERE aq.assessment_id = NEW.assessment_id
          AND NOT EXISTS (SELECT 1 FROM question_co_map m WHERE m.question_id = aq.question_id);
        IF v_untagged > 0 THEN
            RAISE EXCEPTION '% question(s) of % have no CO', v_untagged, NEW.name USING ERRCODE = 'CP006';
        END IF;
        SELECT sum(max_marks) INTO v_sum FROM assessment_question WHERE assessment_id = NEW.assessment_id;
        IF v_sum IS DISTINCT FROM NEW.max_marks THEN
            RAISE EXCEPTION 'Question maxima of % add up to %, but the paper is out of %',
                NEW.name, coalesce(v_sum, 0), NEW.max_marks USING ERRCODE = 'CP006';
        END IF;
        SELECT (SELECT count(*) FROM enrollment WHERE offering_id = NEW.offering_id)
             * (SELECT count(*) FROM assessment_question WHERE assessment_id = NEW.assessment_id)
          INTO v_expected;
        SELECT count(*) INTO v_actual
        FROM student_question_mark m JOIN assessment_question aq USING (question_id)
        WHERE aq.assessment_id = NEW.assessment_id;
        IF v_expected = 0 OR v_actual <> v_expected THEN
            RAISE EXCEPTION 'Cannot lock %: % of % marks entered', NEW.name, v_actual, v_expected
                USING ERRCODE = 'CP006';
        END IF;
        NEW.locked_at := now();
    ELSIF OLD.locked AND NOT NEW.locked THEN
        IF NOT EXISTS (SELECT 1 FROM unlock_log
                       WHERE assessment_id = NEW.assessment_id AND txid = txid_current()) THEN
            RAISE EXCEPTION 'Give a reason to unlock %', NEW.name USING ERRCODE = 'CP007';
        END IF;
        NEW.locked_at := NULL;
        DELETE FROM po_attainment WHERE offering_id = NEW.offering_id;
        DELETE FROM co_attainment WHERE offering_id = NEW.offering_id;
    ELSIF OLD.locked AND NEW.locked THEN
        IF (NEW.offering_id, NEW.type, NEW.cie_no, NEW.name, NEW.max_marks, NEW.locked_at)
           IS DISTINCT FROM (OLD.offering_id, OLD.type, OLD.cie_no, OLD.name, OLD.max_marks, OLD.locked_at) THEN
            RAISE EXCEPTION '% is locked; it cannot be edited', OLD.name USING ERRCODE = 'CP001';
        END IF;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER assessment_lock BEFORE INSERT OR UPDATE OR DELETE ON assessment
FOR EACH ROW EXECUTE FUNCTION trg_assessment_lock();

-- ---------------------------------------------------------------- class list and EL marks

-- A locked paper keeps a mark (or AB) for every enrolled student, so nobody can join a class with
-- a locked paper; unlock first. FOR SHARE on the class's papers orders this against a concurrent
-- lock. EL marks can change only while EL is unlocked, and never above the EL maximum.
CREATE FUNCTION trg_enrollment_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    v_off record;
BEGIN
    PERFORM fn_trace('trigger', TG_NAME, TG_TABLE_NAME);
    IF TG_OP = 'INSERT' OR NEW.offering_id IS DISTINCT FROM OLD.offering_id THEN
        PERFORM 1 FROM assessment WHERE offering_id = NEW.offering_id FOR SHARE;
        IF EXISTS (SELECT 1 FROM assessment WHERE offering_id = NEW.offering_id AND locked) THEN
            RAISE EXCEPTION 'This class has locked marks; unlock them before adding students'
                USING ERRCODE = 'CP001';
        END IF;
    END IF;

    IF (TG_OP = 'INSERT' AND (NEW.el_marks IS NOT NULL OR NEW.el_absent))
       OR (TG_OP = 'UPDATE' AND (NEW.el_marks, NEW.el_absent) IS DISTINCT FROM (OLD.el_marks, OLD.el_absent)) THEN
        SELECT el_max, el_locked_at INTO v_off FROM course_offering WHERE offering_id = NEW.offering_id FOR SHARE;
        IF v_off.el_locked_at IS NOT NULL THEN
            RAISE EXCEPTION 'EL marks are locked. Unlock them (with a reason) to make a change.'
                USING ERRCODE = 'CP001';
        END IF;
        IF NEW.el_marks > v_off.el_max THEN
            RAISE EXCEPTION 'EL marks % are more than the EL maximum %', NEW.el_marks, v_off.el_max
                USING ERRCODE = 'CP002';
        END IF;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER enrollment_guard BEFORE INSERT OR UPDATE ON enrollment
FOR EACH ROW EXECUTE FUNCTION trg_enrollment_guard();

-- EL lock on the class: locking needs an EL mark (or AB) for every student; unlocking needs an
-- unlock_log row with what = 'EL' in the same transaction; the EL maximum is frozen while locked.
-- A class that has papers cannot move to another course, term, section or faculty member.
CREATE FUNCTION trg_offering_guard() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_missing int;
    v_over    int;
    v_total   int;
BEGIN
    PERFORM fn_trace('trigger', TG_NAME, TG_TABLE_NAME);
    IF NEW.el_locked_at IS NOT NULL AND OLD.el_locked_at IS NULL THEN
        SELECT count(*), count(*) FILTER (WHERE el_marks IS NULL AND NOT el_absent),
               count(*) FILTER (WHERE el_marks > NEW.el_max)
        INTO v_total, v_missing, v_over
        FROM enrollment WHERE offering_id = NEW.offering_id;
        IF v_total = 0 THEN
            RAISE EXCEPTION 'Cannot lock EL: the class has no students' USING ERRCODE = 'CP006';
        END IF;
        IF v_missing > 0 THEN
            RAISE EXCEPTION 'Cannot lock EL: % student(s) have no EL mark', v_missing USING ERRCODE = 'CP006';
        END IF;
        IF v_over > 0 THEN
            RAISE EXCEPTION 'Cannot lock EL: % mark(s) are above the EL maximum', v_over USING ERRCODE = 'CP002';
        END IF;
    ELSIF NEW.el_locked_at IS NULL AND OLD.el_locked_at IS NOT NULL THEN
        IF NOT EXISTS (SELECT 1 FROM unlock_log
                       WHERE offering_id = NEW.offering_id AND what = 'EL' AND txid = txid_current()) THEN
            RAISE EXCEPTION 'Give a reason to unlock the EL marks' USING ERRCODE = 'CP007';
        END IF;
    ELSIF OLD.el_locked_at IS NOT NULL AND NEW.el_max IS DISTINCT FROM OLD.el_max THEN
        RAISE EXCEPTION 'EL marks are locked; the EL maximum cannot change' USING ERRCODE = 'CP001';
    END IF;
    IF (NEW.course_id, NEW.academic_year, NEW.term, NEW.faculty_id, NEW.section)
       IS DISTINCT FROM (OLD.course_id, OLD.academic_year, OLD.term, OLD.faculty_id, OLD.section)
       AND EXISTS (SELECT 1 FROM assessment WHERE offering_id = OLD.offering_id) THEN
        RAISE EXCEPTION 'A class with papers cannot move to another course, term, section or teacher'
            USING ERRCODE = 'CP001';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER offering_guard BEFORE UPDATE ON course_offering
FOR EACH ROW EXECUTE FUNCTION trg_offering_guard();

-- An unlock reason is written for a part that is locked.
CREATE FUNCTION trg_unlock_log_check() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM fn_trace('trigger', TG_NAME, TG_TABLE_NAME);
    IF NEW.what = 'EL' THEN
        IF NOT EXISTS (SELECT 1 FROM course_offering
                       WHERE offering_id = NEW.offering_id AND el_locked_at IS NOT NULL) THEN
            RAISE EXCEPTION 'EL marks are not locked' USING ERRCODE = '22023';
        END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM assessment
                      WHERE assessment_id = NEW.assessment_id AND offering_id = NEW.offering_id
                        AND type::text = NEW.what AND locked) THEN
        RAISE EXCEPTION 'That paper is not locked' USING ERRCODE = '22023';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER unlock_log_check BEFORE INSERT ON unlock_log
FOR EACH ROW EXECUTE FUNCTION trg_unlock_log_check();
