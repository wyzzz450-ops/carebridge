-- =====================================================================================
-- CareBridge Part II | Reference data and a small FICTIONAL sample
-- * Code sets (state/county FIPS, ICD-10-CM, NUCC taxonomy) are real public codes.
-- * Every person, organization, address, policy, claim and document is invented.
-- * ext.* indicator VALUES below are made-up test numbers, NOT the published figures;
--   the ingestion pipeline (data_lake/) replaces them with the real files.
-- =====================================================================================
BEGIN;

-- ---------- REF ----------
INSERT INTO ref.us_state VALUES ('NY','36','New York'), ('NJ','34','New Jersey'), ('CT','09','Connecticut');
INSERT INTO ref.county VALUES
  ('36061','NY','New York County'), ('36047','NY','Kings County'),
  ('36081','NY','Queens County'),   ('34017','NJ','Hudson County');

INSERT INTO ref.specialty VALUES
  ('207R00000X','Internal Medicine', NULL),
  ('207Q00000X','Family Medicine', NULL),
  ('207RC0000X','Cardiovascular Disease', NULL),
  ('207RE0101X','Endocrinology, Diabetes & Metabolism', NULL),
  ('207RP1001X','Pulmonary Disease', NULL);

INSERT INTO ref.chronic_condition VALUES
  ('CARDIOVASCULAR','Cardiovascular disease','CCW: Ischemic Heart Disease; Heart Failure; Hypertension'),
  ('DIABETES','Diabetes','CCW: Diabetes'),
  ('TUMOR','Tumor (cancer)','CCW: cancer conditions (breast, colorectal, lung, prostate, ...)'),
  ('HYPERLIPIDEMIA','Hyperlipemia (hyperlipidemia)','CCW: Hyperlipidemia'),
  ('OBESITY','Obesity', NULL),
  ('CHRONIC_RESPIRATORY','Chronic respiratory disease','CCW: COPD; Asthma');

INSERT INTO ref.icd10_cm VALUES
  ('E11.9','Type 2 diabetes mellitus without complications', TRUE),
  ('E11.65','Type 2 diabetes mellitus with hyperglycemia', TRUE),
  ('I10','Essential (primary) hypertension', TRUE),
  ('I25.10','Atherosclerotic heart disease of native coronary artery without angina pectoris', TRUE),
  ('E78.5','Hyperlipidemia, unspecified', TRUE),
  ('E66.9','Obesity, unspecified', TRUE),
  ('J44.9','Chronic obstructive pulmonary disease, unspecified', TRUE),
  ('J45.909','Unspecified asthma, uncomplicated', TRUE),
  ('C50.911','Malignant neoplasm of unspecified site of right female breast', TRUE),
  ('Z00.00','Encounter for general adult medical examination without abnormal findings', TRUE);

INSERT INTO ref.icd10_condition_map VALUES
  ('E11.9','DIABETES'), ('E11.65','DIABETES'), ('I10','CARDIOVASCULAR'), ('I25.10','CARDIOVASCULAR'),
  ('E78.5','HYPERLIPIDEMIA'), ('E66.9','OBESITY'), ('J44.9','CHRONIC_RESPIRATORY'),
  ('J45.909','CHRONIC_RESPIRATORY'), ('C50.911','TUMOR');

