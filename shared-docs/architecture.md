# How the three tasks connect

```mermaid
flowchart LR
    HC[Public help center] -->|daily sitemap check| T1
    subgraph T1[Task 1: Knowledge Brain :8001]
        ING[Ingestion] --> MEM[(Memory: text + screenshot notes)]
        MEM --> API[/ask and /search/]
    end
    EM[Customer emails] --> T2
    subgraph T2[Task 2: Inbox Agent :8002]
        CL[Classify] --> DR[Draft] --> HU{Human}
        HU -->|edits| FB[(Feedback + lessons)] --> DR
    end
    MT[Meeting transcripts] --> T3
    subgraph T3[Task 3: Meeting to Scope :8003]
        EX[Extract] --> SC[Scope] --> PC[Product check] --> ES[Estimate] --> PR[Proposal] --> AP{Human approves}
    end
    DR -->|GET /search| API
    PC -->|GET /search| API
    API -.->|cannot answer: task for expert| EXP[Human expert] -.->|answer saved| MEM
```

Rules:
- Tasks 2 and 3 only talk to Task 1 over HTTP.
- Nothing is sent to a customer or client without a human click.
- Each task has its own database file and can run alone.
