-- 001_structure.sql
-- Faculty-only CO-PO Attainment Management System: the tables (design of 29 Nov 2026).
--
-- Who uses it: faculty members only. Each one signs in, adds their own course offerings and class
-- lists, scans each sitting's answer sheets, locks the marks and computes CO and PO attainment.
-- There are no student, HOD, coordinator or admin logins, no surveys and no indirect attainment.
--
-- Groups (as in the synopsis):
--   Academic structure  department, program, faculty, app_user, student, course,
--                       course_prerequisite, course_offering, enrollment
--   Outcomes            program_outcome, course_outcome, co_po_map, co_dependency
--   Assessment, marks   assessment, assessment_question, question_co_map, student_question_mark,
--                       evaluation, unlock_log
--   Rules and results   attainment_config, config_component_weight, co_attainment, po_attainment
--   Innovation          whatif_scenario, whatif_result, whatif_po_result, early_warning_run,
--                       early_warning
--   Integrity           audit_outbox, audit_anchor, db_activity
-- The audit trail itself lives in MongoDB (audit_log), hash-chained; see 006_audit.sql.

-- btree_gist backs the attainment_config EXCLUDE constraint. scripts/setup_db.py installs it as
-- superuser into its own schema, which `migrate --reset` (DROP SCHEMA public) does not touch.
CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS btree_gist SCHEMA extensions;

-- ---------------------------------------------------------------- value domains

CREATE DOMAIN pct_0_100      AS numeric(5,2) CHECK (VALUE BETWEEN 0 AND 100);  -- percentages, weights
CREATE DOMAIN level_0_3      AS smallint     CHECK (VALUE BETWEEN 0 AND 3);    -- attainment level
CREATE DOMAIN attainment_0_3 AS numeric(4,2) CHECK (VALUE BETWEEN 0 AND 3);    -- weighted level, targets
CREATE DOMAIN marks          AS numeric(6,2) CHECK (VALUE >= 0);

-- ---------------------------------------------------------------- academic structure

CREATE TABLE department (
    dept_id   serial PRIMARY KEY,
    name      text NOT NULL UNIQUE
);

CREATE TABLE program (
    program_id serial PRIMARY KEY,
    dept_id    int  NOT NULL REFERENCES department,
    name       text NOT NULL,
    degree     text NOT NULL,
    UNIQUE (dept_id, name)
);

CREATE TABLE faculty (
    faculty_id  serial PRIMARY KEY,
    dept_id     int  NOT NULL REFERENCES department,
    name        text NOT NULL,
    designation text NOT NULL DEFAULT 'Assistant Professor',
    email       text NOT NULL UNIQUE CHECK (email ~ '^[^@\s]+@[^@\s]+$')
);

-- One login per faculty member; every login is a faculty member.
CREATE TABLE app_user (
    user_id       serial PRIMARY KEY,
    username      text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    faculty_id    int  NOT NULL UNIQUE REFERENCES faculty
);

-- A student reaches courses only through enrollment (the guide removed PROGRAM -ADMITS- STUDENT).
CREATE TABLE student (
    usn            varchar(12) PRIMARY KEY CHECK (usn ~ '^[0-9A-Z]{6,12}$'),
    name           text NOT NULL CHECK (length(trim(name)) > 0),
    admission_year int  NOT NULL CHECK (admission_year BETWEEN 2000 AND 2100)
);

CREATE TABLE course (
    course_id  serial PRIMARY KEY,
    code       text NOT NULL UNIQUE CHECK (code ~ '^[A-Z0-9]{4,10}$'),
    title      text NOT NULL,
    credits    numeric(3,1) NOT NULL CHECK (credits > 0),
    semester   smallint NOT NULL CHECK (semester BETWEEN 1 AND 8),
    program_id int NOT NULL REFERENCES program
);

CREATE TABLE course_prerequisite (
    course_id        int NOT NULL REFERENCES course,
    prereq_course_id int NOT NULL REFERENCES course,
    PRIMARY KEY (course_id, prereq_course_id),
    CHECK (course_id <> prereq_course_id)
);

