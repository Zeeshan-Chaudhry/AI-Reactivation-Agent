# Composio + CrewAI Integration Guide

A comprehensive, step-by-step guide on how to integrate **Composio** (v0.11.x) with **CrewAI** (v1.9.x) to give your AI agents the ability to interact with external apps like Google Docs, Google Drive, Gmail, Slack, and 100+ other services.

---

## Table of Contents

1. [Overview — How It Works](#1-overview--how-it-works)
2. [Prerequisites](#2-prerequisites)
3. [Step 1 — Install Dependencies](#step-1--install-dependencies)
4. [Step 2 — Set Up Composio Account & API Key](#step-2--set-up-composio-account--api-key)
5. [Step 3 — Connect Your Apps in Composio](#step-3--connect-your-apps-in-composio)
6. [Step 4 — Configure Environment Variables](#step-4--configure-environment-variables)
7. [Step 5 — Update crew.py to Load Composio Tools](#step-5--update-crewpy-to-load-composio-tools)
8. [Step 6 — Define Your Agent in agents.yaml](#step-6--define-your-agent-in-agentsyaml)
9. [Step 7 — Define Your Task in tasks.yaml](#step-7--define-your-task-in-tasksyaml)
10. [Step 8 — Wire Everything Together](#step-8--wire-everything-together)
11. [Step 9 — Choose the Right LLM](#step-9--choose-the-right-llm)
12. [Step 10 — Run It](#step-10--run-it)
13. [Full Working Example](#full-working-example)
14. [Key Concepts & Gotchas](#key-concepts--gotchas)
15. [Available Composio Apps](#available-composio-apps)

---

## 1. Overview — How It Works

Composio acts as a **middleware** between your CrewAI agents and external apps. Instead of directly calling the Google Docs API, your agent talks to Composio, which handles authentication, API formatting, and execution.

### Architecture Flow

```
CrewAI Agent
    ↓ calls meta-tools
Composio Session (session.tools())
    ↓ returns meta-tools to the agent:
    │   • COMPOSIO_SEARCH_TOOLS      → agent discovers available tools
    │   • COMPOSIO_MULTI_EXECUTE_TOOL → agent executes discovered tools
    │   • COMPOSIO_MANAGE_CONNECTIONS → agent can check connection status
    ↓
Composio API
    ↓ handles OAuth, API calls, etc.
External App (Google Docs, Gmail, Slack, etc.)
```

### Important: How Composio 0.11.x Meta-Tools Work

In Composio **v0.11.x**, `session.tools()` does **NOT** return app-specific tools directly (e.g., `GOOGLEDOCS_CREATE_DOCUMENT`). Instead, it returns **meta-tools** — orchestration tools that let the agent **discover and execute** app-specific tools at runtime.

The flow inside the agent is:
1. Agent calls `COMPOSIO_SEARCH_TOOLS` → searches for the right tool (e.g., "googledocs create document")
2. Agent calls `COMPOSIO_MULTI_EXECUTE_TOOL` → executes the tool it found
3. Agent gets the result back (e.g., document ID, file URL)

This means your **task description must guide the agent through this 2-step process** explicitly.

---

## 2. Prerequisites

Before starting, make sure you have:

- **Python** 3.10–3.13
- **CrewAI** project scaffolded (via `crewai create crew my_project`)
- A **Composio account** at [app.composio.dev](https://app.composio.dev)
- An **OpenRouter account** (or any LLM provider) with an API key
- An LLM that supports **tool/function calling** (see [Step 9](#step-9--choose-the-right-llm))

---

## Step 1 — Install Dependencies

Update your `pyproject.toml` to include Composio alongside CrewAI:

```toml
[project]
name = "my_project"
version = "0.1.0"
description = "My CrewAI project with Composio integration"
authors = [{ name = "Your Name", email = "you@example.com" }]
requires-python = ">=3.10,<3.14"
dependencies = [
    "crewai[tools,litellm]==1.9.3",
    "litellm>=1.74.9",
    "composio-crewai>=0.11.0"
]
```

### Why these specific versions?

| Dependency | Why |
|---|---|
| `crewai[tools,litellm]==1.9.3` | The `litellm` extra is required — without it, CrewAI cannot route to LLM providers like OpenRouter |
| `litellm>=1.74.9` | CrewAI 1.9.3 needs this specific version range for LiteLLM's internal modules to work |
| `composio-crewai>=0.11.0` | The CrewAI provider plugin for Composio |

After updating `pyproject.toml`, rebuild your virtual environment:

```bash
rm -rf .venv
crewai run
```

> CrewAI's `crewai run` command automatically creates the `.venv` and installs dependencies via `uv` if the `.venv` doesn't exist.

---

## Step 2 — Set Up Composio Account & API Key

1. Go to [app.composio.dev](https://app.composio.dev) and sign up / log in
2. Navigate to **Settings** → **API Keys**
3. Copy your API key (starts with `ak_`)
4. Note your **User ID** — you'll find this in the Composio dashboard (format: `pg-test-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`)

---

## Step 3 — Connect Your Apps in Composio

This is where you authorize Composio to access external apps on your behalf.

1. Go to [app.composio.dev](https://app.composio.dev) → **Auth Configs**
2. Click **+ Create Auth Config** for each app you want to use (e.g., Google Docs, Google Drive)
3. Follow the OAuth flow to authorize access

### Critical: Entity Linking

When your CrewAI code creates a session with `composio.create(user_id="your-user-id")`, the app connections **must be linked to that same user ID**. If there's a mismatch, the agent will say the toolkit is not connected.

If you see a message like:
```
Please click on the following link to connect your Google Docs account: [Connect googledocs](https://connect.composio.dev/link/lk_xxxx)
```

**Click that link!** It connects the app to your specific entity/user ID. This is normal the first time.

---

## Step 4 — Configure Environment Variables

Create a `.env` file in your project root:

```bash
# LLM Provider - OpenRouter
OPENROUTER_API_KEY=sk-or-v1-your-openrouter-key-here
MODEL=openrouter/google/gemini-2.5-flash

# Composio
COMPOSIO_API_KEY=ak_your-composio-api-key-here
COMPOSIO_USER_ID=pg-test-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
```

### Environment Variable Reference

| Variable | Purpose | Where to Get It |
|---|---|---|
| `OPENROUTER_API_KEY` | Authenticates with your LLM provider | [openrouter.ai/settings/keys](https://openrouter.ai/settings/keys) |
| `MODEL` | Which LLM model to use for all agents | See [Step 9](#step-9--choose-the-right-llm) |
| `COMPOSIO_API_KEY` | Authenticates with Composio's API | [app.composio.dev](https://app.composio.dev) → Settings → API Keys |
| `COMPOSIO_USER_ID` | Identifies which user's app connections to use | Composio dashboard → Connected Accounts |

---

## Step 5 — Update crew.py to Load Composio Tools

This is the core integration. You initialize Composio in your crew's `__init__` method and store the tools for later use by agents.

```python
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from crewai.agents.agent_builder.base_agent import BaseAgent
from typing import List
import os

# Composio imports — only these two are needed
from composio import Composio
from composio_crewai import CrewAIProvider


@CrewBase
class MyProjectCrew():
    """My CrewAI project with Composio integration"""

    agents: List[BaseAgent]
    tasks: List[Task]

    def __init__(self):
        # Initialize Composio with the CrewAI provider
        composio = Composio(provider=CrewAIProvider())

        # Create a session for your user — this links to your app connections
        user_id = os.getenv("COMPOSIO_USER_ID", "default")
        session = composio.create(user_id=user_id)

        # Get meta-tools — these let the agent discover and execute app tools
        self.composio_tools = session.tools()
```

### What `session.tools()` Returns

In Composio v0.11.x, this returns **6 meta-tools**:

| Meta-Tool | Purpose |
|---|---|
| `COMPOSIO_SEARCH_TOOLS` | Search for available app-specific tools (e.g., "googledocs create") |
| `COMPOSIO_MULTI_EXECUTE_TOOL` | Execute one or more discovered tools |
| `COMPOSIO_MANAGE_CONNECTIONS` | Check/manage app connections |
| `COMPOSIO_GET_TOOL_SCHEMAS` | Get detailed schemas for discovered tools |
| `COMPOSIO_REMOTE_BASH_TOOL` | Execute bash commands remotely |
| `COMPOSIO_REMOTE_WORKBENCH` | Work with remote environments |

Your agent uses `COMPOSIO_SEARCH_TOOLS` to find the right tool, then `COMPOSIO_MULTI_EXECUTE_TOOL` to run it.

---

## Step 6 — Define Your Agent in agents.yaml

Create an agent whose role is specifically about using the external app. Be clear about what it does:

```yaml
# config/agents.yaml

writer:
  role: >
    Google Drive Document Writer
  goal: >
    Take the finalized report and save it as a new Google Doc in the root
    of the user's Google Drive, named after the research topic.
  backstory: >
    You are an expert at working with Google Drive. You specialize in creating
    and writing documents so that research and reports are always saved and
    accessible. You never summarize or truncate — you write the full content
    exactly as given to you.
```

### Tips for Agent Definitions

- **Be specific about the app** — mention "Google Drive" or "Google Docs" explicitly
- **Define clear boundaries** — "you never summarize or truncate"
- **State the goal clearly** — "save it as a new Google Doc"

---

## Step 7 — Define Your Task in tasks.yaml

This is the **most critical step**. Because Composio v0.11.x uses meta-tools, you must **explicitly tell the agent the 2-step process**:

```yaml
# config/tasks.yaml

write_to_drive_task:
  description: >
    You have been given a completed report about {topic}. Save it as a new Google Doc.
    You MUST complete ALL of these steps before giving your Final Answer:

    Step 1: Call COMPOSIO_SEARCH_TOOLS to search for "googledocs create document".
    Step 2: Call COMPOSIO_MULTI_EXECUTE_TOOL to execute the Google Docs create
    document tool you found, passing the title "{topic}" and the full report as content.
    Step 3: ONLY after step 2 returns a successful result with a document ID,
    give your Final Answer with that document ID.

    IMPORTANT: Do NOT give a Final Answer until you have COMPLETED step 2.
    If you give a Final Answer before executing the tool, you have FAILED the task.
  expected_output: >
    The document ID or URL of the newly created Google Doc, as returned by the
    COMPOSIO_MULTI_EXECUTE_TOOL execution result.
  agent: writer
```

### Why Such Detailed Instructions?

Without explicit step-by-step guidance, agents will often:
1. **Hallucinate success** — say "I created the document!" without calling any tool
2. **Give Final Answer prematurely** — plan to execute the tool but output the plan as the final answer
3. **Skip the execute step** — find the tool via search but never actually call it

The key line is:
> *"Do NOT give a Final Answer until you have COMPLETED step 2."*

This prevents the agent from ending the task before the real work is done.

---

## Step 8 — Wire Everything Together

Back in `crew.py`, connect the agent to the tools and add it to the crew:

```python
    # In your crew class...

    @agent
    def writer(self) -> Agent:
        return Agent(
            config=self.agents_config['writer'],
            tools=self.composio_tools,   # ← Pass the Composio meta-tools here
            max_iter=20,                 # ← Give enough iterations for the 2-step flow
            verbose=True
        )

    @task
    def write_to_drive_task(self) -> Task:
        return Task(
            config=self.tasks_config['write_to_drive_task'],
        )

    @crew
    def crew(self) -> Crew:
        """Creates the crew"""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
```

### Why `max_iter=20`?

The default iteration limit (typically ~5-10) may not be enough for the agent to:
1. Call `COMPOSIO_SEARCH_TOOLS` (iteration 1-2)
2. Process the search results (iteration 3)
3. Call `COMPOSIO_MULTI_EXECUTE_TOOL` (iteration 4-5)
4. Handle any retries or errors (iterations 6+)

Setting `max_iter=20` gives the agent plenty of room to complete the multi-step tool calling flow.

---

## Step 9 — Choose the Right LLM

**This is critical.** Not all LLMs support tool/function calling. If the model doesn't support it, the agent will **hallucinate** tool results instead of actually calling them.

### Recommended Models (via OpenRouter)

| Model | Tool Calling | Cost | Recommended For |
|---|---|---|---|
| `openrouter/google/gemini-2.5-flash` | ✅ Excellent | Paid (cheap) | **Best overall choice** |
| `openrouter/google/gemini-2.5-pro-preview` | ✅ Excellent | Paid | Complex tasks |
| `openrouter/openai/gpt-4o-mini` | ✅ Excellent | Paid (cheap) | Great alternative |
| `openrouter/meta-llama/llama-3.3-70b-instruct:free` | ✅ Good | Free | Budget option (rate limited) |

### Models to AVOID for Tool Calling

| Model | Issue |
|---|---|
| `arcee-ai/trinity-large-preview:free` | Does not support function calling — will hallucinate |
| Small/instruct-only models | Often don't understand tool schemas |
| Models without function calling spec | Cannot properly format tool calls |

### How to Know If Your Model Supports Tool Calling

If you see output like:
```
Final Output: The Google Doc titled "AI LLMs" has been successfully created with
Document ID: 1AqB2c3D4e5F6g7H8i9J0k...
```
...but **no actual `✅ Tool Execution Completed` message** in the verbose output, the model is **hallucinating**. Switch to a model that supports tool calling.

---

## Step 10 — Run It

```bash
crewai run
```

### What to Look For in the Output

A **successful** run will show:

```
╭────────────── ✅ Tool Execution Completed (#1) ──────────────╮
╰──────────────────────────────────────────────────────────────╯
```

This confirms the agent actually called a Composio tool. You can also verify in the **Composio dashboard** → **Logs** tab.

A **failed/hallucinated** run will show a plausible-looking output but **no** `✅ Tool Execution Completed` message, and the document won't appear in your Google Drive.

---

## Full Working Example

Here's the complete set of files for a working CrewAI + Composio project that researches a topic, writes a report, and saves it as a Google Doc:

### `.env`

```bash
# LLM Provider - OpenRouter
OPENROUTER_API_KEY=sk-or-v1-your-key-here
MODEL=openrouter/google/gemini-2.5-flash

# Composio
COMPOSIO_API_KEY=ak_your-composio-key-here
COMPOSIO_USER_ID=pg-test-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
```

### `pyproject.toml`

```toml
[project]
name = "my_first_crew"
version = "0.1.0"
description = "my_first_crew using crewAI"
authors = [{ name = "Your Name", email = "you@example.com" }]
requires-python = ">=3.10,<3.14"
dependencies = [
    "crewai[tools,litellm]==1.9.3",
    "litellm>=1.74.9",
    "composio-crewai>=0.11.0"
]

[project.scripts]
my_first_crew = "my_first_crew.main:run"
run_crew = "my_first_crew.main:run"
train = "my_first_crew.main:train"
replay = "my_first_crew.main:replay"
test = "my_first_crew.main:test"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.crewai]
type = "crew"
```

### `src/my_first_crew/crew.py`

```python
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from crewai.agents.agent_builder.base_agent import BaseAgent
from typing import List
import os

from composio import Composio
from composio_crewai import CrewAIProvider


@CrewBase
class MyFirstCrew():
    """MyFirstCrew crew"""

    agents: List[BaseAgent]
    tasks: List[Task]

    def __init__(self):
        # Set up Composio — session.tools() returns meta-tools that let
        # the agent search for and execute Google Docs/Drive tools at runtime
        composio = Composio(provider=CrewAIProvider())
        user_id = os.getenv("COMPOSIO_USER_ID", "default")
        session = composio.create(user_id=user_id)
        self.drive_tools = session.tools()

    @agent
    def researcher(self) -> Agent:
        return Agent(
            config=self.agents_config['researcher'],
            verbose=True
        )

    @agent
    def reporting_analyst(self) -> Agent:
        return Agent(
            config=self.agents_config['reporting_analyst'],
            verbose=True
        )

    @agent
    def writer(self) -> Agent:
        return Agent(
            config=self.agents_config['writer'],
            tools=self.drive_tools,    # Composio meta-tools
            max_iter=20,               # Enough iterations for search + execute
            verbose=True
        )

    @task
    def research_task(self) -> Task:
        return Task(
            config=self.tasks_config['research_task'],
        )

    @task
    def reporting_task(self) -> Task:
        return Task(
            config=self.tasks_config['reporting_task'],
            output_file='report.md'
        )

    @task
    def write_to_drive_task(self) -> Task:
        return Task(
            config=self.tasks_config['write_to_drive_task'],
        )

    @crew
    def crew(self) -> Crew:
        """Creates the MyFirstCrew crew"""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
```

### `src/my_first_crew/config/agents.yaml`

```yaml
researcher:
  role: >
    {topic} Senior Data Researcher
  goal: >
    Uncover cutting-edge developments in {topic}
  backstory: >
    You're a seasoned researcher with a knack for uncovering the latest
    developments in {topic}. Known for your ability to find the most relevant
    information and present it in a clear and concise manner.

reporting_analyst:
  role: >
    {topic} Reporting Analyst
  goal: >
    Create detailed reports based on {topic} data analysis and research findings
  backstory: >
    You're a meticulous analyst with a keen eye for detail. You're known for
    your ability to turn complex data into clear and concise reports, making
    it easy for others to understand and act on the information you provide.

writer:
  role: >
    Google Drive Document Writer
  goal: >
    Take the finalized report and save it as a new Google Doc in the root
    of the user's Google Drive, named after the research topic.
  backstory: >
    You are an expert at working with Google Drive. You specialize in creating
    and writing documents so that research and reports are always saved and
    accessible. You never summarize or truncate — you write the full content
    exactly as given to you.
```

### `src/my_first_crew/config/tasks.yaml`

```yaml
research_task:
  description: >
    Conduct a thorough research about {topic}
    Make sure you find any interesting and relevant information given
    the current year is {current_year}.
  expected_output: >
    A list with 10 bullet points of the most relevant information about {topic}
  agent: researcher

reporting_task:
  description: >
    Review the context you got and expand each topic into a full section for a report.
    Make sure the report is detailed and contains any and all relevant information.
  expected_output: >
    A fully fledged report with the main topics, each with a full section of information.
    Formatted as markdown without '```'
  agent: reporting_analyst

write_to_drive_task:
  description: >
    You have been given a completed report about {topic}. Save it as a new Google Doc.
    You MUST complete ALL of these steps before giving your Final Answer:

    Step 1: Call COMPOSIO_SEARCH_TOOLS to search for "googledocs create document".
    Step 2: Call COMPOSIO_MULTI_EXECUTE_TOOL to execute the Google Docs create
    document tool you found, passing the title "{topic}" and the full report as content.
    Step 3: ONLY after step 2 returns a successful result with a document ID,
    give your Final Answer with that document ID.

    IMPORTANT: Do NOT give a Final Answer until you have COMPLETED step 2.
    If you give a Final Answer before executing the tool, you have FAILED the task.
  expected_output: >
    The document ID or URL of the newly created Google Doc, as returned by the
    COMPOSIO_MULTI_EXECUTE_TOOL execution result.
  agent: writer
```

### `src/my_first_crew/main.py`

```python
#!/usr/bin/env python
import sys
import warnings

from datetime import datetime

from my_first_crew.crew import MyFirstCrew

warnings.filterwarnings("ignore", category=SyntaxWarning, module="pysbd")


def run():
    """Run the crew."""
    inputs = {
        'topic': 'AI LLMs',
        'current_year': str(datetime.now().year)
    }

    try:
        MyFirstCrew().crew().kickoff(inputs=inputs)
    except Exception as e:
        raise Exception(f"An error occurred while running the crew: {e}")
```

---

## Key Concepts & Gotchas

### 1. Meta-Tools vs Direct Tools
Composio v0.11.x uses a meta-tool architecture. `session.tools()` returns orchestration tools, NOT app-specific tools. Your task instructions must guide the agent to use `COMPOSIO_SEARCH_TOOLS` → `COMPOSIO_MULTI_EXECUTE_TOOL`.

### 2. Model Must Support Tool/Function Calling
If your LLM doesn't support function calling, agents will **hallucinate** tool results. Use Gemini 2.5 Flash, GPT-4o-mini, or Llama 3.3 70B.

### 3. Entity ID Must Match
Your `COMPOSIO_USER_ID` must match the entity that authorized the app in Composio. If there's a mismatch, the agent will say the toolkit is not connected.

### 4. Prompt Engineering Is Everything
The more explicit your task description, the better. Always:
- Tell the agent exactly which tools to call and in what order
- Say "do NOT give a Final Answer until step X is complete"
- Specify what the expected output should contain (document ID, URL, etc.)

### 5. `max_iter` for Multi-Step Tool Flows
The default iteration limit may not be enough for search → execute flows. Set `max_iter=20` on agents that use Composio tools.

### 6. Composio Acts as a Middleman
```
Your Code → Composio SDK → Composio API → External App API
```
You never need to handle OAuth tokens, API endpoints, or request formatting yourself. Composio manages all of that. You just connect the app once in the dashboard.

### 7. Auth Config vs MCP Config
- **Auth Config** (what we use here): For SDK-based integrations (Python, CrewAI, LangChain)
- **MCP Config**: For MCP-compatible clients (Claude Desktop, Cursor, n8n)

Both work — Auth Config + SDK is simpler for Python-based CrewAI projects.

---

## Available Composio Apps

Composio supports 100+ apps. Here are some popular ones you can connect:

| Category | Apps |
|---|---|
| **Google** | Google Docs, Google Drive, Google Sheets, Gmail, Google Calendar |
| **Communication** | Slack, Discord, Microsoft Teams |
| **Dev Tools** | GitHub, GitLab, Jira, Linear, Notion |
| **CRM** | Salesforce, HubSpot |
| **Social** | Twitter/X, LinkedIn |
| **Productivity** | Trello, Asana, Todoist |
| **Storage** | Dropbox, OneDrive, Box |

To use any of these, just:
1. Connect it in the Composio dashboard (Auth Configs)
2. Authorize it for your entity/user ID
3. Update your task description to reference the right tool names

Browse all available apps at: [app.composio.dev](https://app.composio.dev) → **Browse All Toolkits**

---

*Last updated: March 3, 2026*
