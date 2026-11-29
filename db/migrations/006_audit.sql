-- 006_audit.sql
-- Tamper-evident audit trail and the "How the system works" activity feed.
--
-- Audited changes are written to audit_outbox in the same transaction as the change, so nothing is
-- lost if MongoDB is down. A worker (api/jobs/audit.py) moves them into the MongoDB audit_log,
-- where each entry's SHA-256 hash covers the previous one; the chain head is copied daily into
-- audit_anchor, so any rewrite of MongoDB history is detected.

CREATE FUNCTION fn_audit_key(p_row jsonb, p_cols text[]) RETURNS jsonb
LANGUAGE sql IMMUTABLE AS $$
    SELECT jsonb_object_agg(c, p_row -> c) FROM unnest(p_cols) AS c
$$;

-- Row image as stored in the chain. Password hashes never leave PostgreSQL.
CREATE FUNCTION fn_audit_image(p_row jsonb, p_before jsonb DEFAULT NULL) RETURNS jsonb
LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE WHEN p_row ? 'password_hash' THEN
               jsonb_set(p_row, '{password_hash}',
                         CASE WHEN p_before ? 'password_hash'
                                   AND p_before -> 'password_hash' IS DISTINCT FROM p_row -> 'password_hash'
                              THEN '"[changed]"' ELSE '"[redacted]"' END::jsonb)
           ELSE p_row END
$$;

-- Row-level, for UPDATE and DELETE. Trigger arguments name the key columns.
CREATE FUNCTION trg_audit_row() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_old jsonb := CASE WHEN TG_OP <> 'INSERT' THEN to_jsonb(OLD) END;
    v_new jsonb := CASE WHEN TG_OP <> 'DELETE' THEN to_jsonb(NEW) END;
BEGIN
    IF TG_OP = 'UPDATE' AND v_old = v_new THEN
        RETURN NULL;
    END IF;
    INSERT INTO audit_outbox (app_user, table_name, op, key, before, after)
    VALUES (fn_audit_user(), TG_TABLE_NAME, TG_OP, fn_audit_key(coalesce(v_new, v_old), TG_ARGV),
            fn_audit_image(v_old), fn_audit_image(v_new, v_old));
    RETURN NULL;
END $$;

-- Statement-level with a transition table, for INSERT: a whole class's marks in one statement.
CREATE FUNCTION trg_audit_insert() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    INSERT INTO audit_outbox (app_user, table_name, op, key, before, after)
    SELECT fn_audit_user(), TG_TABLE_NAME, 'INSERT', fn_audit_key(to_jsonb(n), TG_ARGV), NULL,
           fn_audit_image(to_jsonb(n))
    FROM new_rows n;
    RETURN NULL;
END $$;

CREATE FUNCTION trg_audit_truncate() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    INSERT INTO audit_outbox (app_user, table_name, op, key)
    VALUES (fn_audit_user(), TG_TABLE_NAME, 'TRUNCATE', '{}');
    RETURN NULL;
END $$;

-- Audited: marks and the register, how marks map to outcomes, the class lists, rules, results,
-- unlock reasons, logins and early-warning runs.
DO $$
DECLARE
    t record;
    v_keys text;
BEGIN
    FOR t IN SELECT * FROM (VALUES
        ('course_offering',         'offering_id'),
        ('enrollment',              'enrollment_id'),
        ('student',                 'usn'),
        ('course_outcome',          'co_id'),
        ('co_po_map',               'co_id, po_id'),
        ('co_dependency',           'co_id, prereq_co_id'),
        ('assessment',              'assessment_id'),
        ('assessment_question',     'question_id'),
        ('question_co_map',         'question_id, co_id'),
        ('student_question_mark',   'enrollment_id, question_id'),
        ('evaluation',              'enrollment_id, cie_no'),
        ('unlock_log',              'unlock_id'),
        ('attainment_config',       'config_id'),
        ('config_component_weight', 'config_id, component'),
        ('co_attainment',           'offering_id, co_id'),
        ('po_attainment',           'offering_id, po_id'),
        ('whatif_scenario',         'scenario_id'),
        ('early_warning_run',       'offering_id'),
        ('app_user',                'user_id')
    ) AS v(tbl, keys)
    LOOP
        v_keys := (SELECT string_agg(quote_literal(trim(k)), ', ') FROM unnest(string_to_array(t.keys, ',')) k);
        EXECUTE format('CREATE TRIGGER audit_row AFTER UPDATE OR DELETE ON %I '
                       'FOR EACH ROW EXECUTE FUNCTION trg_audit_row(%s)', t.tbl, v_keys);
        EXECUTE format('CREATE TRIGGER audit_insert AFTER INSERT ON %I REFERENCING NEW TABLE AS new_rows '
                       'FOR EACH STATEMENT EXECUTE FUNCTION trg_audit_insert(%s)', t.tbl, v_keys);
        EXECUTE format('CREATE TRIGGER audit_truncate AFTER TRUNCATE ON %I '
                       'FOR EACH STATEMENT EXECUTE FUNCTION trg_audit_truncate()', t.tbl);
    END LOOP;
