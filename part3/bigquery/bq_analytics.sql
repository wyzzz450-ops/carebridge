-- =====================================================================================
-- CareBridge | Project Part III | Cloud big-data analytics on Google BigQuery (sandbox)
-- Run each numbered block on its own in the BigQuery console (BigQuery Studio).
-- Assumes dataset `carebridge` with two uploaded tables (see bq_steps.md):
--   carebridge.places_county   <- places_county_2025.csv   (CDC PLACES, ~125k rows)
--   carebridge.nhanes_adults   <- nhanes_adults.csv        (silver table from prepare_nhanes.py)
-- The sandbox allows queries, CREATE TABLE AS SELECT and CREATE MODEL (BigQuery ML);
-- it does not allow INSERT/UPDATE/DELETE, which this script never uses.
-- =====================================================================================

-- [1] Filter + reshape: one row per county with the 14 measures used for segmentation;
--     keep only counties that have all 14 (same 2,956 counties as ml/county_segments.py)
CREATE OR REPLACE TABLE carebridge.county_profile AS
SELECT * FROM (
  SELECT *
  FROM (
    SELECT LPAD(CAST(LocationID AS STRING), 5, '0') AS county_fips, LocationName, StateAbbr,
           MeasureId, Data_Value
    FROM carebridge.places_county
    WHERE DataValueTypeID = 'AgeAdjPrv'          -- age-adjusted, so counties with older populations compare fairly
      AND StateAbbr != 'US'
      AND MeasureId IN ('CSMOKING','BINGE','LPA','SLEEP','OBESITY','DEPRESSION',
                        'DIABETES','CHD','COPD','BPHIGH','HIGHCHOL','CANCER','ACCESS2','CHECKUP')
  )
  PIVOT (ANY_VALUE(Data_Value) FOR MeasureId IN
    ('CSMOKING','BINGE','LPA','SLEEP','OBESITY','DEPRESSION','DIABETES','CHD','COPD','BPHIGH','HIGHCHOL','CANCER','ACCESS2','CHECKUP'))
)
WHERE CSMOKING IS NOT NULL AND BINGE IS NOT NULL AND LPA IS NOT NULL AND SLEEP IS NOT NULL
  AND OBESITY IS NOT NULL AND DEPRESSION IS NOT NULL AND DIABETES IS NOT NULL AND CHD IS NOT NULL
  AND COPD IS NOT NULL AND BPHIGH IS NOT NULL AND HIGHCHOL IS NOT NULL AND CANCER IS NOT NULL
  AND ACCESS2 IS NOT NULL AND CHECKUP IS NOT NULL;

SELECT COUNT(*) AS counties, COUNT(DISTINCT StateAbbr) AS states FROM carebridge.county_profile;

-- [2] Analyze: which behaviours move with diabetes prevalence across ~3,000 counties?
SELECT 'smoking' AS measure, ROUND(CORR(CSMOKING, DIABETES), 3) AS corr_with_diabetes FROM carebridge.county_profile
UNION ALL SELECT 'physical inactivity', ROUND(CORR(LPA, DIABETES), 3) FROM carebridge.county_profile
UNION ALL SELECT 'obesity', ROUND(CORR(OBESITY, DIABETES), 3) FROM carebridge.county_profile
UNION ALL SELECT 'short sleep', ROUND(CORR(SLEEP, DIABETES), 3) FROM carebridge.county_profile
UNION ALL SELECT 'binge drinking', ROUND(CORR(BINGE, DIABETES), 3) FROM carebridge.county_profile
UNION ALL SELECT 'depression', ROUND(CORR(DEPRESSION, DIABETES), 3) FROM carebridge.county_profile
UNION ALL SELECT 'no health insurance', ROUND(CORR(ACCESS2, DIABETES), 3) FROM carebridge.county_profile
ORDER BY corr_with_diabetes DESC;

-- [3] Train: K-means county segmentation inside BigQuery ML (same idea as county_segments.py)
CREATE OR REPLACE MODEL carebridge.county_kmeans
OPTIONS (model_type = 'kmeans', num_clusters = 4, standardize_features = TRUE, kmeans_init_method = 'KMEANS++') AS
SELECT CSMOKING, BINGE, LPA, SLEEP, OBESITY, DEPRESSION, DIABETES, CHD, COPD, BPHIGH, HIGHCHOL, CANCER, ACCESS2, CHECKUP
FROM carebridge.county_profile;

-- [4] Evaluate and present: segment sizes and their average profile
SELECT CENTROID_ID AS segment, COUNT(*) AS counties,
       ROUND(AVG(DIABETES), 1) AS diabetes_pct, ROUND(AVG(OBESITY), 1) AS obesity_pct,
       ROUND(AVG(CSMOKING), 1) AS smoking_pct, ROUND(AVG(LPA), 1) AS inactivity_pct,
       ROUND(AVG(ACCESS2), 1) AS uninsured_pct
FROM ML.PREDICT(MODEL carebridge.county_kmeans, (SELECT * FROM carebridge.county_profile))
GROUP BY segment ORDER BY diabetes_pct;

SELECT * FROM ML.EVALUATE(MODEL carebridge.county_kmeans);   -- Davies-Bouldin index, mean squared distance

-- [5] Train: person-level diabetes risk (logistic regression) inside BigQuery ML
CREATE OR REPLACE MODEL carebridge.t2d_logreg
OPTIONS (model_type = 'logistic_reg', input_label_cols = ['diabetes'], auto_class_weights = TRUE,
         data_split_method = 'RANDOM', data_split_eval_fraction = 0.25, enable_global_explain = TRUE) AS
SELECT age, female, bmi, waist_cm, current_smoker, former_smoker, drinks_per_day,
       sleep_hours, phq9_score, income_poverty_ratio, CAST(diabetes AS INT64) AS diabetes
FROM carebridge.nhanes_adults
WHERE diabetes IS NOT NULL;

-- [6] Evaluate and explain the cloud model
SELECT ROUND(roc_auc, 3) AS roc_auc, ROUND(precision, 3) AS precision, ROUND(recall, 3) AS recall,
       ROUND(accuracy, 3) AS accuracy, ROUND(log_loss, 3) AS log_loss
FROM ML.EVALUATE(MODEL carebridge.t2d_logreg);

SELECT * FROM ML.GLOBAL_EXPLAIN(MODEL carebridge.t2d_logreg) ORDER BY attribution DESC;