INSERT INTO ref.risk_factor VALUES
  ('SMOKING_STATUS','Smoking','CHANGEABLE','CATEGORY',NULL),
  ('ALCOHOL_USE','Drinking','CHANGEABLE','NUMERIC','drinks/week'),
  ('PHYSICAL_ACTIVITY','Physical exercise','CHANGEABLE','NUMERIC','steps/day'),
  ('DIET_QUALITY','Eating habit','CHANGEABLE','CATEGORY',NULL),
  ('SLEEP_HOURS','Sleep ("burning the midnight oil")','CHANGEABLE','NUMERIC','hours/night'),
  ('EMOTIONAL_DISTRESS','Emotional status','CHANGEABLE','CATEGORY',NULL),
  ('BMI','Body mass index','CHANGEABLE','NUMERIC','kg/m2'),
  ('FAMILY_HISTORY','Heredity (family history)','UNCHANGEABLE','BOOLEAN',NULL),
  ('INCOME_LEVEL','Living standard','HARD_TO_CHANGE','NUMERIC','USD'),
  ('AIR_QUALITY','Environment: air quality','SOCIAL_ENVIRONMENTAL','NUMERIC','AQI'),
  ('FOOD_ACCESS','Environment: access to healthy food','SOCIAL_ENVIRONMENTAL','NUMERIC','%'),
  ('URBANIZATION','Urbanization','SOCIAL_ENVIRONMENTAL','CATEGORY',NULL),
  ('POPULATION_AGING','Population aging','SOCIAL_ENVIRONMENTAL','NUMERIC','%');

-- ---------- LAKE: sources ----------
INSERT INTO lake.data_source VALUES
  ('CDC_PLACES','PLACES: Local Data for Better Health (county, tract)','CDC','https://www.cdc.gov/places','Public domain','Annual','COUNTY','PUBLIC','Data steward - analytics'),
  ('CDC_BRFSS','Behavioral Risk Factor Surveillance System annual data','CDC','https://www.cdc.gov/brfss/annual_data/annual_data.htm','Public domain','Annual','STATE','PUBLIC','Data steward - analytics'),
  ('CDC_CDI','U.S. Chronic Disease Indicators','CDC','https://www.cdc.gov/cdi','ODbL 1.0','Annual','STATE','PUBLIC','Data steward - analytics'),
  ('CDC_NHANES','National Health and Nutrition Examination Survey Aug 2021-Aug 2023','CDC NCHS','https://wwwn.cdc.gov/nchs/nhanes','Public domain','Per cycle','PERSON','PUBLIC','Data steward - analytics'),
  ('CENSUS_ACS5','American Community Survey 5-year estimates (API)','U.S. Census Bureau','https://www.census.gov/data/developers/data-sets/acs-5year.html','Public domain','Annual','COUNTY','PUBLIC','Data steward - analytics'),
  ('EPA_AIRDATA','AirData annual AQI by county','U.S. EPA','https://aqs.epa.gov/aqsweb/airdata/download_files.html','Public domain','Twice a year','COUNTY','PUBLIC','Data steward - analytics'),
  ('USDA_FOOD_ATLAS','Food Environment Atlas','USDA ERS','https://www.ers.usda.gov/data-products/food-environment-atlas/','Public domain','Every 2-3 years','COUNTY','PUBLIC','Data steward - analytics'),
  ('USDA_RUCC','Rural-Urban Continuum Codes','USDA ERS','https://www.ers.usda.gov/data-products/rural-urban-continuum-codes/','Public domain','Decennial','COUNTY','PUBLIC','Data steward - analytics'),
  ('CHRR','County Health Rankings & Roadmaps analytic data','UW Population Health Institute','https://www.countyhealthrankings.org','See site terms','Annual','COUNTY','PUBLIC','Data steward - analytics'),
  ('HUD_ZIP_XWALK','HUD-USPS ZIP Code crosswalk (ZIP to county/tract)','HUD PD&R','https://www.huduser.gov/portal/datasets/usps_crosswalk.html','Free with registration','Quarterly','ZIP','PUBLIC','Data steward - geography'),
  ('SYNTHEA','Synthea synthetic patient records (FHIR R4 / CSV)','MITRE (open source)','https://github.com/synthetichealth/synthea','Apache 2.0','On demand','PERSON','INTERNAL','Data steward - test data'),
  ('CAREBRIDGE_APP','CareBridge visit notes, intake forms, wearable exports','CareBridge','internal://carebridge','Internal','Continuous','DOCUMENT','PHI','Privacy officer');

