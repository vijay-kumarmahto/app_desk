CREATE TABLE step (
    operation_id TEXT NOT NULL,
    step_no INTEGER NOT NULL CHECK (step_no >= 1),
    actor TEXT NOT NULL,
    environment TEXT NOT NULL,
    action TEXT NOT NULL,
    binding TEXT NOT NULL,
    revision TEXT NOT NULL,
    approved_utc TEXT NOT NULL,
    expected_effects TEXT NOT NULL,
    phase TEXT NOT NULL CHECK (phase IN
        ('reviewed','dispatch_pending','accepted','reconciling','unresolved','closed')),
    generation INTEGER NOT NULL DEFAULT 0,
    native_reference TEXT,
    outcome TEXT,
    reason TEXT,
    updated_utc TEXT NOT NULL,
    PRIMARY KEY (operation_id, step_no)
) STRICT;

CREATE INDEX unfinished_steps ON step(operation_id, step_no) WHERE phase <> 'closed';

CREATE TABLE target (
    operation_id TEXT NOT NULL,
    step_no INTEGER NOT NULL,
    target_id TEXT NOT NULL,
    role TEXT NOT NULL,
    observed_stamp TEXT NOT NULL,
    desired_content TEXT NOT NULL,
    scope TEXT NOT NULL,
    origin TEXT,
    result TEXT,
    verification TEXT,
    activation_pending INTEGER,
    restart_required INTEGER,
    category_outcomes TEXT,
    PRIMARY KEY (operation_id, step_no, target_id),
    FOREIGN KEY (operation_id, step_no) REFERENCES step(operation_id, step_no)
) STRICT;
