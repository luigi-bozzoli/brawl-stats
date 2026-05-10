# BrawlStats — Serverless AWS Data Pipeline

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-Frontend-61DAFB?logo=react&logoColor=black)
![Terraform](https://img.shields.io/badge/Terraform-IaC-7B42BC?logo=terraform&logoColor=white)
![AWS Lambda](https://img.shields.io/badge/AWS-Lambda-FF9900?logo=awslambda&logoColor=white)
![DynamoDB](https://img.shields.io/badge/AWS-DynamoDB-4053D6?logo=amazondynamodb&logoColor=white)
![SQS](https://img.shields.io/badge/AWS-SQS-FF4F8B?logo=amazonsqs&logoColor=white)
![API Gateway](https://img.shields.io/badge/AWS-API%20Gateway-FF4F8B?logo=amazonapigateway&logoColor=white)

A personal project to explore **Terraform** and **AWS serverless architecture**. It collects and aggregates player statistics from the [Brawl Stars API](https://developer.brawlstars.com/) on a scheduled basis, stores them in DynamoDB, and exposes the data through an HTTP API consumed by a React frontend.

---

## Demo

A live demo is available at [brawl-stats](https://luigi-bozzoli.github.io/brawl-stats-fe/). It runs entirely in the browser using pre-recorded API responses — the backend is intentionally not kept active to avoid AWS costs, a deliberate tradeoff for a personal project.

---

## Architecture overview

```mermaid
graph TD
    EB[EventBridge\ncron 08-23 UTC]
    DISPATCH[dispatch_active_users\nLambda]
    ACTIVE_DB[(DynamoDB\nbrawlstats-active-users)]
    SQS[SQS Queue\nbrawlstats-active-users]
    UPDATE[get_and_update_stats\nLambda]
    BS[Brawl Stars API\nExternal REST]
    STATS_DB[(DynamoDB\nbrawlstats-player-stats)]
    APIGW[API Gateway v2\nHTTP API]
    GET_ALL[get_all_stats\nGET /stats]
    GET_ONE["get_player_stats\nGET /stats/:userid"]
    FE[React Frontend]

    EB -->|triggers| DISPATCH
    DISPATCH -->|Scan| ACTIVE_DB
    DISPATCH -->|SendMessage| SQS
    SQS -->|event source| UPDATE
    UPDATE -->|GET player| BS
    UPDATE -->|PutItem| STATS_DB
    FE -->|GET /stats| APIGW
    FE -->|"GET /stats/:userid"| APIGW
    APIGW --> GET_ALL
    APIGW --> GET_ONE
    GET_ALL -.->|Query| STATS_DB
    GET_ONE -.->|Query| STATS_DB
```

The project is split into three Terraform layers, each managing its own state independently.

```
bootstrap  →  data-layer  →  api-layer
```

---

## Frontend

The React frontend consumes the two API Gateway endpoints and presents the data in two views:

- **Leaderboard** — lists all tracked players ranked by their aggregated stats, fetched from `GET /stats`
- **Player detail** — shows a single player's full stat breakdown, fetched from `GET /stats/{userid}`

---

## AWS services used

| Service | Role |
|---|---|
| **EventBridge** | Triggers `dispatch_active_users` on a cron schedule (every hour, 08:00–23:00 UTC) |
| **Lambda** | Four Python 3.13 functions — see below |
| **SQS** | Decouples the dispatch step from the update step; each active user gets one message |
| **DynamoDB** | Two tables: one for active users (registry), one for aggregated player stats |
| **API Gateway v2** | HTTP API exposing two GET endpoints to the frontend |
| **S3** | Stores Terraform remote state for both layers (one bucket, two state file keys) |

---

## Lambda functions

### `dispatch_active_users`
Scans the `brawlstats-active-users` table and sends one SQS message per active user. Triggered by EventBridge. Timeout: 30 s.

### `get_and_update_stats`
Triggered by SQS (batch size 10). For each message, calls the Brawl Stars API with the player's tag and upserts the aggregated stats into `brawlstats-player-stats`. Timeout: 30 s.

### `get_all_stats`
API endpoint `GET /stats`. Reads all records from `brawlstats-player-stats` using the `type-index` GSI and returns them to the frontend.

### `get_player_stats`
API endpoint `GET /stats/{userid}`. Returns the stats for a single player identified by their Brawl Stars tag.

---

## DynamoDB tables

### `brawlstats-active-users`
Tracks the players whose stats should be refreshed.

| Attribute | Type | Key |
|---|---|---|
| `userid` | String | Partition key |
| `inactive` | Boolean | — |

### `brawlstats-player-stats`
Stores the latest aggregated stats for each player.

| Attribute | Type | Key |
|---|---|---|
| `userid` | String | Partition key |
| `SK` | String | Sort key |
| `type` | String | GSI partition key (`type-index`) |

The `type-index` GSI allows `get_all_stats` to query all records of a given type without scanning the full table.

---

## Terraform structure

```
bootstrap/              # Creates the S3 bucket for remote state
backend/
└── terraform/
    ├── data-layer/     # SQS, DynamoDB tables, pipeline Lambdas, EventBridge
    │   ├── backend.tf
    │   ├── dispatch_active_users.tf
    │   ├── get_and_update_stats.tf
    │   ├── outputs.tf
    │   └── variables.tf
    └── api-layer/      # API Gateway, API Lambdas
        ├── backend.tf
        ├── iam.tf
        ├── lambdas.tf
        ├── main.tf
        ├── output.tf
        └── variables.tf

lambdas/
├── dispatch_active_users.py
├── get_all_stats.py
├── get_and_update_stats.py
├── get_player_stats.py
└── zip/                # Auto-generated by Terraform archive_file
```

The api layer reads outputs from the data layer via `terraform_remote_state` (S3 backend), so it can reference DynamoDB table names without hardcoding them.

State locking via DynamoDB is not configured — this is a single-developer project.

---

## Deployment

### Prerequisites
- AWS CLI configured with appropriate credentials
- Terraform ≥ 1.0
- A [Brawl Stars API key](https://developer.brawlstars.com/)

### Steps

```bash
# 1. Create the state bucket (run once)
cd terraform/bootstrap
terraform init && terraform apply

# 2. Deploy the data layer
cd ../data-layer
terraform init
terraform apply -var="brawlstars_api_key=YOUR_KEY"

# 3. Deploy the api layer
cd ../api-layer
terraform init
terraform apply
```

### Teardown

```bash
cd terraform/api-layer  && terraform destroy
cd terraform/data-layer && terraform destroy
```

---

## Design notes

- **No DynamoDB lock** — sole developer, not needed.
- **API Gateway throttling** — rate limit: 50 req/s, burst: 100.
- **CORS** — `allow_origins = ["*"]`, `allow_methods = ["GET"]`. Tighten for production.
- **EventBridge window** — pipeline runs hourly between 08:00 and 23:00 UTC to avoid unnecessary API calls overnight.
- **SQS batch size 10** — `get_and_update_stats` processes up to 10 players per Lambda invocation.
- **No detailed history** — only the latest aggregated values (e.g. total victories) are stored; there is no time-series or match log.

---

## What I learned & what I'd improve

**The most interesting challenge** was getting the Terraform layers to share state cleanly. The `api-layer` needs to reference DynamoDB table names and other outputs from the `data-layer` without hardcoding them. The solution was using `terraform_remote_state` pointed at the S3 backend, so the api layer can read outputs from the data layer at plan time. This forced a clear boundary between the two layers and made the dependency explicit in code rather than in documentation.

**If I were to rebuild this**, three things would change:

- **Time-series data** — right now only the latest aggregated values are stored. Keeping a snapshot per collection run would make it possible to track player progression over time, which is the most meaningful stat for a competitive game.
- **Idempotent Lambdas** — `get_and_update_stats` is not strictly idempotent. If SQS retries a message after a partial write, the upsert could produce inconsistent state. A proper rebuild would include a conditional write or a deduplication key.
- **Dead letter queue** — failed SQS messages currently disappear silently. A DLQ would capture them for inspection and reprocessing, which is essential in any production pipeline.