INSERT INTO ref.measure VALUES
  ('PLACES.DIABETES','CDC_PLACES','Diagnosed diabetes among adults','%',NULL,'DIABETES'),
  ('PLACES.OBESITY','CDC_PLACES','Obesity among adults','%',NULL,'OBESITY'),
  ('PLACES.CHD','CDC_PLACES','Coronary heart disease among adults','%',NULL,'CARDIOVASCULAR'),
  ('PLACES.HIGHCHOL','CDC_PLACES','High cholesterol among adults who have been screened','%',NULL,'HYPERLIPIDEMIA'),
  ('PLACES.COPD','CDC_PLACES','COPD among adults','%',NULL,'CHRONIC_RESPIRATORY'),
  ('PLACES.CANCER','CDC_PLACES','Cancer (non-skin) among adults','%',NULL,'TUMOR'),
  ('PLACES.CSMOKING','CDC_PLACES','Current cigarette smoking among adults','%','SMOKING_STATUS',NULL),
  ('PLACES.BINGE','CDC_PLACES','Binge drinking among adults','%','ALCOHOL_USE',NULL),
  ('PLACES.LPA','CDC_PLACES','No leisure-time physical activity among adults','%','PHYSICAL_ACTIVITY',NULL),
  ('PLACES.SLEEP','CDC_PLACES','Short sleep duration among adults','%','SLEEP_HOURS',NULL),
  ('PLACES.DEPRESSION','CDC_PLACES','Depression among adults','%','EMOTIONAL_DISTRESS',NULL),
  ('AQI.MEDIAN','EPA_AIRDATA','Median daily AQI','AQI','AIR_QUALITY',NULL),
  ('AQI.UNHEALTHY_DAYS','EPA_AIRDATA','Days with AQI rated unhealthy','days','AIR_QUALITY',NULL),
  ('ACS.MEDIAN_HH_INCOME','CENSUS_ACS5','Median household income (table B19013)','USD','INCOME_LEVEL',NULL),
  ('ACS.PCT_AGE_65_PLUS','CENSUS_ACS5','Share of population aged 65 and over','%','POPULATION_AGING',NULL),
  ('FOODATLAS.LOW_ACCESS_PCT','USDA_FOOD_ATLAS','Population with low access to a grocery store','%','FOOD_ACCESS',NULL),
  ('RUCC.CODE','USDA_RUCC','Rural-urban continuum code (1 = most urban)','code','URBANIZATION',NULL),
  ('BRFSS.DIABETES','CDC_BRFSS','Ever told they have diabetes (weighted)','%',NULL,'DIABETES');

-- ---------- LAKE: registered assets (paths follow data_lake/lake_layout.md) ----------
INSERT INTO lake.data_asset (asset_id, source_id, zone, storage_uri, file_format, schema_version, period_start, period_end, row_count, quality_status)
OVERRIDING SYSTEM VALUE VALUES
  (1,'CDC_PLACES','BRONZE','abfss://bronze@stcarebridgelake.dfs.core.windows.net/cdc_places/release=2025/places_county_2025.csv','CSV','2025',DATE '2023-01-01',DATE '2023-12-31',NULL,'PASSED'),
  (2,'CDC_PLACES','SILVER','abfss://silver@stcarebridgelake.dfs.core.windows.net/county_indicator/source=cdc_places/release=2025/','PARQUET','v1',DATE '2023-01-01',DATE '2023-12-31',NULL,'PASSED'),
  (3,'EPA_AIRDATA','BRONZE','abfss://bronze@stcarebridgelake.dfs.core.windows.net/epa_airdata/year=2024/annual_aqi_by_county_2024.zip','ZIP',NULL,DATE '2024-01-01',DATE '2024-12-31',NULL,'PASSED'),
  (4,'EPA_AIRDATA','SILVER','abfss://silver@stcarebridgelake.dfs.core.windows.net/county_indicator/source=epa_airdata/year=2024/','PARQUET','v1',DATE '2024-01-01',DATE '2024-12-31',NULL,'PASSED'),
  (5,'CAREBRIDGE_APP','BRONZE','abfss://bronze@stcarebridgelake.dfs.core.windows.net/carebridge_app/visit_notes/2026/10/','TXT',NULL,DATE '2026-10-01',DATE '2026-10-31',NULL,'PASSED'),
  (6,'CAREBRIDGE_APP','BRONZE','abfss://bronze@stcarebridgelake.dfs.core.windows.net/carebridge_app/wearable/2026/10/','JSON',NULL,DATE '2026-10-01',DATE '2026-10-31',NULL,'PASSED'),
  (7,'CDC_BRFSS','BRONZE','abfss://bronze@stcarebridgelake.dfs.core.windows.net/cdc_brfss/year=2024/LLCP2024XPT.zip','ZIP','2024',DATE '2024-01-01',DATE '2024-12-31',457670,'PASSED');
