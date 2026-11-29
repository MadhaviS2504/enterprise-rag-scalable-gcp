# RAG Scale Test: Execution & Deployment Guide

This guide provides the necessary commands to set up, run locally, and deploy the Enterprise Agentic RAG application to Google Cloud Platform.

---

## 🛠️ Useful Helper Commands
Use these commands to quickly find project details or check your status:

```powershell
# Get your Project Number (needed for Service Accounts)
gcloud projects describe enterprise-rag-gcp-515205 --format="value(projectNumber)"

# See which account is currently logged in
gcloud auth list

# See all current configuration (Project ID, Region, Account)
gcloud config list

# List all enabled APIs in this project
gcloud services list --enabled

# List all VPC connectors in a region
gcloud compute networks vpc-access connectors list --region us-central1
```

---

## 1. Google Cloud Initial Setup (Terminal)
Before running any cloud-related commands, ensure you have the `gcloud` CLI installed and authenticated.

### Authentication & Project Configuration
```powershell
# Login to Google Cloud
gcloud auth login

# Login for Application Default Credentials (needed for local python scripts)
gcloud auth application-default login

# Set the active project
gcloud config set project enterprise-rag-gcp-515205

# Enable required Google Cloud Services
gcloud services enable \
    artifactregistry.googleapis.com \
    run.googleapis.com \
    cloudbuild.googleapis.com \
    sqladmin.googleapis.com \
    documentai.googleapis.com \
    aiplatform.googleapis.com \
    compute.googleapis.com \
    discoveryengine.googleapis.com

# Create GCS Buckets (if they don't exist)
gcloud storage buckets create gs://enterprise-rag-gcp-515205-raw --location=us-central1
gcloud storage buckets create gs://enterprise-rag-gcp-515205-processed --location=us-central1
```

### IAM Permissions (Roles)
Run these to ensure your account has the necessary permissions:
```powershell
gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/run.admin"

gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/artifactregistry.admin"

gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/storage.admin"

gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/cloudsql.client"

gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/aiplatform.user"

gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/documentai.apiUser"

gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/discoveryengine.editor"

# Grant Document AI access to the Cloud Run Service Account
gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="serviceAccount:5548705938-compute@developer.gserviceaccount.com" \
    --role="roles/documentai.apiUser"

# Grant VPC access to the Cloud Run Service Agent
gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="serviceAccount:service-5548705938@serverless-robot-prod.iam.gserviceaccount.com" \
    --role="roles/vpcaccess.user"

# Grant permission to the Cloud Run Service Account (Production)
gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="serviceAccount:5548705938-compute@developer.gserviceaccount.com" \
    --role="roles/discoveryengine.editor"
```
# commands to verify if all the roels are provisioned or not:
gcloud projects get-iam-policy enterprise-rag-gcp-515205 \
  --flatten="bindings[].members" \
  --format="table(bindings.role,bindings.members)"

#To check roles assigned specifically to your account
gcloud projects get-iam-policy enterprise-rag-gcp-515205 \
  --flatten="bindings[].members" \
  --filter="bindings.members:madhavis.2504@gmail.com" \
  --format="value(bindings.role)"

---

## 2. Local Environment Setup

### Virtual Environment & Dependencies
```powershell
# Create a virtual environment
python -m venv venv

# Activate the virtual environment
.\venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Environment Variables (.env)
Create a `.env` file in the root directory and paste the following:
```env
PROJECT_ID="enterprise-rag-gcp-515205"
LOCATION="us-central1"
GCP_DOC_AI_LOCATION="us"
GCP_DOC_AI_PROCESSOR_ID="84a32765cefbb395"
GCP_RAW_BUCKET="dmtxpress-rag-raw"
GCP_PROCESSED_BUCKET="dmtxpress-rag-processed"

QDRANT_API_KEY="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJhY2Nlc3MiOiJtIiwic3ViamVjdCI6ImFwaS1rZXk6ZjQxNWQ0NzktMmQ5Yy00MzJhLWE3NzUtZDYxMDcyZjgxMTU2In0.J1dtl1shJEuvfyJUf3w-J9mNvyxPOGhXQEa7qPK8fZM"
QDRANT_CLUSTER_ENDPOINT="https://03dc70a2-3350-4564-9123-c40cf1abb317.us-east4-0.gcp.cloud.qdrant.io"

