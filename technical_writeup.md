# Technical Write-up

## Data Model: How does your data model adjust when new partner store data are inducted?


## Data Quality: Design an error handling and data quality strategy which may involve business users to perform correction action


## Scaling: How would you modify your POST /load-data endpoint to handle 1 million records efficiently?

POST /load-data: saves the upload to a temp file, enqueues a background task, and returns { status: "accepted", job_id } immediately.
Background task: reads the CSV in 100k-row chunks, reuses partner and harmonise caches across chunks, and updates job state.
GET /load-jobs/{job_id}: returns { status, chunks, loaded_rows, error? } so the UI can poll.

Handling 1 million records in the `POST /load-data` endpoint requires a more robust and scalable approach than the current implementation. Here's how we would modify it:

**1. Asynchronous Processing:**

Instead of processing the file synchronously in the request-response cycle, we would move the processing to a background task. This can be achieved using a task queue like Celery with Redis or RabbitMQ.

The modified workflow would be:

1.  The `POST /load-data` endpoint receives the file and saves it to a temporary location.
2.  It then enqueues a background task to process the file, passing the file path as an argument.
3.  The endpoint immediately returns a response to the client with a task ID, indicating that the file is being processed.
4.  The client can then use the task ID to poll for the status of the processing task.

**2. Bulk Inserts:**

Instead of inserting records one by one, we would use a bulk insert method to load the data into the database. This is significantly more efficient than individual inserts. For PostgreSQL, we can use the `COPY` command or the `psycopg2.extras.execute_values` function to perform bulk inserts.

**3. Parallel Processing:**

If the file is large enough, we can split it into smaller chunks and process them in parallel using multiple worker processes. This can further reduce the processing time.

By combining these three strategies, we can build a highly scalable and efficient `POST /load-data` endpoint that can handle millions of records without blocking the main application or timing out.
