CREATE INDEX installation_partition ON installation (partition, generation);
CREATE INDEX installation_name ON installation (normalized_name, install_key);
