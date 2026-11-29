-- 003_scores.sql
-- Student-level scores. Views are security_invoker, so row-level security of the caller applies.
--
-- How a student's CO score is worked out:
--   1. Each CIE (quiz n + test n) gets a percentage; the student keeps the best cie_best_of (2)
--      of their CIEs, ties to the earlier CIE. Marks of a dropped CIE are left out.
--   2. Per CO and part (quiz, test, SEE): CO-weighted marks / CO-weighted maximum x 100.
--   3. CO score = weighted average of the parts that test the CO (quiz 20, test 30, SEE 50).
-- EL is never part of a CO score; it counts only in the final total.

-- Rule versions are matched on the first day of the class's term:
-- odd term of 'YYYY-YY' starts 1 Aug YYYY, even term starts 1 Jan YYYY+1.
CREATE FUNCTION fn_term_start(p_academic_year text, p_term text) RETURNS date
LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE p_term
        WHEN 'odd'  THEN make_date(left(p_academic_year, 4)::int, 8, 1)
        ELSE             make_date(left(p_academic_year, 4)::int + 1, 1, 1)
    END
$$;

-- The rule version valid for each class's term. LATERAL ... LIMIT 1 keeps the planner's estimate
-- right; the EXCLUDE constraint guarantees at most one match anyway.
CREATE VIEW v_offering_config WITH (security_invoker = true) AS
SELECT o.offering_id, c.config_id
FROM course_offering o
JOIN course cr ON cr.course_id = o.course_id
CROSS JOIN LATERAL (
    SELECT ac.config_id
    FROM attainment_config ac
    WHERE ac.program_id = cr.program_id
      AND daterange(ac.valid_from, ac.valid_to) @> fn_term_start(o.academic_year, o.term)
    LIMIT 1
) c;

-- Per student, CO, part and CIE: CO-weighted marks and maximum. A question's CO weights add up to
-- 1, so summing one CIE's rows over its COs gives its plain marks and maximum.
CREATE VIEW student_co_marks WITH (security_invoker = true) AS
SELECT e.usn,
       e.offering_id,
       qcm.co_id,
       a.type AS component,
       a.cie_no,
       sum(coalesce(sqm.marks_obtained, 0) * qcm.weight) AS got,
       sum(aq.max_marks * qcm.weight)                     AS max
FROM student_question_mark sqm
JOIN enrollment e           ON e.enrollment_id = sqm.enrollment_id
JOIN assessment_question aq ON aq.question_id  = sqm.question_id
JOIN assessment a           ON a.assessment_id = aq.assessment_id
JOIN question_co_map qcm    ON qcm.question_id = sqm.question_id
GROUP BY e.usn, e.offering_id, qcm.co_id, a.type, a.cie_no;

-- Steps 1-2: per student, CO and part, over the student's kept CIEs only. Window functions are
-- partitioned by class and student, so a filter on offering_id still reaches the base tables.
CREATE VIEW student_component_co_pct WITH (security_invoker = true) AS
SELECT k.usn,
       k.offering_id,
       k.co_id,
       k.component,
       100.0 * sum(k.got) / nullif(sum(k.max), 0) AS pct
FROM (
    SELECT c.*,
           dense_rank() OVER (PARTITION BY c.offering_id, c.usn
                              ORDER BY c.cie_no IS NULL, c.cie_got / c.cie_max DESC, c.cie_no) AS cie_place
    FROM (
        SELECT m.*,
               sum(m.got) OVER (PARTITION BY m.offering_id, m.usn, m.cie_no) AS cie_got,
               sum(m.max) OVER (PARTITION BY m.offering_id, m.usn, m.cie_no) AS cie_max
        FROM student_co_marks m
    ) c
) k
LEFT JOIN v_offering_config oc ON oc.offering_id = k.offering_id
LEFT JOIN attainment_config ac ON ac.config_id = oc.config_id
WHERE k.cie_no IS NULL OR k.cie_place <= coalesce(ac.cie_best_of, k.cie_place)
GROUP BY k.usn, k.offering_id, k.co_id, k.component;

-- The rule versions a class is scored under: its own, the base of any what-if scenario on it, and
-- the one its official results used. Scoring only these keeps the view below fast.
CREATE VIEW v_scoring_config WITH (security_invoker = true) AS
SELECT offering_id, config_id FROM v_offering_config
UNION
SELECT offering_id, base_config_id FROM whatif_scenario
UNION
SELECT DISTINCT offering_id, config_id FROM co_attainment;

-- Step 3, per applicable rule version: sum(weight x part %) / sum(weight) over the parts that test
-- the CO. The only copy of the formula: the engine, root cause and early warning all read it.
CREATE VIEW student_co_score_by_config WITH (security_invoker = true) AS
SELECT s.usn,
       s.offering_id,
       s.co_id,
       w.config_id,
       sum(w.weight_pct * s.pct) / sum(w.weight_pct) AS pct
FROM student_component_co_pct s
JOIN v_scoring_config k        ON k.offering_id = s.offering_id
JOIN config_component_weight w ON w.config_id = k.config_id AND w.component = s.component
GROUP BY s.usn, s.offering_id, s.co_id, w.config_id;

-- Step 3 with each class's own rule version.
CREATE VIEW student_co_score WITH (security_invoker = true) AS
SELECT s.usn, s.offering_id, s.co_id, s.pct
FROM student_co_score_by_config s
JOIN v_offering_config oc ON oc.offering_id = s.offering_id AND oc.config_id = s.config_id;