GROQ_API_KEY="[REDACTED_GROQ_API_KEY]"

LOGFIRE_TOKEN="pylf_v1_us_cY9lmqCkJX2PXKdsJd8Lbpw5H5gMPGqSGbxs1C8qZ9XF"

LANGSMITH_TRACING=true
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_API_KEY=[REDACTED_LANGSMITH_TOKEN]
LANGSMITH_PROJECT="entreprise_rag"
```

---

## 3. Data Ingestion
The ingestion pipeline is now **Universal**. It scans the `DATA/` directory, automatically identifies "true" and "noisy" subfolders, parses PDF/HTML/TXT, and syncs everything to GCP.

### Universal Ingestion (Recommended)
This command will process all subfolders in `DATA/` and map them to the correct buckets/tags.
```powershell
# Ingest everything in the DATA folder
python -m app.ingestion.processor DATA --wipe
```

### Manual Ingestion (Specific Folder)
```powershell
# Process a specific folder as a specific source type
python -m app.ingestion.processor DATA/true_data true
```

> [!TIP]
> The new pipeline now supports **HTML** files! Just drop your `.html` files into the `DATA/` subfolders.

---

## 4. Running Locally

### Start the FastAPI Backend
```powershell
uvicorn app.main:app --reload --port 8000
```

### Start the Streamlit UI
```powershell
streamlit run ui/app.py
```

---

## 5. Build and Push Image (No Local Docker Required)
Use Google Cloud Build to build the container image in the cloud and push it directly to Artifact Registry.

### Create Repository
```powershell
# Create a Docker repository in Artifact Registry
gcloud artifacts repositories create rag-repo \
    --repository-format=docker \
    --location=us-central1 \
    --description="Docker repository for RAG API"
```

### Build and Push using Cloud Build
```powershell
# Submit a build to Google Cloud Build (this builds the image in the cloud and pushes it)
gcloud builds submit --tag us-central1-docker.pkg.dev/enterprise-rag-gcp-515205/rag-repo/rag-api:v1 .
```

### 6. Create a vpc connector:

Note that underscores (_) are not allowed in VPC connector names. You must use a hyphen (-) instead.

```
gcloud compute networks vpc-access connectors create rag-vps \
    --region us-central1 \
    --network default \
    --range 10.8.0.0/28

```

---

## 7. Cloud Run Deployment
Deploy the containerized app to Google Cloud Run.

```powershell

gcloud run deploy rag-api \
  --image us-central1-docker.pkg.dev/enterprise-rag-gcp-515205/rag-repo/rag-api:v1 \
  --region us-central1 \
  --platform managed \
  --allow-unauthenticated \
  --memory 2Gi \
  --timeout=300 \
  --vpc-connector rag-vps \
  --set-env-vars "PROJECT_ID=enterprise-rag-gcp-515205" \
  --set-env-vars "LOCATION=us-central1" \
  --set-env-vars "GCP_DOC_AI_PROCESSOR_ID=84a385275eef17f1" \
  --set-env-vars "GCP_RAW_BUCKET=enterprise-rag-gcp-515205-raw" \
  --set-env-vars "GCP_PROCESSED_BUCKET=enterprise-rag-gcp-515205-processed" \
  --set-env-vars "QDRANT_API_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJhY2Nlc3MiOiJtIiwic3ViamVjdCI6ImFwaS1rZXk6NWY0YzhiYmItYmQ2My00YmUyLWJhZGItOTAwOWVjOTAzYWNjIn0.FXPjfJ_yuiT9cMKHuA9I3ZZFRNykMRv9X8FDdMNidTI" \
  --set-env-vars "QDRANT_CLUSTER_ENDPOINT=https://cbaf3d77-115a-44a7-bfef-31efbf2a1070.us-west-1-0.aws.cloud.qdrant.io" \
  --set-env-vars "GROQ_API_KEY=[REDACTED_GROQ_API_KEY]" \
  --set-env-vars "LOGFIRE_TOKEN=pylf_v2_us_fed21352-ae29-4d3c-b3ba-0dc24da6320b_3n3pm3rdhb815kjRxvpKHPF3Mq8mtNDTYh3JgVRpmgcb" \
  --set-env-vars "LANGSMITH_TRACING=true" \
  --set-env-vars "LANGSMITH_PROJECT=entreprise_rag" \
  --set-env-vars "LANGSMITH_API_KEY=[REDACTED_LANGSMITH_TOKEN]" \
  --set-env-vars "LANGSMITH_ENDPOINT=https://api.smith.langchain.com"


