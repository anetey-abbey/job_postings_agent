# Job Postings Pipeline & Agent

An agent that answers questions about the Dutch data and AI job market, such as "Which skills do AI engineer jobs ask for most?".

The data is the open postings from the public job feeds of companies in the Netherlands. The companies were found with web searches for job boards on six hiring systems. A scheduled Azure job collects the postings once a day, and an LLM extracts skills and seniority from each posting.

**Stack:** Python, SQLite, LangGraph, MCP, MLflow, Terraform, Azure Container Apps, GitHub Actions

## Overview

```mermaid
flowchart LR
    A[Hiring-system feeds] --> B
    subgraph Azure
        B[Ingest, daily job] --> C[(Raw files)]
        B --> D[(SQLite)]
    end
    subgraph Local
        P[Pull] --> E[Extract]
        E --> F[MCP server]
        F --> G[LangGraph agent]
        E -. runs and scores .-> H[MLflow]
        G -. traces .-> H
    end
    C --> P
    D --> P
```

| Step | Function |
|---|---|
| Ingest | Reads public job feeds and stores the raw data as JSON or XML. |
| Extract | Extracts skills, seniority and years of experience from each posting with an LLM. |
| Evaluate | Scores the extraction and the agent, and logs the results to MLflow. |
| MCP server | Gives LLM clients read-only access to the database. |
| Agent | Answers questions by calling the MCP tools. |

## MCP tools

The agent has access to the following tools.

| Tool | Input | Output |
|---|---|---|
| `search_jobs` | query, seniority, skill, company, open only | Matching postings. |
| `get_job` | posting id | Full text and extracted fields. |
| `count_by` | field, filters | Counts per skill, seniority or company. |

## Agent

The agent is a LangGraph graph with four nodes.

```mermaid
flowchart LR
    S([Question]) --> plan
    plan -- tool calls --> call_tools
    plan -- no tool calls --> answer
    call_tools --> check
    check -- insufficient, max 2 retries --> plan
    check -- sufficient --> answer
    answer --> E([Answer])
```

## Evaluation

`postings evaluate` scores the extraction on 50 labelled postings and the agent on 50 questions with known answers. Extraction and agent use `gpt-5.4-mini`; an LLM judge (`gpt-5.5`) scores the answers.

Extraction test results on 50 labelled postings:

| Field | Metric | Result |
|---|---|---|
| Technical skills | Precision | 0.93 |
| Technical skills | Recall | 0.81 |
| Technical skills | F1 | 0.87 |
| Seniority level | Macro F1 | 0.83 |
| Minimum years of experience | Exact match | 1.00 |

Agent test results on 50 questions:

| Metric | Measures | Result |
|---|---|---|
| Correctness | Answers that match the known answer | 47 of 50 |
| Groundedness | Answers supported by the tool results | 50 of 50 |
| Latency | Median seconds per question | 3.5 |

## Setup

Requirements:

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- An OpenAI API key

```bash
uv sync --extra llm
cp .env.example .env
source .venv/bin/activate
```

Set `OPENAI_API_KEY` in `.env`. `JOBS_MODEL` and `JOBS_JUDGE_MODEL` change the models.

## Usage

| Command | Function |
|---|---|
| `postings ingest` | Fetch all boards in `config/boards.yaml`. |
| `postings extract` | Extract fields for new or changed postings. |
| `postings evaluate` | Score extraction and agent, log to MLflow. |
| `postings mcp` | Start the MCP server. |
| `postings ask "<question>"` | Ask the agent. |

```
$ postings ask "Which skills do AI engineer jobs ask for most?"

Among 69 AI engineer postings, the most requested skill is Python, appearing in 44 postings.
After that, the top skills are Azure (25), GCP (23), AWS (21), Kubernetes (18), Databricks (14),
Terraform (14), Docker (13), LangChain (13), and SQL (12).
```

## Deploy to Azure

A Container Apps job runs `postings ingest` once a day and writes to a file share.
The image is stored in a container registry and pulled with a managed identity. A failed run sends an email, and so does a budget overrun.

```bash
az login
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
cd infra
terraform init
terraform apply -var alert_email=you@example.com -target=azurerm_container_registry.main
az acr build --registry $(terraform output -raw registry) --image job_postings_agent:latest ..
terraform apply -var alert_email=you@example.com
```
