# Senior AI Analyst *(in development)*

**An agent that investigates e-commerce problems like a senior analyst: it asks *why*, queries the data through MCP, and answers with charts, tables and evidence.**

*Agentic AI · MCP · SQL · LLM · FastAPI · Power BI*

A manager asks a question in plain English; an AI agent queries the e-commerce warehouse through **MCP**, finds the root cause,
and answers with KPI tiles, an explanation, interactive charts and tables, with the SQL behind every number.

- **Data:** Olist, a Brazilian online marketplace: ~100,000 real orders, 2016-2018, 9 linked tables (Kaggle).
- **Stack:** DuckDB warehouse · MCP server · OpenAI agent (Agents SDK) · FastAPI backend · HTML/CSS/JS chat front end (Apache ECharts) · Power BI.
- **Status:** data downloaded and profiled; warehouse, analytics and agent in progress.

First findings from the raw data:
- Late orders average **2.57★** in reviews vs **4.29★** on time; **54%** of late orders get 1-2 stars vs **9%**.
- Only **3.1%** of customers ever order again.
- Late-delivery rate spiked to **21.4%** in March 2018 (16.0% in February; 5-8% in most months) and **14.3%** in November 2017.

```bash
python scripts/download_data.py     # needs a Kaggle API token
```