```

---

## 🚀 Scalable Architecture Setup

Follow these steps to upgrade your project to the scalable enterprise architecture using Terraform, Microservices, and Eventarc.

### 1. Enable Extra Google Services
To support Redis, Eventarc, and Terraform management, enable these APIs:
```powershell
gcloud services enable \
    redis.googleapis.com \
    eventarc.googleapis.com \
    pubsub.googleapis.com \
    iam.googleapis.com \
    cloudresourcemanager.googleapis.com
```

### 2. Grant Extra Permissions (Scalability Roles)
These roles allow your account to create the advanced infrastructure and allow Eventarc to communicate.
```powershell
# Admin roles for infrastructure creation
gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/eventarc.admin"

gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/redis.admin"

gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/iam.serviceAccountAdmin"

gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/resourcemanager.projectIamAdmin"

gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/run.admin"

gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/compute.networkAdmin"

gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="user:madhavis.2504@gmail.com" \
    --role="roles/vpcaccess.admin"

# Allow Pub/Sub to publish GCS events (required for Eventarc)
gcloud projects add-iam-policy-binding enterprise-rag-gcp-515205 \
    --member="serviceAccount:service-$(gcloud projects describe enterprise-rag-gcp-515205 --format='value(projectNumber)')@gs-project-accounts.iam.gserviceaccount.com" \
    --role="roles/pubsub.publisher"
```

### 3. Build Microservices (UI, Backend, Ingestion)
Instead of manual builds, use the new `cloudbuild.yaml` to build all three images at once in the cloud.
```powershell
# Submit a multi-service build
gcloud builds submit --config cloudbuild.yaml .
```

### 4. Deploy Infrastructure with Terraform
Navigate to the `terraform/` folder and run these commands to spin up the Database, Redis, VPC, and Cloud Run services automatically.
```powershell
# Navigate to the folder (Manual Step)
cd terraform

# Initialize Terraform
terraform init

# Preview the changes
terraform plan

# Build Artifact repo first for smooth process

terraform apply -target=google_artifact_registry_repository.repo

# Apply the changes (type 'yes' when prompted)
terraform apply

# destroy once everything is done

terraform destroy