-- One class: a course taught by one faculty member to one section in one term.
-- el_max: the experiential-learning (EL) maximum the faculty member sets; EL is one mark per
-- student, counted only in the final total. el_locked_at: EL marks are locked like assessments.
CREATE TABLE course_offering (
    offering_id   serial PRIMARY KEY,
    course_id     int  NOT NULL REFERENCES course,
    academic_year text NOT NULL CHECK (academic_year ~ '^\d{4}-\d{2}$'),
    term          text NOT NULL CHECK (term IN ('odd', 'even')),
    faculty_id    int  NOT NULL REFERENCES faculty,
    section       char(1) NOT NULL CHECK (section ~ '^[A-Z]$'),
    el_max        marks NOT NULL DEFAULT 20 CHECK (el_max > 0),
    el_locked_at  timestamptz,
    UNIQUE (course_id, academic_year, term, section)
);

-- el_marks: typed by the faculty member (NULL = not entered yet; el_absent = AB, counts 0).
-- see_marks: the student's SEE total, kept in step with the scanned SEE marks by a trigger.
CREATE TABLE enrollment (
    enrollment_id serial PRIMARY KEY,
    offering_id   int NOT NULL REFERENCES course_offering,
    usn           varchar(12) NOT NULL REFERENCES student,
    el_marks      marks,
    el_absent     boolean NOT NULL DEFAULT false,
    see_marks     marks,
    UNIQUE (offering_id, usn),
    CHECK (NOT (el_absent AND el_marks IS NOT NULL))
);

-- ---------------------------------------------------------------- outcomes

-- Programme outcomes are fixed for the programme (loaded once, read-only in the app).
CREATE TABLE program_outcome (
    po_id      serial PRIMARY KEY,
    program_id int  NOT NULL REFERENCES program,
    code       text NOT NULL,
    type       text NOT NULL CHECK (type IN ('PO', 'PSO')),
    statement  text NOT NULL,
    UNIQUE (program_id, code)
);

CREATE TABLE course_outcome (
    co_id       serial PRIMARY KEY,
    course_id   int  NOT NULL REFERENCES course,
    co_number   smallint NOT NULL CHECK (co_number BETWEEN 1 AND 9),
    statement   text NOT NULL CHECK (length(trim(statement)) > 0),
    bloom_level smallint NOT NULL CHECK (bloom_level BETWEEN 1 AND 6),
    UNIQUE (course_id, co_number)
);

CREATE TABLE co_po_map (
    co_id    int NOT NULL REFERENCES course_outcome ON DELETE CASCADE,
    po_id    int NOT NULL REFERENCES program_outcome,
    strength smallint NOT NULL CHECK (strength BETWEEN 1 AND 3),
    PRIMARY KEY (co_id, po_id)
);

-- "CO depends on a CO of a prerequisite course": the graph root-cause analysis walks.
CREATE TABLE co_dependency (
    co_id        int NOT NULL REFERENCES course_outcome ON DELETE CASCADE,
    prereq_co_id int NOT NULL REFERENCES course_outcome,
    strength     smallint NOT NULL CHECK (strength BETWEEN 1 AND 3),
    PRIMARY KEY (co_id, prereq_co_id),
    CHECK (co_id <> prereq_co_id)
);

-- ---------------------------------------------------------------- assessment and marks

-- CIE n = Quiz n (Part A of the paper) + Test n (Part B), scanned together; SEE is one paper.
CREATE TYPE assessment_type AS ENUM ('QUIZ', 'TEST', 'SEE');

CREATE TABLE assessment (
    assessment_id serial PRIMARY KEY,
    offering_id   int  NOT NULL REFERENCES course_offering,
    type          assessment_type NOT NULL,
    cie_no        smallint CHECK (cie_no BETWEEN 1 AND 3),
    name          text NOT NULL,
    max_marks     marks NOT NULL CHECK (max_marks > 0),
    locked        boolean NOT NULL DEFAULT false,
    locked_at     timestamptz,
    UNIQUE (offering_id, name),
    UNIQUE NULLS NOT DISTINCT (offering_id, type, cie_no),
    CHECK ((type = 'SEE') = (cie_no IS NULL)),
    CHECK (locked = (locked_at IS NOT NULL))
);