-- Level from a percentage and the three thresholds.
CREATE FUNCTION fn_level(p_pct numeric, p_l3 numeric, p_l2 numeric, p_l1 numeric) RETURNS smallint
LANGUAGE sql IMMUTABLE AS $$
    SELECT (CASE WHEN p_pct >= p_l3 THEN 3
                 WHEN p_pct >= p_l2 THEN 2
                 WHEN p_pct >= p_l1 THEN 1
                 ELSE 0 END)::smallint
$$;

-- ---------------------------------------------------------------- the mark register

-- Per student and CIE, from the EVALUATION register: quiz + test marks out of the maxima of the
-- parts that have marks, the percentage, the place among the student's CIEs and whether it is
-- kept. Ranks exactly like student_component_co_pct (tested to agree).
CREATE VIEW student_cie_result WITH (security_invoker = true) AS
SELECT r.offering_id,
       r.usn,
       r.cie_no,
       r.quiz_marks,
       r.test_marks,
       r.got,
       r.max,
       round(100.0 * r.got / r.max, 2) AS pct,
       r.place::int AS place,
       r.place <= coalesce(ac.cie_best_of, r.place) AS kept
FROM (
    SELECT x.*,
           row_number() OVER (PARTITION BY x.offering_id, x.usn ORDER BY x.got / x.max DESC, x.cie_no) AS place
    FROM (
        SELECT e.offering_id, e.usn, ev.cie_no, ev.quiz_marks, ev.test_marks,
               coalesce(ev.quiz_marks, 0) + coalesce(ev.test_marks, 0) AS got,
               coalesce(CASE WHEN ev.quiz_marks IS NOT NULL THEN q.max_marks END, 0)
             + coalesce(CASE WHEN ev.test_marks IS NOT NULL THEN t.max_marks END, 0) AS max
        FROM evaluation ev
        JOIN enrollment e      ON e.enrollment_id = ev.enrollment_id
        LEFT JOIN assessment q ON q.offering_id = e.offering_id AND q.type = 'QUIZ' AND q.cie_no = ev.cie_no
        LEFT JOIN assessment t ON t.offering_id = e.offering_id AND t.type = 'TEST' AND t.cie_no = ev.cie_no
    ) x
    WHERE x.max > 0
) r
LEFT JOIN v_offering_config oc ON oc.offering_id = r.offering_id
LEFT JOIN attainment_config ac ON ac.config_id = oc.config_id;

-- Final total per student, out of 100: average % of the kept CIEs x total_cie_weight
-- + EL / EL maximum x total_el_weight + SEE / SEE maximum x total_see_weight. While the term runs,
-- only the parts with marks count: out_of is the sum of their weights. AB counts as 0.
CREATE VIEW student_final_marks WITH (security_invoker = true) AS
SELECT e.offering_id,
       e.usn,
       c.cie1_pct, c.cie2_pct, c.cie3_pct,
       coalesce(c.cies, 0) AS cies,
       coalesce(c.dropped_cies, '{}') AS dropped_cies,
       c.cie_pct,
       CASE WHEN e.el_absent THEN 0 ELSE e.el_marks END AS el_got,
       CASE WHEN e.el_marks IS NOT NULL OR e.el_absent THEN o.el_max END AS el_max,
       e.see_marks AS see_got,
       CASE WHEN e.see_marks IS NOT NULL THEN s.max_marks END AS see_max,
       ac.total_cie_weight, ac.total_el_weight, ac.total_see_weight,
       round(coalesce(c.cie_pct / 100.0 * ac.total_cie_weight, 0)
             + CASE WHEN e.el_marks IS NOT NULL OR e.el_absent
                    THEN coalesce(e.el_marks, 0) / o.el_max * ac.total_el_weight ELSE 0 END
             + coalesce(e.see_marks / s.max_marks * ac.total_see_weight, 0), 2) AS total,
       (CASE WHEN c.cie_pct IS NOT NULL THEN ac.total_cie_weight ELSE 0 END
        + CASE WHEN e.el_marks IS NOT NULL OR e.el_absent THEN ac.total_el_weight ELSE 0 END
        + CASE WHEN e.see_marks IS NOT NULL THEN ac.total_see_weight ELSE 0 END)::numeric AS out_of
FROM enrollment e
JOIN course_offering o         ON o.offering_id = e.offering_id
LEFT JOIN assessment s         ON s.offering_id = e.offering_id AND s.type = 'SEE'
LEFT JOIN v_offering_config oc ON oc.offering_id = e.offering_id
LEFT JOIN attainment_config ac ON ac.config_id = oc.config_id
LEFT JOIN (
    SELECT r.offering_id, r.usn,
           max(r.pct) FILTER (WHERE r.cie_no = 1) AS cie1_pct,
           max(r.pct) FILTER (WHERE r.cie_no = 2) AS cie2_pct,
           max(r.pct) FILTER (WHERE r.cie_no = 3) AS cie3_pct,
           count(*)::int AS cies,
           array_agg(r.cie_no ORDER BY r.cie_no) FILTER (WHERE NOT r.kept) AS dropped_cies,
           avg(r.pct) FILTER (WHERE r.kept) AS cie_pct
    FROM student_cie_result r
    GROUP BY r.offering_id, r.usn
) c ON c.offering_id = e.offering_id AND c.usn = e.usn;
