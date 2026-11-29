-- 004_engine.sql
-- The attainment engine: sp_compute_attainment computes one class's CO and PO attainment in one
-- transaction (official results, or a what-if scenario stored apart).
--   CP010 class not found   CP011 no rule version   CP012 papers missing or unlocked
--   CP013 CO not tested     CP014 bad scenario      42501 not allowed
--
-- Steps (for each CO of the course):
--   1. every paper of the class is locked
--   2. each student's CO score (003_scores.sql)
--   3. % of the class at or above target_pct
--   4. level 3/2/1/0 from the thresholds l3_pct/l2_pct/l1_pct
--   5. PO attainment = sum(CO-PO strength x CO level) / sum(strength)

-- Who may compute a class: the faculty member teaching it, or a maintenance login.
CREATE FUNCTION fn_can_manage_offering(p_offering_id int) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT fn_is_maintenance()
        OR EXISTS (SELECT 1 FROM course_offering
                   WHERE offering_id = p_offering_id AND faculty_id = fn_my_faculty())
$$;

-- The rules one computation applies to one class.
CREATE TYPE attainment_rules AS (
    offering_id     int,
    config_id       int,
    target_pct      numeric,
    l3_pct          numeric,
    l2_pct          numeric,
    l1_pct          numeric,
    co_target_level numeric
);

-- CO rows (steps 2-4) for any number of classes in one pass. pct_attained is NULL for a CO that no
-- question tests.
CREATE FUNCTION fn_co_attainment_calc(p_rules attainment_rules[])
RETURNS TABLE (offering_id int, co_id int, co_number smallint, students int, pct_attained numeric,
               level smallint)
LANGUAGE plpgsql STABLE AS $$
#variable_conflict use_column
DECLARE
    v_offerings int[] := ARRAY(SELECT r.offering_id FROM unnest(p_rules) r);
    v_configs   int[] := ARRAY(SELECT DISTINCT r.config_id FROM unnest(p_rules) r);
BEGIN
    RETURN QUERY
    WITH rules AS (
        SELECT * FROM unnest(p_rules)
    ),
    direct AS (
        SELECT s.offering_id, s.co_id,
               count(*)::int AS students,
               round(100.0 * count(*) FILTER (WHERE s.pct >= r.target_pct) / count(*), 2) AS pct_attained
        FROM rules r
        JOIN student_co_score_by_config s ON s.offering_id = r.offering_id AND s.config_id = r.config_id
        WHERE s.offering_id = ANY (v_offerings) AND s.config_id = ANY (v_configs)
        GROUP BY s.offering_id, s.co_id
    )
    SELECT r.offering_id, co.co_id, co.co_number,
           coalesce(d.students, 0),
           d.pct_attained,
           fn_level(d.pct_attained, r.l3_pct, r.l2_pct, r.l1_pct)
    FROM rules r
    JOIN course_offering o ON o.offering_id = r.offering_id
    JOIN course_outcome co ON co.course_id = o.course_id
    LEFT JOIN direct d ON d.offering_id = r.offering_id AND d.co_id = co.co_id;
END $$;

-- Stores the results for the given rules: official, or with p_scenario_id what-if only.
-- Not granted; the public procedures check permissions and take the locks first.
CREATE PROCEDURE sp_store_attainment(p_rules attainment_rules[], p_scenario_id int DEFAULT NULL)
LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
DECLARE
    v_offerings int[] := ARRAY(SELECT r.offering_id FROM unnest(p_rules) r);
    v_untested  text;
BEGIN
    DROP TABLE IF EXISTS _co_rows;
    CREATE TEMP TABLE _co_rows ON COMMIT DROP AS
    SELECT c.*, r.config_id
    FROM fn_co_attainment_calc(p_rules) c
    JOIN unnest(p_rules) r ON r.offering_id = c.offering_id;

    SELECT string_agg(format('CO%s', co_number), ', ' ORDER BY offering_id, co_number)
    INTO v_untested FROM _co_rows WHERE pct_attained IS NULL;
    IF v_untested IS NOT NULL THEN
        RAISE EXCEPTION 'No question tests % yet; tag a question to it first', v_untested
            USING ERRCODE = 'CP013';
    END IF;

    DROP TABLE IF EXISTS _po_rows;
    CREATE TEMP TABLE _po_rows ON COMMIT DROP AS
    SELECT c.offering_id, m.po_id, c.config_id,
           round(sum(m.strength * c.level) / sum(m.strength)::numeric, 2) AS attainment
    FROM _co_rows c JOIN co_po_map m ON m.co_id = c.co_id
    GROUP BY c.offering_id, m.po_id, c.config_id;

    IF p_scenario_id IS NOT NULL THEN
        DELETE FROM whatif_result WHERE scenario_id = p_scenario_id;
        INSERT INTO whatif_result (scenario_id, co_id, pct_attained, level)
        SELECT p_scenario_id, co_id, pct_attained, level FROM _co_rows;
        DELETE FROM whatif_po_result WHERE scenario_id = p_scenario_id;
        INSERT INTO whatif_po_result (scenario_id, po_id, attainment)
        SELECT p_scenario_id, po_id, attainment FROM _po_rows;
        RETURN;
    END IF;

    DELETE FROM po_attainment WHERE offering_id = ANY (v_offerings);
    DELETE FROM co_attainment WHERE offering_id = ANY (v_offerings);
    INSERT INTO co_attainment (offering_id, co_id, config_id, students, pct_attained, level)
    SELECT offering_id, co_id, config_id, students, pct_attained, level FROM _co_rows;
    INSERT INTO po_attainment (offering_id, po_id, config_id, attainment)
    SELECT offering_id, po_id, config_id, attainment FROM _po_rows;
