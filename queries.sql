SELECT
    current_database() AS database_name,
    current_user AS connected_user,
    version() AS postgres_version;

SELECT
    table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_type = 'BASE TABLE'
ORDER BY table_name;

SELECT
    customer_id,
    full_name,
    email,
    segment,
    total_spend,
    updated_at
FROM target_data
WHERE customer_id = 'CUST-TEST-9001';

SELECT
    id,
    failure_type,
    severity,
    resolved,
    run_id
FROM failure_logs
WHERE id IN (5, 6, 7)
ORDER BY id;

SELECT
    id,
    failure_log_id,
    attempt_number,
    recovery_strategy,
    status,
    backoff_seconds
FROM recovery_history
WHERE id BETWEEN 13 AND 19
ORDER BY id;

SELECT column_name
FROM information_schema.columns
WHERE table_name = 'recovery_history'
ORDER BY ordinal_position;

SELECT
    run_id,
    COUNT(*) AS quarantined_records
FROM dead_letter_records
WHERE run_id = 'sim-ec71cedced'
GROUP BY run_id;

SELECT 'source_data' AS table_name, COUNT(*) AS total
FROM source_data
UNION ALL
SELECT 'target_data', COUNT(*) FROM target_data
UNION ALL
SELECT 'pipeline_checkpoints', COUNT(*) FROM pipeline_checkpoints
UNION ALL
SELECT 'pipeline_execution_logs', COUNT(*) FROM pipeline_execution_logs
UNION ALL
SELECT 'failure_logs', COUNT(*) FROM failure_logs
UNION ALL
SELECT 'recovery_history', COUNT(*) FROM recovery_history
UNION ALL
SELECT 'dead_letter_records', COUNT(*) FROM dead_letter_records;

SELECT
    column_name,
    data_type
FROM information_schema.columns
WHERE table_name = 'source_data'
ORDER BY ordinal_position;

SELECT *
FROM source_data
WHERE customer_id IN (
    'E2E-CUST-9001',
    'E2E-CUST-9002',
    'E2E-CUST-9003'
);

SELECT *
FROM target_data
WHERE customer_id IN (
    'E2E-CUST-9001',
    'E2E-CUST-9002',
    'E2E-CUST-9003'
)
ORDER BY customer_id;

SELECT
    customer_id,
    processed_status,
    source_updated_at
FROM source_data
WHERE customer_id LIKE 'E2E-CUST-900%'
ORDER BY customer_id;

SELECT *
FROM target_data
WHERE customer_id IN (
    'E2E-CUST-9001',
    'E2E-CUST-9002',
    'E2E-CUST-9003'
)
ORDER BY customer_id;


SELECT
    customer_id,
    COUNT(*) AS record_count
FROM target_data
WHERE customer_id LIKE 'E2E-CUST-900%'
GROUP BY customer_id
ORDER BY customer_id;

SELECT *
FROM pipeline_checkpoints;

SELECT *
FROM pipeline_execution_logs
WHERE run_id = 'run-86a0ab33f791';

SELECT
    name,
    last_watermark,
    last_source_id,
    last_customer_id,
    last_run_id,
    batch_offset,
    total_records_committed,
    status,
    updated_at
FROM pipeline_checkpoints;

SELECT
    customer_id,
    COUNT(*) AS record_count
FROM target_data
WHERE customer_id LIKE 'E2E-CUST-900%'
GROUP BY customer_id
ORDER BY customer_id;

SELECT
    column_name,
    data_type
FROM information_schema.columns
WHERE table_name = 'pipeline_checkpoints'
ORDER BY ordinal_position;

SELECT
    id,
    pipeline_name,
    last_watermark,
    last_source_id,
    last_customer_id,
    last_run_id,
    batch_offset,
    total_records_committed,
    status,
    updated_at
FROM pipeline_checkpoints;

SELECT
    customer_id,
    processed_status,
    source_updated_at
FROM source_data
WHERE customer_id LIKE 'E2E-CUST-900%'
ORDER BY customer_id;


SELECT *
FROM pipeline_execution_logs
WHERE run_id = 'run-86a0ab33f791';

SELECT
    customer_id,
    source_updated_at,
    processed_status
FROM source_data
WHERE customer_id LIKE 'E2E-CUST-900%'
ORDER BY source_updated_at;

SELECT *
FROM pipeline_execution_logs
WHERE run_id = 'run-86a0ab33f791';

SELECT
    id,
    run_id,
    execution_mode,
    status,
    records_extracted,
    records_transformed,
    records_loaded,
    records_failed,
    started_at,
    completed_at
FROM pipeline_execution_logs
ORDER BY id DESC
LIMIT 10;


SELECT
    id,
    run_id,
    last_watermark,
    last_source_id,
    last_customer_id,
    batch_offset,
    total_records_committed,
    status,
    updated_at
FROM pipeline_checkpoints;





SELECT *
FROM pipeline_execution_logs
WHERE run_id = 'run-958d16d36910';

SELECT
    id,
    pipeline_name,
    last_watermark,
    last_source_id,
    last_customer_id,
    last_run_id,
    batch_offset,
    total_records_committed,
    status,
    updated_at
FROM pipeline_checkpoints;










SELECT
    id,
    run_id,
    records_extracted,
    records_loaded,
    records_failed
FROM pipeline_execution_logs
WHERE records_loaded > 0
ORDER BY id DESC;