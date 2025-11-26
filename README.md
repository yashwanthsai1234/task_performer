# Visual UI Agent

> A production-quality visual UI agent that automates web applications using natural language commands, powered by LangGraph, Playwright, and GPT-4/Gemini.

## 🏗️ Architecture

**4-Node LangGraph System:**

```
┌─────────────────────────────────────────────────────┐
│                   USER INPUT                         │
│  "Create a project called RocketLaunch"             │
└──────────────────┬──────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────┐
│  NODE 1: PLANNER (GPT-4/Gemini)                     │
│  • Breaks task into executable steps                │
│  • Identifies CSS selectors                         │
│  • Plans screenshot checkpoints                     │
└──────────────────┬──────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────┐
│  NODE 2: EXECUTOR (Playwright)                      │
│  • Clicks, types, navigates                         │
│  • Smart wait for DOM stability                     │
│  • Detects modals/toasts/dropdowns                  │
│  • Captures screenshots at key moments              │
└──────────────────┬──────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────┐
│  NODE 3: VISUAL REASONER (Vision LLM)               │
│  • Analyzes screenshots                             │
│  • Verifies action success                          │
│  • Generates professional captions                  │
└──────────────────┬──────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────┐
│  NODE 4: DECIDER (GPT-4/Gemini)                     │
│  • Continue to next step?                           │
│  • Retry current step?                              │
│  • Task complete?                                   │
└──────────────────┬──────────────────────────────────┘
                   │
                   ▼ (loop until complete)
            ┌──────┴──────┐
            │   SUCCESS   │
            │  + Screenshots │
            │  + Summary.md  │
            └─────────────┘
```

## 🚀 Quick Start

### 1. Installation

```bash
# Install dependencies
make install

# Install Playwright browser (in your active virtual environment)
playwright install chromium
```

### 2. Configuration

```bash
# Copy environment template
cp .env.example .env

# Add your API keys in .env:
# - GEMINI_API_KEY or OPENAI_API_KEY (required)
# - PRIMARY_MODEL and FALLBACK_MODEL (optional)
```

### 3. Run Tasks

See [TASK_COMMANDS.md](TASK_COMMANDS.md) for example tasks.

```bash
# Example:
python run.py "Create a project called Demo" --app linear
```

## 📂 Output Structure

```
dataset/
├── linear_screenshots/       # All screenshots for Linear
│   ├── step_01.png
│   ├── step_02.png
│   └── ...
│
├── linear_summary/           # Descriptions for Linear
│   └── screenshots_summary.md
│
├── notion_screenshots/       # All screenshots for Notion
│   └── ...
│
└── notion_summary/           # Descriptions for Notion
    └── screenshots_summary.md
```

## 🎯 Features

- ✅ Multi-app support (Linear, Notion, Asana, etc.)
- ✅ Natural language task execution
- ✅ Automatic screenshot capture with AI-generated captions
- ✅ Smart DOM stability detection
- ✅ Modal/toast/dropdown detection
- ✅ Cookie persistence (one-time login)
- ✅ LLM fallback (GPT-4 ↔ Gemini)
- ✅ Production-ready error handling

## 🛠️ Tech Stack

- **LangGraph** - Stateful agent orchestration
- **Playwright** - Browser automation
- **LiteLLM** - Model-agnostic LLM calls
- **GPT-4o / Gemini 2.0 Flash** - Vision + reasoning
- **Python 3.10+** - Modern async/await

## 📄 Documentation

- [TASK_COMMANDS.md](TASK_COMMANDS.md) - Example tasks to run
- `.env.example` - Configuration template

## 🤝 Support

For issues or questions, please check the GitHub issues page.
