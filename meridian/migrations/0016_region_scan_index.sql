-- GEO-0011 / M9-C — region scans over bulk-staged GeoNames features.
-- Regional promotion and coverage queries filter staged features by
-- country and feature class; without this they seq-scan ~13M rows.
CREATE INDEX source_records_geonames_region_idx
    ON source_records ((attributes->>'country_code'),
                       (attributes->>'feature_class'))
    WHERE adapter = 'geonames';