SELECT setval(pg_get_serial_sequence('lake.data_asset','asset_id'), 100);

INSERT INTO lake.asset_lineage VALUES (2,1,'curate_county_indicators.py:places'), (4,3,'curate_county_indicators.py:airdata');

-- Made-up test values (see header). Real values arrive through curate_county_indicators.py.
INSERT INTO ext.county_indicator (county_fips, measure_id, period_year, value_type, value, ci_low, ci_high, asset_id) VALUES
  ('36081','PLACES.OBESITY',2023,'CRUDE',27.1,25.9,28.4,2), ('36081','PLACES.CSMOKING',2023,'CRUDE',11.2,10.1,12.3,2),
  ('36081','PLACES.LPA',2023,'CRUDE',27.8,26.2,29.5,2),     ('36081','PLACES.DIABETES',2023,'CRUDE',12.6,11.8,13.4,2),
  ('36047','PLACES.OBESITY',2023,'CRUDE',29.3,28.0,30.6,2), ('36047','PLACES.CSMOKING',2023,'CRUDE',12.0,10.9,13.2,2),
  ('36081','AQI.MEDIAN',2024,'MEDIAN',44,NULL,NULL,4),      ('36047','AQI.MEDIAN',2024,'MEDIAN',46,NULL,NULL,4);

-- ---------- ODS: addresses ----------
INSERT INTO ods.postal_address (address_id, line1, line2, city, state_code, postal_code, county_fips, census_tract, geocode_source, geocoded_at)
OVERRIDING SYSTEM VALUE VALUES
  (1,'100 Example Plaza',NULL,'Jersey City','NJ','07302','34017',NULL,'HUD_ZIP_XWALK',now()),
  (2,'45 Sample Avenue',NULL,'Queens','NY','11375','36081',NULL,'HUD_ZIP_XWALK',now()),
  (3,'12 Demo Street','Suite 3','Brooklyn','NY','11201','36047',NULL,'HUD_ZIP_XWALK',now()),
  (4,'300 Fictional Way',NULL,'New York','NY','10001','36061',NULL,'HUD_ZIP_XWALK',now()),
  (5,'88 Placeholder Road','Apt 5B','Queens','NY','11375','36081',NULL,'HUD_ZIP_XWALK',now());
SELECT setval(pg_get_serial_sequence('ods.postal_address','address_id'), 100);

-- ---------- ODS: parties (ids 1-3 organizations, 11-14 people) ----------
INSERT INTO ods.party (party_id, party_type) OVERRIDING SYSTEM VALUE VALUES
  (1,'ORGANIZATION'),(2,'ORGANIZATION'),(3,'ORGANIZATION'),(11,'PERSON'),(12,'PERSON'),(13,'PERSON'),(14,'PERSON');
SELECT setval(pg_get_serial_sequence('ods.party','party_id'), 100);

INSERT INTO ods.organization (party_id, company_code, org_name, registered_address_id, org_type) VALUES
  (1,'CB01','Quillan Health Plan (fictional)',1,'INSURER'),
  (2,'CB01','Elmstone Hospital (fictional)',2,'HOSPITAL'),
  (3,'CB01','Tidewater Freight Co. (fictional)',4,'EMPLOYER');

INSERT INTO ods.person (party_id, last_name, first_name, date_of_birth, sex_at_birth) VALUES
  (11,'Rivera','Ana','1971-04-09','F'),
  (12,'Rivera','Daniel','1969-11-30','M'),
  (13,'Natarajan','Priya','1980-02-17','F'),
  (14,'Okafor','Samuel','1975-08-03','M');

