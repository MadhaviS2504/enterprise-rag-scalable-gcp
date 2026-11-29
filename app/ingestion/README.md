# Ingestion Service

This package turns local files or Google Cloud Storage (GCS) uploads into text chunks, stores processed metadata in GCS, and indexes vector embeddings in Qdrant. It supports both a local command-line workflow and a Cloud Run service triggered by Eventarc.

## Package layout

- `processor.py` coordinates the command-line and webhook workflows, GCS transfers, parsing, chunking, embedding, and Qdrant indexing.
- `loaders/pdf.py` sends PDFs to Google Cloud Document AI.
- `loaders/office.py` extracts text from Word and PowerPoint files with Unstructured.
- `loaders/html.py` removes non-content HTML elements and extracts readable text.
- `loaders/text.py` reads plain-text files.
- `chunking/splitter.py` groups paragraphs into chunks.

The embedding helper is in `app/services/retrieval/embedding.py`; shared environment settings are in `app/config.py`.

## Processing flow

For each supported file, the service:

1. Ensures the configured Qdrant collection exists. A new collection uses 768-dimensional cosine-distance vectors.
2. In command-line mode, uploads the original file to the raw bucket under `<source_type>/<filename>`. In webhook mode, the file is already in GCS, so this upload is skipped.
3. Extracts text using the parser selected by file extension.
4. Splits the text into paragraph-based chunks, targeting approximately 1,500 characters per chunk.
5. Writes a JSON document to the processed bucket at `<source_type>/<filename>.json`. It contains the filename, source type, and extracted chunks.
6. Embeds the chunks with Vertex AI's `text-embedding-004` model in batches of 50.
7. Upserts the vectors into Qdrant. Each point has a UUID and a payload containing `text`, `source`, `source_type`, and `raw_gcs_path`.

The processed JSON is for inspection and downstream use; retrieval is performed from the Qdrant collection.

## Supported file types

| Extensions | Parser |
| --- | --- |
| `.pdf` | Document AI. PDFs over 15 pages are split into requests of at most 15 pages. |
| `.docx`, `.pptx` | Unstructured's automatic partitioner. |
| `.html`, `.htm` | BeautifulSoup; scripts, styles, metadata, and noscript elements are removed. |
| `.txt` | UTF-8 text, with undecodable bytes ignored. |

Other extensions are logged and skipped. Empty extracted text is also skipped. Chunk size is a target, not a strict maximum: a single paragraph longer than the target can produce an oversized chunk.

## Command-line mode

Run commands from the repository root so the root `.env` file and `app` package can be found.

Install the ingestion dependencies:

```bash
python -m pip install -r requirements-ingestion.txt
```

For local Google Cloud access, authenticate Application Default Credentials:

```bash
gcloud auth application-default login
```

Ingest a directory:

```bash
python -m app.ingestion.processor DATA/
```

An optional source type can follow the directory:

```bash
python -m app.ingestion.processor DATA/ policies
```

When the input directory has immediate subdirectories, each subdirectory is processed as a source type; the optional source-type argument is ignored. Names containing `true` or `noisy` are normalized to those labels; other names are kept as-is. Files directly inside each subdirectory are processed, but deeper nested directories are not traversed. For a directory without subdirectories, the source type is the explicit argument, or is inferred from the directory name (`true`, `noisy`, or `general`).

To delete the entire configured Qdrant collection before ingesting:

```bash
python -m app.ingestion.processor DATA/ --wipe
```

**Warning:** `--wipe` deletes the collection and its vectors before rebuilding it. Use it only when that reset is intended.

## Cloud Run and Eventarc mode

The FastAPI application in `processor.py` exposes:

- `GET /` — a basic health response.
- `POST /ingest` — the Eventarc endpoint for finalized GCS objects.

The Eventarc trigger watches the raw bucket. An object such as `policies/guide.pdf` provides the source type (`policies`) and filename to the webhook. The service downloads the object to a temporary file, processes it, and removes the temporary file afterward.

Cloud mode deliberately does **not** upload the file to the raw bucket again. It writes processed JSON only to the separate processed bucket, preventing the raw-bucket trigger from causing an ingestion loop. Keep the raw and processed buckets distinct.

The Docker image is built from the repository root using `docker/ingestion.Dockerfile`. The image starts Uvicorn on port 8080. `cloudbuild.yaml` includes an ingestion image build, and `terraform/ingestion.tf` defines the Cloud Run service and Eventarc trigger.

## Configuration and credentials

The application loads environment variables through `app/config.py` (which loads `.env` when present). Its fallback project and bucket values match the current project; `.env` or process environment values override them.

| Variable | Purpose |
| --- | --- |
| `PROJECT_ID` | Google Cloud project used by the storage and Vertex AI clients. |
| `LOCATION` | Vertex AI location; the code defaults to `us-central1`. |
| `GCP_DOC_AI_LOCATION` | Document AI processor location, commonly `us` or `eu`; defaults to `us`. |
| `GCP_DOC_AI_PROCESSOR_ID` | Processor ID used for PDF parsing. |
| `GCP_RAW_BUCKET` | GCS bucket for original files. |
| `GCP_PROCESSED_BUCKET` | Separate GCS bucket for processed JSON. |
| `QDRANT_CLUSTER_ENDPOINT` | Qdrant Cloud endpoint. |
| `QDRANT_API_KEY` | Qdrant authentication key. |
| `LOGFIRE_TOKEN` | Optional Logfire write token for remote telemetry. |

Google Cloud clients use Application Default Credentials locally and the Cloud Run service identity when deployed. Grant that identity the required bucket, Vertex AI, and Document AI permissions. Store API keys and tokens in a secret manager or local environment; do not commit real credentials in `.env` or documentation.

`VPC_CONNECTOR` is a Cloud Run networking setting, not a setting consumed by this Python package. Configure it on the Cloud Run service or in infrastructure code if the deployment requires a connector.

## Monitoring and operational behavior

Processing steps are instrumented with Logfire spans and log messages. In Cloud Run, inspect service logs and Logfire when diagnosing failed files.

The webhook queues processing as a FastAPI background task and returns an accepted response before the task completes. Processing exceptions are logged and caught by the service; they do not turn the already-returned response into a failure. Do not treat an accepted webhook response as proof that the file was successfully indexed.

Qdrant point IDs are newly generated UUIDs on each run, so reprocessing a file adds new points rather than replacing that file's prior points. Use collection reset only when clearing all indexed data is acceptable.
