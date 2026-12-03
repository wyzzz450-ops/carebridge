# Running the cloud analytics on Google BigQuery (free sandbox, no credit card)

1. Go to https://console.cloud.google.com/bigquery and sign in with a Google account.
   Accept the terms; create a project when asked (e.g. `carebridge-p3`). The page shows
   a "Sandbox" banner: that is expected (10 GB storage, 1 TB of queries per month, free).
2. In the Explorer panel: three dots next to the project -> **Create dataset** ->
   Dataset ID `carebridge`, location **US** -> Create.
3. Three dots next to `carebridge` -> **Create table**:
   * Source: Upload -> `places_county_2025.csv`, File format CSV
   * Table: `places_county`
   * Schema: tick **Auto detect**
   * Advanced options -> Header rows to skip: 1 -> Create table
4. Repeat for `ml/silver/nhanes_adults.csv` -> table `nhanes_adults`.
5. **Compose new query**, paste one numbered block of `bq_analytics.sql` at a time and click **Run**:

| Block | What it does | Screenshot |
|---|---|---|
| [1] | filter + pivot PLACES to one row per county (`county_profile`) | I: the new table's Preview tab |
| [2] | correlation of each behaviour with diabetes across counties | J: results |
| [3] | trains K-means in BigQuery ML (about 1 minute) | - |
| [4] | segment sizes and profiles, Davies-Bouldin index | K: results of the first query |
| [5] | trains logistic regression on NHANES in BigQuery ML | - |
| [6] | AUC / precision / recall, then feature attributions | L: both results |

Tables in the sandbox expire after 60 days, which is fine for the course.
