# SentinelEdge

### Edge-Intelligent Multi-Agent AI System for Industrial Safety Monitoring

SentinelEdge is an AI-powered industrial safety monitoring system designed to improve workplace safety in Micro, Small and Medium Enterprises (MSMEs). It uses computer vision, worker tracking and AI-driven risk assessment to identify unsafe conditions and support proactive safety management.

The system aims to transform existing CCTV infrastructure into an intelligent safety monitoring solution, reducing dependence on expensive dedicated hardware.

## Project Overview

Traditional industrial safety monitoring relies heavily on manual supervision, periodic inspections and reactive incident reporting. SentinelEdge addresses these challenges through an integrated AI-based monitoring system that detects, analyzes and reports workplace safety risks.

## Key Features

- PPE Compliance Detection: Identifies the presence or absence of helmets, gloves, safety goggles and safety jackets.
- Worker Detection: Detects workers within industrial environments.
- Worker Tracking: Maintains worker identities across video frames.
- Pose Estimation: Analyzes worker posture and body positioning.
- Hazard Zone Monitoring: Identifies unauthorized worker presence in predefined hazardous areas.
- Event Fusion: Combines outputs from multiple detection modules to identify safety events.
- Risk Assessment: Evaluates detected events and potential workplace hazards.
- AI-Powered Safety Reports: Generates structured safety insights and reports.
- AI Safety Assistant: Provides safety-related assistance using Generative AI and Retrieval-Augmented Generation (RAG).
- Supervisor Dashboard: Provides centralized monitoring of workers, incidents, safety events and risks.

## System Architecture

```text
             CCTV / Video Input
                     |
                     v
              Video Processing
                     |
          +----------+----------+
          |          |          |
          v          v          v
      PPE Detection Worker    Pose
                   Detection Estimation
          |          |          |
          +----------+----------+
                     |
                     v
              Worker Tracking
                     |
                     v
              Hazard Detection
                     |
                     v
                Event Fusion
                     |
                     v
                Risk Engine
                     |
                     v
             Generative AI Layer
                     |
          +----------+----------+
          |                     |
          v                     v
     Safety Reports       AI Assistant
          |                     |
          +----------+----------+
                     |
                     v
            Supervisor Dashboard
```

## Technology Stack

| Component | Technologies |
|---|---|
| Frontend | React, Vite, JavaScript |
| Styling | Tailwind CSS |
| Backend | Python, FastAPI |
| API Server | Uvicorn |
| Computer Vision | YOLO-based Detection |
| AI Processing | Machine Learning, Deep Learning |
| Generative AI | LLMs, RAG |
| Testing | Pytest, Playwright |
| Version Control | Git, GitHub |

## Project Structure

```text
SentinelEdge/
│
├── frontend/
│   ├── public/
│   ├── src/
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
│
├── backend/
│   ├── app/
│   │   ├── routes/
│   │   ├── services/
│   │   ├── auth.py
│   │   ├── config.py
│   │   ├── main.py
│   │   ├── middleware.py
│   │   └── schemas.py
│   │
│   ├── requirements.txt
│   └── README.md
│
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.10+
- Node.js and npm
- Git

### Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/SentinelEdge.git
cd SentinelEdge
```

### Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

### Backend Setup

```bash
cd backend
python -m venv venv
```

Activate the virtual environment.

For macOS and Linux:

```bash
source venv/bin/activate
```

For Windows:

```bash
venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the backend server:

```bash
uvicorn app.main:app --reload
```

The API documentation is available at:

http://localhost:8000/docs

Note: Model weights, environment variables and other required resources must be configured separately before running the complete AI pipeline.

## Applications

- Manufacturing facilities
- Small and medium-scale industries
- Industrial safety departments
- Factory supervisors
- Workplace risk monitoring
- Automated PPE compliance monitoring

## Project Objectives

1. Improve workplace safety through automated monitoring.
2. Reduce manual supervision requirements.
3. Identify PPE violations and hazardous situations.
4. Enable continuous worker monitoring and tracking.
5. Support proactive safety management through AI-driven insights.
6. Make intelligent industrial safety monitoring accessible to MSMEs.

## Future Scope

- Optimized edge deployment for resource-constrained environments.
- Improved detection under occlusion and challenging lighting conditions.
- Real-time alerts and notifications.
- Advanced multi-agent coordination.
- Predictive risk assessment.
- Scalable deployment across multiple industrial facilities.

## Contributing

Contributions and suggestions are welcome.

1. Fork the repository.
2. Create a feature branch.
3. Commit your changes.
4. Submit a Pull Request.

## License

This project is licensed under the MIT License.
---
SentinelEdge - Making Industrial Workplaces Smarter and Safer with AI.