INSERT INTO ods.party_address VALUES
  (11,'RESIDENCE','2015-06-01',NULL,5),
  (12,'RESIDENCE','2015-06-01',NULL,5);

INSERT INTO ods.party_relationship VALUES
  (12,11,'SPOUSE_OF','2001-05-20',NULL,NULL),
  (11,3,'EMPLOYEE_OF','2018-01-08',NULL,NULL);

INSERT INTO ods.party_alias VALUES
  ('LEGACY_CRM','C-55102',11,'RIVERA, ANA M','88 PLACEHOLDER RD 5B QUEENS NY',now());

INSERT INTO ods.patient VALUES (11,'es'), (12,'en');
INSERT INTO ods.provider VALUES (13,'1000000004',2008,'VERIFIED'), (14,'1000000012',2003,'VERIFIED');
INSERT INTO ods.provider_license VALUES
  ('NY','NY-209331',13,'2008-07-01','2027-06-30'), ('NJ','NJ-55019',13,'2012-01-15','2027-01-14'),
  ('NY','NY-187220',14,'2003-09-01','2027-08-31');

INSERT INTO ods.billing_account (billing_account_id, billing_name, address_id, tax_id) OVERRIDING SYSTEM VALUE VALUES
  (1,'Tidewater Freight - Benefits',4,'00-0000001');
INSERT INTO ods.org_billing_account VALUES (3,1,'HEALTH','ALL','2024-01-01',NULL);

-- ---------- ODS: directory and visits ----------
INSERT INTO ods.facility (facility_id, org_party_id, facility_name, address_id, phone) OVERRIDING SYSTEM VALUE VALUES
  (1,2,'Elmstone Main Campus',2,'555-0100'),
  (2,2,'Elmstone Brooklyn Clinic',3,'555-0101');
SELECT setval(pg_get_serial_sequence('ods.facility','facility_id'), 100);

INSERT INTO ods.provider_specialty VALUES
  (13,'207RE0101X',TRUE), (13,'207R00000X',FALSE), (14,'207RC0000X',TRUE);
INSERT INTO ods.provider_facility VALUES
  (13,1,180.00,TRUE,TRUE), (14,1,220.00,TRUE,FALSE), (14,2,220.00,TRUE,FALSE);

INSERT INTO ods.appointment_slot VALUES
  (13,'2026-10-05 09:00-04','2026-10-05 09:30-04','IN_PERSON',1,'OPEN'),
  (13,'2026-10-05 10:00-04','2026-10-05 10:30-04','ONLINE',NULL,'OPEN'),
  (14,'2026-10-06 14:00-04','2026-10-06 14:45-04','IN_PERSON',2,'OPEN'),
  (14,'2026-12-01 09:00-05','2026-12-01 09:45-05','IN_PERSON',1,'OPEN');

INSERT INTO ods.appointment (appointment_number, provider_party_id, slot_start_time, patient_party_id, visit_reason, status, meeting_link) VALUES
  ('A-2026-0001',13,'2026-10-05 09:00-04',11,'Follow-up: blood sugar','COMPLETED',NULL),
  ('A-2026-0002',13,'2026-10-05 10:00-04',12,'Annual check-up','COMPLETED','https://meet.example/abc'),
  ('A-2026-0003',14,'2026-10-06 14:00-04',11,'Chest tightness on exertion','CANCELLED',NULL),
  ('A-2026-0004',14,'2026-10-06 14:00-04',12,'Blood pressure review','COMPLETED',NULL);

-- ---------- ODS: insurance ----------
INSERT INTO ods.insurance_plan (plan_id, insurer_party_id, plan_code, plan_name, plan_type) OVERRIDING SYSTEM VALUE VALUES
  (1,1,'GOLD-PPO','Quillan Gold PPO','PPO'),
  (2,1,'BRONZE-HMO','Quillan Bronze HMO','HMO');
SELECT setval(pg_get_serial_sequence('ods.insurance_plan','plan_id'), 100);