END $$;

CREATE INDEX audit_outbox_pending_idx ON audit_outbox (outbox_id) WHERE sent_at IS NULL;
CREATE INDEX audit_outbox_txid_idx    ON audit_outbox (txid);

-- ---------------------------------------------------------------- rejected writes

-- A write a trigger refused rolls back with its transaction, so the API records the attempt
-- afterwards in a transaction of its own: a DENIED audit entry and, for the activity feed, the
-- action label plus the check that refused it.
CREATE FUNCTION fn_record_rejected(p_action text, p_table text, p_key jsonb, p_detail jsonb)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    IF fn_my_faculty() IS NULL AND NOT fn_is_maintenance() THEN
        RAISE EXCEPTION 'Not allowed to record rejected writes' USING ERRCODE = '42501';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger
                   WHERE tgrelid = to_regclass('public.' || quote_ident(p_table)) AND tgname = 'audit_row') THEN
        RAISE EXCEPTION '% is not an audited table', p_table USING ERRCODE = '22023';
    END IF;
    IF jsonb_typeof(p_key) IS DISTINCT FROM 'object' OR jsonb_typeof(p_detail) IS DISTINCT FROM 'object' THEN
        RAISE EXCEPTION 'Key and detail must be JSON objects' USING ERRCODE = '22023';
    END IF;
    INSERT INTO audit_outbox (app_user, table_name, op, key, after)
    VALUES (fn_audit_user(), p_table, 'DENIED', p_key, p_detail);
    PERFORM fn_trace('action', p_action);
    PERFORM fn_trace('rejected', coalesce(p_detail ->> 'by', 'check'), p_table, p_detail);
END $$;

-- ---------------------------------------------------------------- activity feed

-- The signed-in faculty member's recent actions, newest first, each with what the database did:
--   steps    triggers and procedures that ran (and how often), or the check that refused it
--   changes  per table and operation: rows changed, one sample row, and the place of the last
--            one in the MongoDB hash chain once the audit worker has moved it
CREATE FUNCTION fn_my_activity(p_limit int DEFAULT 20)
RETURNS TABLE (txid bigint, ts timestamptz, action text, detail jsonb, steps jsonb, changes jsonb)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    WITH actions AS (
        SELECT a.txid, a.ts, a.name, a.detail
        FROM db_activity a
        WHERE a.kind = 'action' AND a.app_user = fn_audit_user()
        ORDER BY a.activity_id DESC
        LIMIT greatest(1, least(p_limit, 100))
    )
    SELECT x.txid, x.ts, x.name, x.detail,
           coalesce((SELECT jsonb_agg(jsonb_build_object('kind', d.kind, 'name', d.name, 'table', d.table_name,
                                                         'runs', d.runs, 'detail', d.detail)
                                      ORDER BY d.activity_id)
                     FROM db_activity d WHERE d.txid = x.txid AND d.kind <> 'action'), '[]'),
           coalesce((SELECT jsonb_agg(jsonb_build_object('table', c.table_name, 'op', c.op, 'rows', c.n,
                                                         'sample', c.sample, 'chain_seq', c.chain_seq,
                                                         'chain_hash', c.chain_hash)
                                      ORDER BY c.first_id)
                     FROM (SELECT o.table_name, o.op, count(*) AS n, min(o.outbox_id) AS first_id,
                                  max(o.chain_seq) AS chain_seq,
                                  (array_agg(o.chain_hash ORDER BY o.chain_seq DESC NULLS LAST))[1] AS chain_hash,
                                  (jsonb_agg(jsonb_build_object('key', o.key, 'before', o.before, 'after', o.after)
                                             ORDER BY o.outbox_id) -> 0) AS sample
                           FROM audit_outbox o WHERE o.txid = x.txid
                           GROUP BY o.table_name, o.op) c), '[]')
    FROM actions x
    ORDER BY x.ts DESC
$$;
