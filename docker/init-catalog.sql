-- One catalog database per configuration, so that their tables never mix.
-- The database of the cluster, "iceberg", is created by the image itself.
CREATE DATABASE baseline_a;
CREATE DATABASE baseline_b;
