-- 005_root_cause.sql
-- Why a CO was missed: prerequisite-aware root-cause analysis (the synopsis's innovative experiment).
--
-- fn_root_cause (one CO of a class): walk co_dependency upstream (a recursive CTE, up to
-- rc_max_depth levels) and score each upstream CO by path strength x the Pearson correlation
-- between the same students' scores on the upstream CO (in their earlier class) and on the weak
-- CO. Path strength is the product of strength/3 along the path, times rc_depth_decay for every
-- level beyond the first. Candidates need n >= rc_min_n and r >= rc_min_r. Evidence, not proof.
--
-- fn_student_root_cause (one class, per student): for every student below the CO target, the
-- upstream COs and that student's own earlier score on each.
--
-- Both run as owner because the earlier scores sit in other faculty members' classes; they return
-- only aggregates and the class's own students, and only to the faculty member teaching it.
--   CP010 class not found   CP011 no rule version   22023 CO not of the class's course   42501 not allowed

-- The rule version an offering's results are judged by: the one its official results were computed
-- with, else the one valid for its term.
CREATE FUNCTION fn_result_config(p_offering_id int) RETURNS int
LANGUAGE sql STABLE SET search_path = public, pg_temp AS $$
    SELECT coalesce((SELECT config_id FROM co_attainment WHERE offering_id = p_offering_id LIMIT 1),
                    (SELECT config_id FROM v_offering_config WHERE offering_id = p_offering_id))
$$;

CREATE FUNCTION fn_root_cause(p_offering_id int, p_co_id int)
RETURNS TABLE (
    up_co_id          int,
    up_course_code    text,
    up_co_number      smallint,
    up_statement      text,
    depth             int,
    path_strength     numeric,
    correlation       numeric,
    n                 int,
    up_final_level    numeric,
    up_shortfall      numeric,
    passes            boolean,
    likely_cause_rank int)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
#variable_conflict use_column
DECLARE
    v_start    date;
    v_cfg      attainment_config%ROWTYPE;
    v_up       int[];
    v_depth    int[];
    v_strength numeric[];
    v_usns     text[];
    v_pcts     numeric[];
BEGIN
    SELECT fn_term_start(o.academic_year, o.term) INTO v_start
    FROM course_offering o WHERE o.offering_id = p_offering_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Offering % not found', p_offering_id USING ERRCODE = 'CP010';
    END IF;
    PERFORM fn_trace('procedure', 'fn_root_cause', '', jsonb_build_object('offering_id', p_offering_id, 'co_id', p_co_id));
    IF NOT fn_can_manage_offering(p_offering_id) THEN
        RAISE EXCEPTION 'Only the faculty member teaching this class can see this' USING ERRCODE = '42501';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM course_outcome co JOIN course_offering o ON o.course_id = co.course_id
                   WHERE o.offering_id = p_offering_id AND co.co_id = p_co_id) THEN
        RAISE EXCEPTION 'CO % is not an outcome of offering %', p_co_id, p_offering_id USING ERRCODE = '22023';
    END IF;
    SELECT * INTO v_cfg FROM attainment_config WHERE config_id = fn_result_config(p_offering_id);
    IF NOT FOUND THEN
        RAISE EXCEPTION 'No attainment configuration applies to offering %', p_offering_id
            USING ERRCODE = 'CP011';
    END IF;

    -- Strongest path to each upstream CO; ties go to the shallower path, then the lower CO ids.
    WITH RECURSIVE upstream AS (
        SELECT d.prereq_co_id AS up_co, 1 AS depth, d.strength / 3.0 AS path_strength,
               ARRAY[d.co_id, d.prereq_co_id] AS path
        FROM co_dependency d
        WHERE d.co_id = p_co_id
        UNION ALL
        SELECT d.prereq_co_id, u.depth + 1, u.path_strength * d.strength / 3.0 * v_cfg.rc_depth_decay,
               u.path || d.prereq_co_id
        FROM upstream u
        JOIN co_dependency d ON d.co_id = u.up_co
        WHERE u.depth < v_cfg.rc_max_depth
          AND d.prereq_co_id <> ALL (u.path)    -- no revisits
    ),
    best AS (
        SELECT DISTINCT ON (u.up_co) u.up_co, u.depth, u.path_strength
        FROM upstream u
        ORDER BY u.up_co, u.path_strength DESC, u.depth, u.path
    )
    SELECT array_agg(b.up_co ORDER BY b.up_co), array_agg(b.depth ORDER BY b.up_co),
           array_agg(b.path_strength ORDER BY b.up_co)
    INTO v_up, v_depth, v_strength
    FROM best b;

    -- The weak offering's students, scored under the rule version of its results. Collected into
    -- arrays first so the filters below reach the indexes instead of scoring every mark.
    SELECT array_agg(s.usn ORDER BY s.usn), array_agg(s.pct ORDER BY s.usn) INTO v_usns, v_pcts
    FROM student_co_score_by_config s
    WHERE s.offering_id = p_offering_id AND s.co_id = p_co_id AND s.config_id = v_cfg.config_id;

    RETURN QUERY
    WITH cand AS (
        SELECT * FROM unnest(v_up, v_depth, v_strength) AS c(up_co, depth, path_strength)
    ),
    weak AS (
        SELECT * FROM unnest(v_usns, v_pcts) AS w(usn, pct)
    ),
    up_offering AS (                            -- earlier offerings of the upstream courses
        SELECT o.offering_id, fn_term_start(o.academic_year, o.term) AS term_start,
               fn_result_config(o.offering_id) AS config_id
        FROM course_offering o
        WHERE o.course_id IN (SELECT co.course_id FROM course_outcome co WHERE co.co_id = ANY (v_up))
          AND fn_term_start(o.academic_year, o.term) < v_start
    ),
    up_scores AS (                              -- each weak student's latest earlier score on the upstream CO
        SELECT DISTINCT ON (s.usn, s.co_id) s.usn, s.co_id, s.offering_id, s.pct
        FROM student_co_score_by_config s
        JOIN up_offering uo ON uo.offering_id = s.offering_id AND uo.config_id = s.config_id
        WHERE s.co_id = ANY (v_up)
          AND s.usn = ANY (v_usns)
          AND s.offering_id = ANY (ARRAY(SELECT offering_id FROM up_offering))
          AND s.config_id = ANY (ARRAY(SELECT DISTINCT config_id FROM up_offering))
        ORDER BY s.usn, s.co_id, uo.term_start DESC, s.offering_id
    ),
    evidence AS (                               -- every candidate, also those with no earlier scores
        SELECT c.up_co, c.depth, c.path_strength,
               corr(u.pct, w.pct)::numeric AS r,
               count(w.usn)::int AS n
        FROM cand c
        LEFT JOIN up_scores u ON u.co_id = c.up_co
        LEFT JOIN weak w      ON w.usn = u.usn
        GROUP BY c.up_co, c.depth, c.path_strength
    ),
    up_level AS (                               -- upstream CO's own results, against its own targets
        SELECT u.co_id, round(avg(ca.level), 2) AS final_level,
               round(avg(greatest(0, cfg.co_target_level - ca.level)), 2) AS shortfall
        FROM (SELECT DISTINCT co_id, offering_id FROM up_scores) u
        JOIN co_attainment ca      ON ca.offering_id = u.offering_id AND ca.co_id = u.co_id
        JOIN attainment_config cfg ON cfg.config_id = ca.config_id
        GROUP BY u.co_id
    ),
    scored AS (
        SELECT e.*, l.final_level, l.shortfall,
               (e.n >= v_cfg.rc_min_n AND e.r IS NOT NULL AND e.r >= v_cfg.rc_min_r) AS ok
        FROM evidence e
        LEFT JOIN up_level l ON l.co_id = e.up_co
    )
    SELECT s.up_co, c.code::text, co.co_number, co.statement, s.depth,
           round(s.path_strength, 3), round(s.r, 2), s.n, s.final_level, s.shortfall,
           s.ok,
           CASE WHEN s.ok THEN (rank() OVER (PARTITION BY s.ok ORDER BY s.path_strength * s.r DESC))::int END
    FROM scored s
    JOIN course_outcome co ON co.co_id = s.up_co
    JOIN course c          ON c.course_id = co.course_id
    ORDER BY s.ok DESC, s.path_strength * s.r DESC NULLS LAST, s.depth, s.up_co;
