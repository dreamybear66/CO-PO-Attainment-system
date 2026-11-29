"""The "How the system works" page: the schema, the rules the database enforces, the caller's recent
actions with what the database did for each, and the audit chain check.

Only this page shows how the software is built; the teacher's own screens never do.
"""

from api.jobs import audit

# Table -> group, as in 001_structure.sql.
GROUPS = {
    "structure": ("department", "program", "faculty", "app_user", "student", "course", "course_prerequisite",
                  "course_offering", "enrollment"),
    "outcomes": ("program_outcome", "course_outcome", "co_po_map", "co_dependency"),
    "marks": ("assessment", "assessment_question", "question_co_map", "student_question_mark", "evaluation",
              "unlock_log"),
    "results": ("attainment_config", "config_component_weight", "co_attainment", "po_attainment"),
    "innovation": ("whatif_scenario", "whatif_result", "whatif_po_result", "early_warning_run", "early_warning"),
    "integrity": ("audit_outbox", "audit_anchor", "db_activity"),
}
GROUP_OF = {t: g for g, tables in GROUPS.items() for t in tables}

# One line per rule the database enforces (002, 004-006).
PURPOSE = {
    "mark_guard": "Refuses a mark above the question's maximum, a mark for a student outside the class, "
                  "and any change to locked marks.",
    "evaluation_sync_insert": "Keeps the mark register (quiz and test totals per CIE, SEE total) in step with "
                              "the question marks.",
    "evaluation_sync_update": "Keeps the mark register in step when marks are corrected.",
    "evaluation_sync_delete": "Keeps the mark register in step when marks are removed.",
    "question_frozen": "Questions of a locked paper cannot be added, changed or removed.",
    "question_co_frozen": "CO tags of a locked paper's questions cannot change.",
    "question_co_scope": "A question can only be tagged with COs of its own course.",
    "question_weight_sum": "A question's CO weights must add up to 1 (checked at commit).",
    "component_weight_sum": "A rule version's quiz, test and SEE weights must add up to 100 (checked at commit).",
    "co_po_scope": "A CO can only map to POs of its course's programme.",
    "course_prerequisite_acyclic": "Course prerequisites may not form a loop.",
    "co_dependency_check": "A CO may only build on a CO of a prerequisite course, without loops.",
    "assessment_lock": "Locking needs every mark, CO tags and matching maxima; unlocking needs a reason "
                       "written in the same transaction and clears the class's results.",
    "enrollment_guard": "No student joins a class with locked marks; EL marks change only while unlocked and "
                        "never above the EL maximum.",
    "offering_guard": "EL locks only when every student has a mark; unlocking EL needs a reason; a class with "
                      "papers cannot move to another course, term or teacher.",
    "unlock_log_check": "An unlock reason can only be written for something that is locked.",
    "audit_row": "Copies every change (before and after) to the audit outbox, in the same transaction.",
    "audit_insert": "Copies every inserted row to the audit outbox, one statement at a time.",
    "audit_truncate": "Records that a whole table was emptied.",
    "sp_compute_attainment": "Computes one class's CO and PO attainment (or a what-if) in one transaction, "
                             "only when every paper is locked.",
    "sp_compute_all": "Computes every finished class at once (data loading only).",
    "fn_root_cause": "Ranks COs of earlier courses that are strongly linked to a weak CO.",
    "fn_student_root_cause": "For each student below target, their own earlier scores on the COs a weak CO builds on.",
    "fn_record_rejected": "Records a refused change (and the rule that refused it) after it rolled back.",
}
ROUTINES = ("sp_compute_attainment", "sp_compute_all", "fn_root_cause", "fn_student_root_cause", "fn_record_rejected")

COLUMNS_SQL = """
SELECT c.relname AS table_name, a.attname AS column_name, format_type(a.atttypid, a.atttypmod) AS type,
       NOT a.attnotnull AS nullable
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') AND c.relname = ANY(%s)
ORDER BY c.relname, a.attnum
"""
KEYS_SQL = """
SELECT k.contype, c.relname AS table_name, a.attname AS column_name, cardinality(k.conkey) AS width,
       fc.relname AS ref_table, fa.attname AS ref_column
FROM pg_constraint k
JOIN pg_class c ON c.oid = k.conrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
CROSS JOIN LATERAL unnest(k.conkey) WITH ORDINALITY AS kc(attnum, i)
JOIN pg_attribute a ON a.attrelid = k.conrelid AND a.attnum = kc.attnum
LEFT JOIN pg_class fc ON fc.oid = k.confrelid
LEFT JOIN pg_attribute fa ON fa.attrelid = k.confrelid AND fa.attnum = k.confkey[kc.i]
WHERE n.nspname = 'public' AND k.contype IN ('p', 'u', 'f') AND c.relname = ANY(%s)
"""
ROWS_SQL = "SELECT relname AS table_name, n_live_tup AS rows FROM pg_stat_user_tables WHERE schemaname = 'public'"