END $$;

-- Compute one class. With p_scenario_id, a what-if run: the scenario's thresholds on top of its
-- base rule version, stored in whatif_result only. Official runs always use the rule version
-- valid for the class's term.
CREATE PROCEDURE sp_compute_attainment(p_offering_id int, p_scenario_id int DEFAULT NULL)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_off      course_offering%ROWTYPE;
    v_cfg      attainment_config%ROWTYPE;
    v_scn      whatif_scenario%ROWTYPE;
    v_config   int;
    v_total    int;
    v_unlocked int;
    v_rules    attainment_rules;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM course_offering WHERE offering_id = p_offering_id) THEN
        RAISE EXCEPTION 'Class % not found', p_offering_id USING ERRCODE = 'CP010';
    END IF;
    IF NOT fn_can_manage_offering(p_offering_id) THEN
        RAISE EXCEPTION 'Only the faculty member teaching this class can compute it' USING ERRCODE = '42501';
    END IF;
    PERFORM fn_trace('procedure', 'sp_compute_attainment', '',
                     jsonb_build_object('offering_id', p_offering_id, 'what_if', p_scenario_id IS NOT NULL));
    -- One run per class at a time.
    SELECT * INTO v_off FROM course_offering WHERE offering_id = p_offering_id FOR NO KEY UPDATE;

    IF p_scenario_id IS NULL THEN
        SELECT config_id INTO v_config FROM v_offering_config WHERE offering_id = p_offering_id;
    ELSE
        SELECT * INTO v_scn FROM whatif_scenario
        WHERE scenario_id = p_scenario_id AND offering_id = p_offering_id;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Scenario % is not for this class', p_scenario_id USING ERRCODE = 'CP014';
        END IF;
        v_config := v_scn.base_config_id;
    END IF;
    SELECT * INTO v_cfg FROM attainment_config WHERE config_id = v_config;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'No calculation rules apply to this class''s term' USING ERRCODE = 'CP011';
    END IF;
    IF p_scenario_id IS NULL THEN
        v_rules := ROW(p_offering_id, v_config, v_cfg.target_pct, v_cfg.l3_pct, v_cfg.l2_pct, v_cfg.l1_pct,
                       v_cfg.co_target_level);
    ELSE
        v_rules := ROW(p_offering_id, v_config, v_scn.target_pct, v_scn.l3_pct, v_scn.l2_pct, v_scn.l1_pct,
                       v_scn.co_target_level);
    END IF;

    -- 1. every paper locked; FOR SHARE keeps them so until commit
    SELECT count(*), count(*) FILTER (WHERE NOT a.locked) INTO v_total, v_unlocked
    FROM (SELECT locked FROM assessment WHERE offering_id = p_offering_id FOR SHARE) a;
    IF v_total = 0 THEN
        RAISE EXCEPTION 'This class has no marks yet' USING ERRCODE = 'CP012';
    END IF;
    IF v_unlocked > 0 THEN
        RAISE EXCEPTION 'Lock all marks first: % of % papers are not locked', v_unlocked, v_total
            USING ERRCODE = 'CP012';
    END IF;

    CALL sp_store_attainment(ARRAY[v_rules], p_scenario_id);
END $$;

-- Compute every finished class (SEE and EL locked, every paper locked), in one set-based pass.
-- A class part-way through the term is skipped: some of its COs are not tested yet. Maintenance
-- only (the data generator and the demo script use it).
CREATE PROCEDURE sp_compute_all()
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_rules attainment_rules[];
BEGIN
    IF NOT fn_is_maintenance() THEN
        RAISE EXCEPTION 'Maintenance only' USING ERRCODE = '42501';
    END IF;
    PERFORM 1 FROM assessment ORDER BY assessment_id FOR SHARE;
    SELECT array_agg(ROW(o.offering_id, c.config_id, c.target_pct, c.l3_pct, c.l2_pct, c.l1_pct,
                         c.co_target_level)::attainment_rules ORDER BY o.offering_id)
    INTO v_rules
    FROM course_offering o
    JOIN v_offering_config oc ON oc.offering_id = o.offering_id
    JOIN attainment_config c  ON c.config_id = oc.config_id
    WHERE EXISTS (SELECT 1 FROM assessment a WHERE a.offering_id = o.offering_id AND a.type = 'SEE')
      AND o.el_locked_at IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM assessment a WHERE a.offering_id = o.offering_id AND NOT a.locked);
    IF v_rules IS NOT NULL THEN
        CALL sp_store_attainment(v_rules);
    END IF;
END $$;
