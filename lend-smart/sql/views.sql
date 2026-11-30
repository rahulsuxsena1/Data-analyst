-- Lend Smart: DuckDB views over the cleaned files.
-- DuckDB reads Parquet directly, so 2.26M loans + 27.6M rejections run on a laptop in seconds.
-- Paths are relative to the project root (run_queries.py runs from there).

CREATE OR REPLACE VIEW loans AS
SELECT * FROM 'data/clean/loans.parquet';

-- Finished 36-month loans issued 2007-2015: the only loans with a final outcome
CREATE OR REPLACE VIEW model_base AS
SELECT * FROM 'data/clean/model_base.parquet';

CREATE OR REPLACE VIEW rejected AS
SELECT * FROM 'data/interim/rejected.parquet';

-- One row per issue year: how many applications, how many approved
CREATE OR REPLACE VIEW applications_by_year AS
WITH a AS (SELECT vintage_year AS yr, count(*) AS approved FROM loans GROUP BY 1),
     r AS (SELECT year(application_date) AS yr, count(*) AS rejected FROM rejected
           WHERE application_date IS NOT NULL GROUP BY 1)
SELECT a.yr, a.approved, coalesce(r.rejected, 0) AS rejected
FROM a LEFT JOIN r USING (yr);