CREATE TABLE assessment_question (
    question_id   serial PRIMARY KEY,
    assessment_id int  NOT NULL REFERENCES assessment ON DELETE CASCADE,
    q_no          text NOT NULL CHECK (q_no ~ '^Q\d{1,2}[a-z]?$'),
    max_marks     marks NOT NULL CHECK (max_marks > 0),
    bloom_level   smallint CHECK (bloom_level BETWEEN 1 AND 6),
    UNIQUE (assessment_id, q_no)
);

-- Which CO(s) a question tests; a question's weights add up to 1.
CREATE TABLE question_co_map (
    question_id int NOT NULL REFERENCES assessment_question ON DELETE CASCADE,
    co_id       int NOT NULL REFERENCES course_outcome,
    weight      numeric(4,3) NOT NULL CHECK (weight > 0 AND weight <= 1),
    PRIMARY KEY (question_id, co_id)
);

-- One row per student per question. Absent: is_absent = true, marks NULL, counted as 0.
CREATE TABLE student_question_mark (
    enrollment_id  int NOT NULL REFERENCES enrollment ON DELETE CASCADE,
    question_id    int NOT NULL REFERENCES assessment_question ON DELETE CASCADE,
    marks_obtained marks,
    is_absent      boolean NOT NULL DEFAULT false,
    PRIMARY KEY (enrollment_id, question_id),
    CHECK (is_absent = (marks_obtained IS NULL))
);

-- The faculty member's mark register (the guide's EVALUATION entity): per student and CIE, the
-- quiz and test totals. Never written by hand: a trigger on student_question_mark keeps it in step.
-- NULL = that part has no marks yet.
CREATE TABLE evaluation (
    enrollment_id int NOT NULL REFERENCES enrollment ON DELETE CASCADE,
    cie_no        smallint NOT NULL CHECK (cie_no BETWEEN 1 AND 3),
    quiz_marks    marks,
    test_marks    marks,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (enrollment_id, cie_no),
    CHECK (quiz_marks IS NOT NULL OR test_marks IS NOT NULL)
);

-- A faculty member may unlock their own locked marks, giving a reason. The unlock is allowed only
-- in the transaction that wrote this row (txid), so every unlock has its reason on record.
-- what: the locked part (QUIZ, TEST or SEE through assessment_id, or EL for the whole offering).
CREATE TABLE unlock_log (
    unlock_id     serial PRIMARY KEY,
    offering_id   int  NOT NULL REFERENCES course_offering,
    assessment_id int  REFERENCES assessment ON DELETE SET NULL,
    what          text NOT NULL CHECK (what IN ('QUIZ', 'TEST', 'SEE', 'EL')),
    reason        text NOT NULL CHECK (length(trim(reason)) >= 5),
    faculty_id    int  NOT NULL REFERENCES faculty,
    txid          bigint NOT NULL DEFAULT txid_current(),
    unlocked_at   timestamptz NOT NULL DEFAULT now(),
    CHECK (what <> 'EL' OR assessment_id IS NULL)
);

-- ---------------------------------------------------------------- rules (fixed, versioned)

