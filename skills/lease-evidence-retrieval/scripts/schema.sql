CREATE TABLE membership (
    reader TEXT NOT NULL,
    workspace TEXT NOT NULL,
    asset TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('reader', 'reviewer')),
    PRIMARY KEY (reader, workspace, asset)
);

CREATE TABLE clauses (
    source TEXT PRIMARY KEY NOT NULL,
    workspace TEXT NOT NULL,
    asset TEXT NOT NULL,
    clause TEXT NOT NULL,
    effective TEXT NOT NULL,
    audience TEXT NOT NULL CHECK (audience IN ('team', 'reviewers')),
    body TEXT NOT NULL,
    UNIQUE (workspace, asset, clause, effective)
);
