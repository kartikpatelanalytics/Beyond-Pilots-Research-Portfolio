# Model design and proposed framework
These are explanatory diagrams of the design, not verified causal models.

## Socio-technical pathway
```mermaid
flowchart TD
A[Operational pressure] --> B[Review load relative to trained capacity]
B --> C[Control degradation]
C --> D[Missed detection or correction]
D --> E[Unreliable executed decisions]
E --> F[Service and resource outcomes]
D --> G[Corrective workload]
G --> B
H[Adaptive governance] --> B
I[Technical capability] --> E
```

## Integrated computational model
```mermaid
flowchart TD
A[Historical demand] --> B[Store forecast and candidate order]
B --> C[Local manager review]
C --> D{Escalation needed}
D -->|Yes| E[Shared support queue]
D -->|No| F[Executed order or fallback]
E --> F
F --> G[Realised demand, service and surplus]
G --> H[Network metrics and readiness decision]
H --> I[Rollout controller]
I --> B
```

## Adaptive scale-up readiness
```mermaid
flowchart TD
A[Pilot or active rollout stage] --> B{Mandatory controls pass?}
B -->|Yes| C{Minimum reliability and capacity pass?}
C -->|Yes| D{Net value justifies risk?}
D -->|Yes| E[Controlled expansion]
E --> A
B -->|No| F[Hold, investigate or roll back]
C -->|No| F
D -->|No| F
F --> A
```
The third diagram is a proposed future framework. The implemented model has no actual rollback or learning. See MODEL_GUIDE.md for the actual algorithm, data and assumptions. Stage sizes such as 5, 10, 20, 30, 60 are illustrative and not validated thresholds.