-- The calculation rules every course uses. Fixed for faculty (read-only in the app) but versioned:
-- a new version gets a new row with its own validity, and results keep the version they used.
-- Validity ranges of one programme may not overlap (checked at commit).
CREATE TABLE attainment_config (
    config_id             serial PRIMARY KEY,
    program_id            int  NOT NULL REFERENCES program,
    target_pct            pct_0_100      NOT NULL,   -- a student attains a CO at this % or more
    l3_pct                pct_0_100      NOT NULL,   -- % of the class attaining -> level 3
    l2_pct                pct_0_100      NOT NULL,   --                         -> level 2
    l1_pct                pct_0_100      NOT NULL,   --                         -> level 1
    co_target_level       attainment_0_3 NOT NULL,
    po_target_level       attainment_0_3 NOT NULL,
    cie_best_of           smallint NOT NULL DEFAULT 2 CHECK (cie_best_of BETWEEN 1 AND 3),
    total_cie_weight      pct_0_100 NOT NULL DEFAULT 30,  -- final total out of 100
    total_el_weight       pct_0_100 NOT NULL DEFAULT 20,
    total_see_weight      pct_0_100 NOT NULL DEFAULT 50,
    rc_min_n              int          NOT NULL DEFAULT 20   CHECK (rc_min_n >= 3),
    rc_min_r              numeric(3,2) NOT NULL DEFAULT 0.40 CHECK (rc_min_r BETWEEN 0 AND 1),
    rc_max_depth          smallint     NOT NULL DEFAULT 3    CHECK (rc_max_depth BETWEEN 1 AND 5),
    rc_depth_decay        numeric(3,2) NOT NULL DEFAULT 0.80 CHECK (rc_depth_decay > 0 AND rc_depth_decay <= 1),
    ew_flag_prob          numeric(4,3) NOT NULL DEFAULT 0.5  CHECK (ew_flag_prob > 0 AND ew_flag_prob < 1),
    ocr_review_confidence numeric(3,2) NOT NULL DEFAULT 0.90 CHECK (ocr_review_confidence > 0 AND ocr_review_confidence <= 1),
    valid_from            date NOT NULL,
    valid_to              date,
    CHECK (l3_pct >= l2_pct AND l2_pct >= l1_pct),
    CHECK (total_cie_weight + total_el_weight + total_see_weight = 100),
    CHECK (valid_to IS NULL OR valid_to > valid_from),
    EXCLUDE USING gist (program_id WITH =, daterange(valid_from, valid_to) WITH &&)
        DEFERRABLE INITIALLY DEFERRED
);

-- How much each part counts towards a student's CO score (quiz 20, test 30, SEE 50).
CREATE TABLE config_component_weight (
    config_id  int NOT NULL REFERENCES attainment_config,
    component  assessment_type NOT NULL,
    weight_pct pct_0_100 NOT NULL CHECK (weight_pct > 0),
    PRIMARY KEY (config_id, component)
);

-- ---------------------------------------------------------------- results

-- pct_attained: % of the class at or above the target; level: 0-3 from the thresholds.
CREATE TABLE co_attainment (
    offering_id  int NOT NULL REFERENCES course_offering,
    co_id        int NOT NULL REFERENCES course_outcome,
    config_id    int NOT NULL REFERENCES attainment_config,
    students     int NOT NULL CHECK (students >= 0),
    pct_attained pct_0_100 NOT NULL,
    level        level_0_3 NOT NULL,
    computed_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (offering_id, co_id)
);

-- PO attainment of one class = sum(strength x CO level) / sum(strength) over its mapped COs.
CREATE TABLE po_attainment (
    offering_id int NOT NULL REFERENCES course_offering,
    po_id       int NOT NULL REFERENCES program_outcome,
    config_id   int NOT NULL REFERENCES attainment_config,
    attainment  attainment_0_3 NOT NULL,
    computed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (offering_id, po_id)
);

-- ---------------------------------------------------------------- innovation

-- What-if: the same calculation with other thresholds, stored apart from the official results.
CREATE TABLE whatif_scenario (
    scenario_id     serial PRIMARY KEY,
    offering_id     int NOT NULL REFERENCES course_offering,
    base_config_id  int NOT NULL REFERENCES attainment_config,
    created_by      int NOT NULL REFERENCES faculty,
    name            text NOT NULL,
    target_pct      pct_0_100      NOT NULL,
    l3_pct          pct_0_100      NOT NULL,
    l2_pct          pct_0_100      NOT NULL,
    l1_pct          pct_0_100      NOT NULL,
    co_target_level attainment_0_3 NOT NULL,
    po_target_level attainment_0_3 NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    CHECK (l3_pct >= l2_pct AND l2_pct >= l1_pct)
);