```

### 5. Final Verification Logic
Once deployed, verify your enterprise-grade RAG:
1. **The Ingestion Test**: Upload a PDF to your `dmtxpress-rag-raw` bucket. Check the Cloud Run logs for the `ingestion` service—you should see it wake up automatically!
2. **The Memory Test**: Ask a question in the UI. Refresh the page. The agent should remember your name/context because it's now in **Postgres**.
3. **The Speed Test**: Ask the same question twice. The second response should be instant (**< 100ms**) because of the **Redis Semantic Cache**.

---

---
Example commands for troubleshooting:
 gcloud auth list
     Credentialed Accounts
ACTIVE  ACCOUNT
*       madhavis.2504@gmail.com

To set the active account, run:
    $ gcloud config set account `ACCOUNT`

(enterprise-rag) 
madha@DESKTOP-1DIP5E9 MINGW64 /c/Madhavi/krishnaik FDE/BAPPY FDE Projects/enterprise-rag-with-guardrails-gateways-evals-main
$ gcloud projects list --format="table(projectId,name,projectNumber,lifecycleState,parent)"
PROJECT_ID                      NAME                    PROJECT_NUMBER  LIFECYCLE_STATE  PARENT
enterprise-rag-gcp-515205       enterprise-rag-gcp      5548705938      ACTIVE           {'id': '917373436805', 'type': 'organization'}
gen-lang-client-0412003294      Default Gemini Project  287207507009    ACTIVE
project-6456e624-9d77-470b-bcb  My First Project        849355987875    ACTIVE           {'id': '917373436805', 'type': 'organization'}
sturdy-chimera-404106           My First Project        604395866062    ACTIVE
(enterprise-rag) 
madha@DESKTOP-1DIP5E9 MINGW64 /c/Madhavi/krishnaik FDE/BAPPY FDE Projects/enterprise-rag-with-guardrails-gateways-evals-main
$ gcloud organizations list
DISPLAY_NAME                 ID  DIRECTORY_CUSTOMER_ID
madhavis-2504-org  917373436805
(enterprise-rag) 
madha@DESKTOP-1DIP5E9 MINGW64 /c/Madhavi/krishnaik FDE/BAPPY FDE Projects/enterprise-rag-with-guardrails-gateways-evals-main
$ gcloud config get-value project
enterprise-rag-gcp-515205
(enterprise-rag) 
madha@DESKTOP-1DIP5E9 MINGW64 /c/Madhavi/krishnaik FDE/BAPPY FDE Projects/enterprise-rag-with-guardrails-gateways-evals-main
$ gcloud services list --enabled --project=enterprise-rag-gcp-515205
NAME                                    TITLE
analyticshub.googleapis.com             Analytics Hub API
apptopology.googleapis.com              App Topology API
artifactregistry.googleapis.com         Artifact Registry API
backupdr.googleapis.com                 Backup and DR Service API
bigquery.googleapis.com                 BigQuery API
bigqueryconnection.googleapis.com       BigQuery Connection API
bigquerydatapolicy.googleapis.com       BigQuery Data Policy API
bigquerydatatransfer.googleapis.com     BigQuery Data Transfer API
bigquerymigration.googleapis.com        BigQuery Migration API
bigqueryreservation.googleapis.com      BigQuery Reservation API
bigquerystorage.googleapis.com          BigQuery Storage API
cloudapis.googleapis.com                Google Cloud APIs
cloudbuild.googleapis.com               Cloud Build API
cloudsecuritycompliance.googleapis.com  Cloud Security Compliance API
cloudtrace.googleapis.com               Cloud Trace API
compute.googleapis.com                  Compute Engine API
containeranalysis.googleapis.com        Container Analysis API
containerregistry.googleapis.com        Container Registry API
dataform.googleapis.com                 Dataform API
dataplex.googleapis.com                 Cloud Dataplex API
datastore.googleapis.com                Cloud Datastore API
discoveryengine.googleapis.com          Discovery Engine API
documentai.googleapis.com               Cloud Document AI API
iam.googleapis.com                      Identity and Access Management (IAM) API
iamcredentials.googleapis.com           IAM Service Account Credentials API
logging.googleapis.com                  Cloud Logging API
monitoring.googleapis.com               Cloud Monitoring API
oslogin.googleapis.com                  Cloud OS Login API
pubsub.googleapis.com                   Cloud Pub/Sub API
run.googleapis.com                      Cloud Run Admin API
servicemanagement.googleapis.com        Service Management API
servicenetworking.googleapis.com        Service Networking API
serviceusage.googleapis.com             Service Usage API
sql-component.googleapis.com            Cloud SQL
sqladmin.googleapis.com                 Cloud SQL Admin API
storage-api.googleapis.com              Google Cloud Storage JSON API
storage-component.googleapis.com        Cloud Storage
storage.googleapis.com                  Cloud Storage API
telemetry.googleapis.com                Telemetry API
websecurityscanner.googleapis.com       Web Security Scanner API
(enterprise-rag) 
madha@DESKTOP-1DIP5E9 MINGW64 /c/Madhavi/krishnaik FDE/BAPPY FDE Projects/enterprise-rag-with-guardrails-gateways-evals-main

$ gcloud auth application-default set-quota-project enterprise-rag-gcp-515205

Credentials saved to file: [C:\Users\madha\AppData\Roaming\gcloud\application_default_credentials.json]

These credentials will be used by any library that requests Application Default Credentials (ADC).

Quota project "enterprise-rag-gcp-515205" was added to ADC which can be used by Google client libraries for billing and quota. Note that some services may still bill the project owning the resource.


I verified each appears in the project’s enabled-services list. You can confirm from your terminal with:

If the earlier ADC quota-project warning still appears, set its quota project separately:

That may require Service Usage Consumer permission.

