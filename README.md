# X Trend Analyzer & Content Researcher

Automated, recurring analyzer for X (Twitter) trends with deep content research capabilities. Perfect for staying ahead in tech, multi-cloud, AI, DevOps, and other niches.

## Features (v1)

- **Recurring Trend Fetching**: Scrapes public trend data from getdaytrends.com (worldwide or country-specific, zero API keys needed).
- **Niche Relevance Scoring**: Automatically highlights trends relevant to your focus areas (e.g., multi-cloud, Kubernetes, AWS, Azure, GCP, AI, infrastructure).
- **Recurring & Rising Trend Detection**: Tracks history to identify topics that persist or spike over days/weeks.
- **Content Research**: Uses free web search to find related news, explanations, and context for top trends.
- **Rich Reports**: Generates beautiful Markdown reports with tables, insights, content angles, and optional charts (matplotlib).
- **History & Git Tracking**: Daily reports committed via GitHub Actions for easy review of trends over time.
- **Fully Automated**: Run locally with cron or use built-in GitHub Actions workflow for daily/weekly runs with zero server management.
- **Customizable & Extensible**: Easy to add Apify for better data, X API for posts, LLM for advanced summaries/content ideas.

## Quick Start (Zero Cost, No Keys)

1. Clone the repo:
   ```bash
   git clone https://github.com/MahoneyContextProtocol/x-trend-analyzer.git
   cd x-trend-analyzer
   ```
2. (Recommended) Create virtualenv and install deps:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # or .venv\Scripts\activate on Windows
   pip install -r requirements.txt
   ```
3. Run a report:
   ```bash
   python main.py --country united-states --niche "cloud,kubernetes,aws,azure,gcp,devops,ai,terraform,docker,multi-cloud" --output reports/daily-$(date +%Y-%m-%d).md
   ```
   Or for worldwide:
   ```bash
   python main.py --worldwide --niche "multi-cloud,cloud computing" 
   ```

Reports will be saved in `reports/` folder. Open the .md in VS Code, GitHub, or any Markdown viewer for nice formatting (tables, emojis).

## Scheduling Recurring Runs

### Option A: GitHub Actions (Recommended - Fully Automated, Free)

The repo includes `.github/workflows/daily-report.yml`. It runs daily at 09:00 UTC (customizable), generates the report for US + your niche, commits it to `reports/`, and pushes.

- Go to your repo **Actions** tab to see runs and download artifacts.
- Reports accumulate in git history — perfect for spotting recurring trends!
- To customize schedule/params: edit the workflow file (cron, country, niche list).

### Option B: Local Cron (Linux/macOS)

```bash
# Edit crontab
crontab -e
# Add (example: daily at 9AM your time)
0 9 * * * cd /path/to/x-trend-analyzer && /path/to/.venv/bin/python main.py --country united-states --niche "cloud,kubernetes,aws,azure,gcp,ai" --output reports/daily-$(date +\%Y-\%m-\%d).md >> /tmp/trend-analyzer.log 2>&1
```

## Customization

- **Niche keywords**: Edit `--niche` arg or default in `main.py` (SEARCH_NICHE_KEYWORDS).
- **Location**: `--country united-states`, `--country india`, or `--worldwide`. See getdaytrends.com for supported slugs.
- **History days for recurring detection**: `--history-days 14`
- **Charts**: If matplotlib installed, auto-generates trend popularity proxy chart.
- **Advanced (future)**: Add your Apify token or X Bearer token in `.env` for richer tweet data, volumes, sentiment on actual posts, LLM summaries.

## Example Report Sections

- Executive Summary with key insights
- Top Trends (global or location) with relevance scores
- Niche Hotspots & Rising/Recurring Topics
- Deep Dive Content Research (news links, why trending context, content ideas for X posts)
- Recommendations & Next Steps

## Roadmap / How to Extend

- [ ] Integrate Apify Trends Scraper for exact tweet volumes, more locations, historical snapshots
- [ ] Add X API v2 support (Bearer token) for sampling recent posts, engagement metrics, influencer detection
- [ ] Optional OpenAI / xAI Grok API for AI-powered trend summarization, sentiment, and personalized content draft generation
- [ ] Export to PDF (fpdf2 or reportlab) or PPTX
- [ ] Auto-post summary thread to X (needs API keys)
- [ ] Web dashboard (Streamlit or Gradio)
- [ ] Database (SQLite/Postgres) for long-term analytics and ML trend forecasting

## Tech Stack

Python, Requests + BeautifulSoup4 (for trends), pandas, matplotlib (viz), duckduckgo-search (content research), GitHub Actions.

## Credits & License

Built to empower creators and professionals like @JoeyMultiCloud in the multi-cloud space. MIT license or similar. Contributions welcome!

---

*Note: This is v1 starter. Scraping public sites is for personal/educational use; respect robots.txt and site terms. For production heavy use, consider Apify or official APIs.*