INSERT INTO ods.insurance_benefit VALUES
  (1,'OFFICE','Office visit',25.00,NULL), (1,'LAB','Laboratory tests',0.00,5000.00), (1,'TELE','Telehealth visit',10.00,NULL),
  (2,'OFFICE','Office visit',50.00,NULL);

INSERT INTO ods.insurance_policy (policy_id, plan_id, policy_number, group_party_id, effective_date, end_date, status) OVERRIDING SYSTEM VALUE VALUES
  (1,1,'QHP-000123',3,'2026-01-01',NULL,'ACTIVE');
SELECT setval(pg_get_serial_sequence('ods.insurance_policy','policy_id'), 100);

INSERT INTO ods.policy_party (policy_party_id, policy_id, party_id, party_role, role_start_date, relation_to_owner) OVERRIDING SYSTEM VALUE VALUES
  (1,1,11,'OWNER','2026-01-01','SELF'),
  (2,1,11,'PAYER','2026-01-01','SELF'),
  (3,1,11,'COVERED_MEMBER','2026-01-01','SELF'),
  (4,1,12,'COVERED_MEMBER','2026-01-01','SPOUSE'),
  (5,1,12,'BENEFICIARY','2026-01-01','SPOUSE');
SELECT setval(pg_get_serial_sequence('ods.policy_party','policy_party_id'), 100);

INSERT INTO ods.policy_benefit VALUES
  (1,'OFFICE',1,'2026-01-01',NULL), (1,'LAB',1,'2026-01-01',NULL), (1,'TELE',1,'2026-01-01',NULL);
INSERT INTO ods.benefit_coverage VALUES
  (1,'OFFICE',3,'2026-01-01',NULL), (1,'OFFICE',4,'2026-01-01',NULL),
  (1,'LAB',3,'2026-01-01',NULL), (1,'TELE',4,'2026-01-01',NULL);
INSERT INTO ods.policy_premium (policy_id, benefit_code, due_date, amount, paid_date, payer_policy_party_id) VALUES
  (1,'OFFICE','2026-10-01',310.00,'2026-09-28',2), (1,'LAB','2026-10-01',45.00,'2026-09-28',2);

INSERT INTO ods.facility_network (insurer_party_id, facility_id, start_date, end_date, network_status) VALUES
  (1,1,'2025-01-01',NULL,'IN_NETWORK'), (1,2,'2025-01-01','2026-07-01','OUT_OF_NETWORK'), (1,2,'2026-07-01',NULL,'IN_NETWORK');

INSERT INTO ods.visit_coverage (appointment_number, policy_party_id, patient_party_id, coverage_result, priority) VALUES
  ('A-2026-0001',3,11,'ELIGIBLE','PRIMARY'),
  ('A-2026-0002',4,12,'ELIGIBLE','PRIMARY'),
  ('A-2026-0004',4,12,'ELIGIBLE','PRIMARY');

INSERT INTO ods.claim VALUES
  ('CLM-90001','A-2026-0001',3,'PAID',148.00,'2026-10-06 12:00-04','2026-10-12 09:00-04'),
  ('CLM-90002','A-2026-0004',4,'APPROVED',190.00,'2026-10-07 12:00-04','2026-10-15 09:00-04');
INSERT INTO ods.claim_item VALUES
  ('CLM-90001',1,'99214','Office visit, established patient',1,160.00),
  ('CLM-90001',2,'83036','Hemoglobin A1c test',1,28.00),
  ('CLM-90002',1,'99214','Office visit, established patient',1,190.00);
INSERT INTO ods.claim_diagnosis VALUES
  ('CLM-90001',1,'E11.65'), ('CLM-90001',2,'E66.9'),
  ('CLM-90002',1,'I10'),    ('CLM-90002',2,'E78.5');

-- ---------- Governance, lake documents, model outputs ----------
INSERT INTO ods.data_use_consent VALUES
  (11,'ANALYTICS','2026-01-02 10:00-05',NULL),
  (11,'WEARABLE_SHARING','2026-01-02 10:00-05',NULL);      -- Daniel (12) gave no consent