CREATE TABLE whatif_result (
    scenario_id  int NOT NULL REFERENCES whatif_scenario ON DELETE CASCADE,
    co_id        int NOT NULL REFERENCES course_outcome,
    pct_attained pct_0_100 NOT NULL,
    level        level_0_3 NOT NULL,
    PRIMARY KEY (scenario_id, co_id)
);

CREATE TABLE whatif_po_result (
    scenario_id int NOT NULL REFERENCES whatif_scenario ON DELETE CASCADE,
    po_id       int NOT NULL REFERENCES program_outcome,
    attainment  attainment_0_3 NOT NULL,
    PRIMARY KEY (scenario_id, po_id)
);

-- Early warning: after each locked CIE, the chance that a student misses each CO by the end of
-- the term, from a model fitted on earlier classes. Advisory only; never feeds official results.
CREATE TABLE early_warning_run (
    offering_id   int PRIMARY KEY REFERENCES course_offering,
    config_id     int NOT NULL REFERENCES attainment_config,
    stage         jsonb NOT NULL,          -- the locked parts the prediction used
    model         jsonb NOT NULL,          -- features, coefficients, training size, fit
    flag_prob     numeric(4,3) NOT NULL,
    computed_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE early_warning (
    offering_id  int NOT NULL REFERENCES early_warning_run ON DELETE CASCADE,
    usn          varchar(12) NOT NULL REFERENCES student,
    co_id        int NOT NULL REFERENCES course_outcome,
    probability  numeric(4,3) NOT NULL CHECK (probability BETWEEN 0 AND 1),
    flagged      boolean NOT NULL,
    reasons      jsonb NOT NULL,           -- [{"feature", "value", "typical", "effect"}], strongest first
    PRIMARY KEY (offering_id, usn, co_id)
);

-- ---------------------------------------------------------------- integrity

-- Written in the same transaction as each audited change; a worker moves the rows into the
-- hash-chained MongoDB audit_log and records their place in the chain (chain_seq, chain_hash).
CREATE TABLE audit_outbox (
    outbox_id  bigserial PRIMARY KEY,
    txid       bigint NOT NULL DEFAULT txid_current(),
    ts         timestamptz NOT NULL DEFAULT clock_timestamp(),
    app_user   text,
    table_name text NOT NULL,
    op         text NOT NULL CHECK (op IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'DENIED')),
    key        jsonb NOT NULL,
    before     jsonb,
    after      jsonb,
    chain_seq  bigint UNIQUE,
    chain_hash text,
    sent_at    timestamptz,
    CHECK ((chain_seq IS NULL) = (chain_hash IS NULL)),
    CHECK (sent_at IS NULL OR chain_seq IS NOT NULL)
);

-- Daily copy of the MongoDB audit-chain head, so a rewrite of the MongoDB history is detected.
CREATE TABLE audit_anchor (
    anchor_id   serial PRIMARY KEY,
    seq         bigint NOT NULL,
    head_hash   text   NOT NULL,
    anchored_at timestamptz NOT NULL DEFAULT now()
);

-- "How the system works": what the database did for each action a faculty member took. The API
-- labels the action (kind 'action'); triggers and procedures add one row each per transaction
-- with how often they ran; a write a trigger refused is recorded as 'rejected' in its own
-- transaction. Written only while app.trace is on (API requests), so bulk loads are not slowed
-- down. The rows the action changed come from audit_outbox (same txid).
CREATE TABLE db_activity (
    activity_id bigserial PRIMARY KEY,
    txid        bigint NOT NULL DEFAULT txid_current(),
    ts          timestamptz NOT NULL DEFAULT clock_timestamp(),
    app_user    text,
    kind        text NOT NULL CHECK (kind IN ('action', 'trigger', 'procedure', 'rejected')),
    name        text NOT NULL,
    table_name  text NOT NULL DEFAULT '',
    detail      jsonb NOT NULL DEFAULT '{}',
    runs        int  NOT NULL DEFAULT 1 CHECK (runs > 0),
    UNIQUE (txid, kind, name, table_name)
);
