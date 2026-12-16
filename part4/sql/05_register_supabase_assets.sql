-- =====================================================================================
-- CareBridge Part II | Register the files uploaded to the Supabase Storage lake
-- Run after 01-04, once the files below have been uploaded to the bronze bucket
-- (see cloud/supabase_setup.md). Supabase Storage is S3-compatible, so objects are
-- recorded with s3://<bucket>/<path> URIs; on Azure the same rows would use abfss://.
-- Sizes and checksums are filled in by ingest_to_adls.py in an automated run; here they
-- are left NULL because the files are uploaded by hand through the dashboard.
-- =====================================================================================
INSERT INTO lake.data_asset (source_id, zone, storage_uri, file_format, schema_version, period_start, period_end, quality_status)
VALUES
  ('EPA_AIRDATA','BRONZE','s3://bronze/epa_airdata/year=2024/annual_aqi_by_county_2024.zip','ZIP',NULL,'2024-01-01','2024-12-31','PENDING'),
  ('EPA_AIRDATA','BRONZE','s3://bronze/epa_airdata/year=2023/annual_aqi_by_county_2023.zip','ZIP',NULL,'2023-01-01','2023-12-31','PENDING'),
  ('CDC_PLACES','BRONZE','s3://bronze/cdc_places/release=2025/places_county_2025_NY.csv','CSV','2025','2023-01-01','2023-12-31','PENDING'),
  ('CDC_NHANES','BRONZE','s3://bronze/cdc_nhanes/cycle=2021-2023/DEMO_L.xpt','XPT','2021-2023','2021-08-01','2023-08-31','PENDING'),
  ('CDC_NHANES','BRONZE','s3://bronze/cdc_nhanes/cycle=2021-2023/GHB_L.xpt','XPT','2021-2023','2021-08-01','2023-08-31','PENDING')
ON CONFLICT (storage_uri) DO NOTHING;

-- What the catalog now holds, by store, zone and source (this is the screenshot for the report)
SELECT CASE WHEN storage_uri LIKE 's3://%' THEN 'Supabase Storage (uploaded)'
            ELSE 'ADLS Gen2 (sample rows)' END AS store,
       zone, source_id, count(*) AS assets,
       string_agg(regexp_replace(rtrim(storage_uri, '/'), '^.*/', ''), ', ' ORDER BY storage_uri) AS objects
FROM lake.data_asset
GROUP BY 1, zone, source_id
ORDER BY 1 DESC, zone, source_id;