INSERT INTO insight.model_registry VALUES
  ('NLP-RF-1','Risk-factor extractor for visit notes','1.0','NLP_EXTRACTION',NULL,'Clinical NER + rules',
   'abfss://gold@stcarebridgelake.dfs.core.windows.net/model_cards/nlp-rf-1/fairness.html','APPROVED',13,'2026-09-01 12:00-04'),
  ('T2D-RISK-1','Type 2 diabetes 3-year risk','1.0','RISK_SCORE','DIABETES','Gradient-boosted trees',
   'abfss://gold@stcarebridgelake.dfs.core.windows.net/model_cards/t2d-risk-1/fairness.html','APPROVED',13,'2026-09-15 12:00-04'),
  ('T2D-RISK-2','Type 2 diabetes 3-year risk','2.0-beta','RISK_SCORE','DIABETES','Gradient-boosted trees',NULL,'DRAFT',NULL,NULL),
  ('AREA-T2D-1','County diabetes prevalence forecast','1.0','AREA_FORECAST','DIABETES','Hierarchical regression',
   'abfss://gold@stcarebridgelake.dfs.core.windows.net/model_cards/area-t2d-1/fairness.html','APPROVED',13,'2026-09-20 12:00-04');
INSERT INTO insight.model_training_asset VALUES ('T2D-RISK-1',2), ('T2D-RISK-1',4), ('T2D-RISK-1',7), ('AREA-T2D-1',2), ('AREA-T2D-1',7);

INSERT INTO lake.document (document_id, asset_id, document_type, storage_uri, mime_type, sha256, language, metadata) OVERRIDING SYSTEM VALUE VALUES
  (1,5,'VISIT_NOTE','abfss://bronze@stcarebridgelake.dfs.core.windows.net/carebridge_app/visit_notes/2026/10/A-2026-0001.txt',
   'text/plain',repeat('a',64),'en','{"author_party_id":13,"note_type":"progress"}'),
  (2,6,'WEARABLE_EXPORT','abfss://bronze@stcarebridgelake.dfs.core.windows.net/carebridge_app/wearable/2026/10/p11-2026-10.json',
   'application/json',repeat('b',64),NULL,'{"device":"wrist tracker","days":31}');
SELECT setval(pg_get_serial_sequence('lake.document','document_id'), 100);

INSERT INTO lake.appointment_document VALUES ('A-2026-0001',1);
INSERT INTO lake.patient_document VALUES (11,2);
INSERT INTO lake.document_entity VALUES
  (1,1,'RISK_FACTOR','RISK_FACTOR','SMOKING_STATUS',120,152,0.910,'NLP-RF-1'),
  (1,2,'CONDITION','ICD10CM','E11.65',10,40,0.970,'NLP-RF-1');

INSERT INTO ods.patient_risk_factor VALUES
  (11,'SMOKING_STATUS','2026-10-05','NLP_EXTRACTED',NULL,'FORMER',NULL,1),
  (11,'PHYSICAL_ACTIVITY','2026-10-31','WEARABLE',4210,NULL,NULL,2),
  (11,'SLEEP_HOURS','2026-10-31','WEARABLE',5.9,NULL,NULL,2),
  (11,'BMI','2026-10-05','PROVIDER_ENTERED',31.4,NULL,NULL,NULL),
  (11,'FAMILY_HISTORY','2026-01-02','SELF_REPORT',NULL,'Y','DIABETES',NULL);

INSERT INTO insight.patient_risk_score VALUES
  (11,'DIABETES','T2D-RISK-1','2026-11-01 08:00-04',0.6200,'HIGH',
   '[{"factor":"BMI","direction":"+"},{"factor":"FAMILY_HISTORY","direction":"+"},{"factor":"PHYSICAL_ACTIVITY","direction":"+"}]');

INSERT INTO insight.county_condition_forecast VALUES
  ('36081','DIABETES',2027,'AREA-T2D-1',0.1310,0.1220,0.1400,1,now());

COMMIT;