END $$;

CREATE FUNCTION fn_student_root_cause(p_offering_id int)
RETURNS TABLE (
    usn               varchar,
    co_id             int,
    pct               numeric,
    target_pct        numeric,
    up_co_id          int,
    up_course_code    text,
    up_co_number      smallint,
    up_statement      text,
    depth             int,
    path_strength     numeric,
    up_offering_id    int,
    up_academic_year  text,
    up_pct            numeric,
    up_target_pct     numeric,
    up_below          boolean)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
#variable_conflict use_column
DECLARE
    v_start date;
    v_cfg   attainment_config%ROWTYPE;
BEGIN
    SELECT fn_term_start(o.academic_year, o.term) INTO v_start
    FROM course_offering o WHERE o.offering_id = p_offering_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Offering % not found', p_offering_id USING ERRCODE = 'CP010';
    END IF;
    IF NOT fn_can_manage_offering(p_offering_id) THEN
        RAISE EXCEPTION 'Only the faculty member teaching this class can see this' USING ERRCODE = '42501';
    END IF;
    SELECT * INTO v_cfg FROM attainment_config WHERE config_id = fn_result_config(p_offering_id);
    IF NOT FOUND THEN
        RAISE EXCEPTION 'No attainment configuration applies to offering %', p_offering_id
            USING ERRCODE = 'CP011';
    END IF;

    RETURN QUERY
    WITH RECURSIVE weak AS (
        SELECT s.usn, s.co_id, s.pct
        FROM student_co_score_by_config s
        WHERE s.offering_id = p_offering_id AND s.config_id = v_cfg.config_id AND s.pct < v_cfg.target_pct
    ),
    upstream AS (
        SELECT d.co_id AS root, d.prereq_co_id AS up_co, 1 AS depth, d.strength / 3.0 AS path_strength,
               ARRAY[d.co_id, d.prereq_co_id] AS path
        FROM co_dependency d
        WHERE d.co_id IN (SELECT w.co_id FROM weak w)
        UNION ALL
        SELECT u.root, d.prereq_co_id, u.depth + 1, u.path_strength * d.strength / 3.0 * v_cfg.rc_depth_decay,
               u.path || d.prereq_co_id
        FROM upstream u
        JOIN co_dependency d ON d.co_id = u.up_co
        WHERE u.depth < v_cfg.rc_max_depth
          AND d.prereq_co_id <> ALL (u.path)
    ),
    best AS (
        SELECT DISTINCT ON (u.root, u.up_co) u.root, u.up_co, u.depth, u.path_strength
        FROM upstream u
        ORDER BY u.root, u.up_co, u.path_strength DESC, u.depth, u.path
    ),
    up_offering AS (                            -- earlier offerings of the upstream courses
        SELECT o.offering_id, o.academic_year, fn_term_start(o.academic_year, o.term) AS term_start,
               fn_result_config(o.offering_id) AS config_id
        FROM course_offering o
        WHERE o.course_id IN (SELECT co.course_id FROM course_outcome co WHERE co.co_id IN (SELECT b.up_co FROM best b))
          AND fn_term_start(o.academic_year, o.term) < v_start
    ),
    up_scores AS (                              -- each weak student's latest earlier score on an upstream CO
        SELECT DISTINCT ON (s.usn, s.co_id) s.usn, s.co_id, s.offering_id, s.pct, uo.academic_year, uo.config_id
        FROM student_co_score_by_config s
        JOIN up_offering uo ON uo.offering_id = s.offering_id AND uo.config_id = s.config_id
        WHERE s.co_id = ANY (ARRAY(SELECT DISTINCT b.up_co FROM best b))
          AND s.usn = ANY (ARRAY(SELECT DISTINCT w.usn FROM weak w))
          AND s.offering_id = ANY (ARRAY(SELECT offering_id FROM up_offering))
          AND s.config_id = ANY (ARRAY(SELECT DISTINCT config_id FROM up_offering))
        ORDER BY s.usn, s.co_id, uo.term_start DESC, s.offering_id
    )
    SELECT w.usn, w.co_id, round(w.pct, 1), v_cfg.target_pct::numeric,
           b.up_co, c.code::text, co.co_number, co.statement, b.depth, round(b.path_strength, 3),
           us.offering_id, us.academic_year, round(us.pct, 1), cfg.target_pct::numeric, us.pct < cfg.target_pct
    FROM weak w
    JOIN best b            ON b.root = w.co_id
    JOIN course_outcome co ON co.co_id = b.up_co
    JOIN course c          ON c.course_id = co.course_id
    LEFT JOIN up_scores us ON us.usn = w.usn AND us.co_id = b.up_co
    LEFT JOIN attainment_config cfg ON cfg.config_id = us.config_id
    ORDER BY w.usn, w.co_id, b.depth, b.path_strength DESC, b.up_co;
END $$;

