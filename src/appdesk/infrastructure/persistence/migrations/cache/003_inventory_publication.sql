-- A generation must survive even when the partition has no installations.
CREATE TABLE inventory_scan (
    partition TEXT PRIMARY KEY NOT NULL,
    generation INTEGER NOT NULL CHECK (generation >= 0),
    pending INTEGER NOT NULL CHECK (pending IN (0, 1)),
    published INTEGER CHECK (published BETWEEN 0 AND generation)
) STRICT;

INSERT INTO inventory_scan (partition, generation, pending, published)
SELECT partition, max(generation), 0, max(generation)
FROM installation GROUP BY partition;

CREATE TABLE retired_installation (
    install_key TEXT PRIMARY KEY NOT NULL,
    incarnation INTEGER NOT NULL CHECK (incarnation > 0)
) STRICT;
