# NetMind — Multi-Vendor Network Intelligence Platform

An AI-powered network engineering assistant that answers questions, generates exam questions, troubleshoots issues, and writes automation scripts — all from your own vendor documentation.

## What It Does

- **Learn Mode** — Ask anything about network engineering. Get answers sourced directly from your documentation with citations.
- **Troubleshoot Mode** — Describe a network issue. Get step-by-step diagnosis with vendor-specific commands.
- **Quiz Mode** — Generate HCIP/CCNP-style exam questions from any topic. Get evaluated and tracked.
- **Code Generator** — Describe what you want to configure. Get a ready-to-run Netmiko or NAPALM script.
- **Topology Visualizer** — Automatically draws network diagrams when topology is detected in answers.
- **Multi-Vendor** — Filter by Huawei, Cisco, Juniper, or query all vendors at once.
- **Upload Documents** — Add any PDF or Markdown file through the UI and it joins the knowledge base instantly.

## Stack

| Layer | Technology |
|-------|-----------|
| Orchestration | LangChain |
| Embeddings | HuggingFace all-MiniLM-L6-v2 (local, free) |
| Vector DB | ChromaDB (local, persistent) |
| LLM | Google Gemini 2.5 Flash (free tier) |
| Frontend | Streamlit |
| Automation | Netmiko + NAPALM |
| Export | ReportLab (PDF) |

## Setup

### 1. Clone and install

```bash
git clone https://github.com/yourusername/netmind.git
cd netmind
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Open `.env` and add your Google AI Studio API key:
```
GOOGLE_API_KEY=your_key_here
```

Get a free key at: https://aistudio.google.com

### 3. Add your documents

```
docs/
└── markdown/
    ├── huawei/
    │   └── hcip_datacom_core.md
    └── cisco/
        └── ccna_routing.md
```

### 4. Run

```bash
python main.py
```

Open http://localhost:8501 in your browser.

### Force rebuild database

```bash
python scripts/rebuild_db.py
```

## Adding New Documents

Drop any `.md` or `.pdf` file into the correct vendor folder under `docs/markdown/` and restart the app. The system detects new files automatically and only processes what's new — existing documents are not re-embedded.

You can also upload documents directly through the sidebar in the running app.

## Project Structure

```
netmind/
├── src/
│   ├── config.py          Settings management
│   ├── ingestion.py       Document loading and chunking
│   ├── retrieval.py       ChromaDB management and search
│   ├── engine.py          RAG query pipeline
│   ├── memory.py          Conversation history
│   ├── quiz.py            Question generation and evaluation
│   ├── code_generator.py  Netmiko/NAPALM script generation
│   ├── topology.py        Network diagram rendering
│   └── export.py          PDF export
├── frontend/
│   └── app.py             Streamlit UI
├── scripts/
│   └── rebuild_db.py      Force database rebuild
├── docs/markdown/         Your vendor documentation
├── data/
│   ├── chroma_db/         Vector database (auto-generated)
│   ├── exports/           Generated scripts and PDFs
│   └── cache/             File registry for incremental loading
├── main.py                Entry point
├── requirements.txt
└── .env.example
```

## Supported Vendors

- Huawei (HCIP, HCIA, HCIE, device manuals)
- Cisco (CCNA, CCNP, device guides)
- Juniper
- MikroTik
- Any vendor with markdown or PDF documentation

## License

MIT