def schema(conn) -> dict:
    tables = list(GROUP_OF)
    keys = conn.execute(KEYS_SQL, (tables,)).fetchall()
    pk = {(k["table_name"], k["column_name"]) for k in keys if k["contype"] == "p"}
    alone_unique = {(k["table_name"], k["column_name"]) for k in keys if k["contype"] in "pu" and k["width"] == 1}
    fk = {(k["table_name"], k["column_name"]): k for k in keys if k["contype"] == "f"}
    rows = {r["table_name"]: r["rows"] for r in conn.execute(ROWS_SQL)}
    out: dict[str, dict] = {}
    for c in conn.execute(COLUMNS_SQL, (tables,)):
        t = out.setdefault(c["table_name"], {"name": c["table_name"], "group": GROUP_OF[c["table_name"]],
                                             "columns": [], "rows": rows.get(c["table_name"], 0)})
        ref = fk.get((c["table_name"], c["column_name"]))
        t["columns"].append({"name": c["column_name"], "type": c["type"],
                             "pk": (c["table_name"], c["column_name"]) in pk,
                             "fk": f"{ref['ref_table']}.{ref['ref_column']}" if ref else None,
                             "nullable": c["nullable"]})
    relationships = [{"from": f"{t}.{col}", "to": f"{k['ref_table']}.{k['ref_column']}", "label": col,
                      "cardinality": "one-to-one" if (t, col) in alone_unique else "many-to-one"}
                     for (t, col), k in sorted(fk.items())]
    order = {t: i for i, t in enumerate(tables)}
    return {"tables": sorted(out.values(), key=lambda t: order[t["name"]]), "relationships": relationships}


def activity(conn, limit: int) -> list[dict]:
    return conn.execute("SELECT txid, ts, action, detail, steps, changes FROM fn_my_activity(%s)", (limit,)).fetchall()


TIMING = {2: "BEFORE", 64: "INSTEAD OF"}
EVENTS = ((4, "INSERT"), (16, "UPDATE"), (8, "DELETE"), (32, "TRUNCATE"))
TRIGGERS_SQL = """
SELECT t.tgname AS name, c.relname AS table_name, t.tgtype::int AS tgtype
FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND NOT t.tgisinternal
ORDER BY t.tgname, c.relname
"""


def _timing(tgtype: int) -> str:
    when = next((label for bit, label in TIMING.items() if tgtype & bit), "AFTER")
    return f"{when} {'ROW' if tgtype & 1 else 'STATEMENT'}"


def triggers(conn) -> list[dict]:
    """The database's rules, one line each. The audit triggers sit on many tables: one row each."""
    grouped: dict[str, dict] = {}
    for r in conn.execute(TRIGGERS_SQL):
        item = grouped.setdefault(r["name"], {"name": r["name"], "tables": [], "timing": _timing(r["tgtype"]),
                                              "events": " OR ".join(e for bit, e in EVENTS if r["tgtype"] & bit),
                                              "purpose": PURPOSE.get(r["name"], "")})
        item["tables"].append(r["table_name"])
    out = []
    for item in grouped.values():
        tables = item.pop("tables")
        item["table"] = tables[0] if len(tables) == 1 else f"{len(tables)} tables"
        out.append(item)
    out.sort(key=lambda t: (t["name"].startswith("audit_"), t["name"]))
    out += [{"name": r, "table": "", "timing": "on call", "events": "CALL" if r.startswith("sp_") else "SELECT",
             "purpose": PURPOSE[r]} for r in ROUTINES]
    return out


def audit_check(owner_conn, mongo) -> dict:
    """Move pending changes into the MongoDB chain, then verify the whole chain against PostgreSQL."""
    try:
        audit.drain_outbox(owner_conn, mongo)
    except audit.ChainError:
        pass                    # the chain no longer matches PostgreSQL; verify says where
    result = audit.verify(owner_conn, mongo)
    seq, head_hash = audit.head(mongo)
    anchors = owner_conn.execute("SELECT seq, head_hash, anchored_at FROM audit_anchor "
                                 "ORDER BY anchor_id DESC LIMIT 10").fetchall()
    pending = owner_conn.execute("SELECT count(*) AS n FROM audit_outbox WHERE sent_at IS NULL").fetchone()["n"]
    return {"ok": result["ok"], "checked": result["checked"], "head": {"seq": seq, "hash": head_hash},
            "anchors": anchors, "pending": pending, "first_bad_seq": result["first_broken_seq"],
            "reason": result["reason"]}
