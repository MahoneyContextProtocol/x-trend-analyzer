#!/usr/bin/env python3
"""
X Trend Analyzer & Content Researcher
Main CLI and orchestrator.

Usage examples:
  python main.py --help
  python main.py --worldwide
  python main.py --country united-states --niche "cloud,aws,azure,kubernetes,ai" --output myreport.md
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS
import matplotlib.pyplot as plt

# ============== CONFIG ==============
DEFAULT_NICHE_KEYWORDS = [
    "cloud", "kubernetes", "aws", "azure", "gcp", "google cloud", "multi-cloud",
    "devops", "terraform", "docker", "ai", "llm", "infrastructure", "serverless",
    "platform engineering", "sre", "observability"
]

GETDAYTRENDS_BASE = "https://getdaytrends.com"
REPORTS_DIR = Path("reports")
DATA_DIR = Path("data")
IMAGES_DIR = REPORTS_DIR / "images"


def ensure_dirs():
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)


def get_trends_url(country: str = None, worldwide: bool = False) -> str:
    if worldwide or not country:
        return GETDAYTRENDS_BASE + "/"
    slug = country.lower().replace(" ", "-").replace("_", "-")
    return f"{GETDAYTRENDS_BASE}/{slug}/"


def fetch_trends(country: str = None, worldwide: bool = False, max_trends: int = 50) -> list[dict]:
    """Fetch and parse trends from getdaytrends.com using BeautifulSoup."""
    url = get_trends_url(country, worldwide)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    try:
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
    except Exception as e:
        print(f"Error fetching trends from {url}: {e}", file=sys.stderr)
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    trends = []

    # Parse main trends table(s) - structure is table > tr > td with rank and <a> for trend
    tables = soup.find_all("table")
    rank = 0
    seen = set()
    for table in tables:
        for row in table.find_all("tr"):
            tds = row.find_all("td")
            if len(tds) < 2:
                continue
            # Try to extract rank
            try:
                rank_text = tds[0].get_text(strip=True)
                if rank_text.isdigit():
                    rank = int(rank_text)
                else:
                    rank += 1
            except:
                rank += 1

            # Trend name from anchor
            a_tag = tds[1].find("a") if len(tds) > 1 else None
            if a_tag:
                name = a_tag.get_text(strip=True)
                if name and name not in seen and len(name) > 1:
                    seen.add(name)
                    trend_url = GETDAYTRENDS_BASE + a_tag.get("href", "")
                    trends.append({
                        "rank": rank,
                        "name": name,
                        "url": trend_url,
                        "source": "getdaytrends"
                    })
                    if len(trends) >= max_trends:
                        break
        if len(trends) >= max_trends:
            break

    # Fallback or supplement with 'Most Tweeted' / other sections if needed
    if not trends:
        # Simple fallback: look for any prominent links with # or trend-like
        for a in soup.find_all("a", href=re.compile(r"/trend/"))[:max_trends]:
            name = a.get_text(strip=True)
            if name and name not in seen:
                seen.add(name)
                trends.append({"rank": len(trends)+1, "name": name, "url": GETDAYTRENDS_BASE + a["href"], "source": "getdaytrends"})

    return trends[:max_trends]


def score_relevance(trend_name: str, niche_keywords: list[str]) -> float:
    """Simple relevance score based on keyword overlap (case insensitive)."""
    name_lower = trend_name.lower()
    score = 0.0
    for kw in niche_keywords:
        if kw.lower() in name_lower:
            score += 1.0
    # Bonus for exact or strong matches
    if any(kw.lower() == name_lower for kw in niche_keywords):
        score += 2.0
    return round(score, 2)


def load_history(history_days: int = 7) -> pd.DataFrame:
    """Load recent daily trend snapshots for recurring detection."""
    history_file = DATA_DIR / "trends_history.csv"
    if not history_file.exists():
        return pd.DataFrame(columns=["date", "rank", "name", "relevance"])
    df = pd.read_csv(history_file)
    df["date"] = pd.to_datetime(df["date"])
    cutoff = datetime.now() - timedelta(days=history_days)
    return df[df["date"] >= cutoff].copy()


def save_daily_snapshot(trends: list[dict], niche_keywords: list[str]):
    """Append today's trends to history CSV."""
    history_file = DATA_DIR / "trends_history.csv"
    today = datetime.now().strftime("%Y-%m-%d")
    records = []
    for t in trends:
        records.append({
            "date": today,
            "rank": t.get("rank", 0),
            "name": t["name"],
            "relevance": score_relevance(t["name"], niche_keywords)
        })
    new_df = pd.DataFrame(records)
    if history_file.exists():
        old_df = pd.read_csv(history_file)
        combined = pd.concat([old_df, new_df], ignore_index=True)
        # Dedup by date + name
        combined = combined.drop_duplicates(subset=["date", "name"], keep="last")
        combined.to_csv(history_file, index=False)
    else:
        new_df.to_csv(history_file, index=False)


def detect_recurring_rising(history_df: pd.DataFrame, current_trends: list[dict], min_days: int = 2) -> list[dict]:
    """Identify trends that appeared on multiple days or are rising in relevance."""
    if history_df.empty:
        return []
    # Count appearances per name in history
    counts = history_df.groupby("name").size().reset_index(name="days_appeared")
    recurring = counts[counts["days_appeared"] >= min_days]["name"].tolist()

    # Current top with high relevance
    current_names = {t["name"] for t in current_trends}
    rising = []
    for name in recurring:
        if name in current_names:
            recent = history_df[history_df["name"] == name].tail(3)
            if len(recent) >= 2:
                rising.append({
                    "name": name,
                    "days_appeared": int(counts[counts["name"] == name]["days_appeared"].values[0]),
                    "note": "Recurring in top trends"
                })
    return rising[:10]


def research_content(trend_name: str, max_results: int = 5) -> list[dict]:
    """Use DuckDuckGo to find context, news, explanations for why it's trending."""
    query = f"{trend_name} trending on X OR Twitter why OR news OR explained"
    results = []
    try:
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=max_results):
                results.append({
                    "title": r.get("title", ""),
                    "href": r.get("href", ""),
                    "body": r.get("body", "")[:200] + "..." if r.get("body") else ""
                })
    except Exception as e:
        print(f"Web research error for {trend_name}: {e}", file=sys.stderr)
    return results


def generate_chart(trends: list[dict], output_path: Path):
    """Generate a simple bar chart of top trends by rank (proxy for popularity)."""
    if not trends:
        return
    try:
        names = [t["name"][:30] + ("..." if len(t["name"]) > 30 else "") for t in trends[:15]]
        ranks = [t.get("rank", i+1) for i, t in enumerate(trends[:15])]
        # Invert rank for visual 'height' (lower rank = higher bar)
        heights = [51 - r for r in ranks]

        plt.figure(figsize=(10, 6))
        plt.barh(names[::-1], heights[::-1], color="#1DA1F2")  # X blue-ish
        plt.xlabel("Popularity Proxy (higher = more trending)")
        plt.title("Top X Trends Popularity Proxy")
        plt.tight_layout()
        plt.savefig(output_path, dpi=150, bbox_inches="tight")
        plt.close()
        print(f"Chart saved to {output_path}")
    except Exception as e:
        print(f"Chart generation failed: {e}", file=sys.stderr)


def generate_report(trends: list[dict], niche_keywords: list[str], history_df: pd.DataFrame,
                    recurring: list[dict], output_file: Path, country: str = "Worldwide"):
    """Generate a rich Markdown report."""
    ensure_dirs()
    chart_path = IMAGES_DIR / f"trends-chart-{datetime.now().strftime('%Y%m%d')}.png"
    generate_chart(trends, chart_path)

    lines = []
    lines.append(f"# X Trends & Content Insights Report — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"**Location**: {country} | **Niche focus**: {', '.join(niche_keywords[:8])}{'...' if len(niche_keywords) > 8 else ''}")
    lines.append("")
    lines.append("*Generated by automated X Trend Analyzer. Data from public sources.*")
    lines.append("")

    # Executive Summary
    lines.append("## Executive Summary")
    top_trend = trends[0]["name"] if trends else "N/A"
    niche_count = sum(1 for t in trends if score_relevance(t["name"], niche_keywords) > 0)
    lines.append(f"- **Top trend today**: {top_trend}")
    lines.append(f"- **Niche-relevant trends found**: {niche_count} / {len(trends)}")
    if recurring:
        lines.append(f"- **Recurring highlights**: {len(recurring)} topics persisting across recent days (see below)")
    lines.append("")

    # Top Trends Table
    lines.append("## Top Trends")
    lines.append("| Rank | Trend | Relevance to Niche | Link |")
    lines.append("|------|-------|--------------------|------|")
    for t in trends[:20]:
        rel = score_relevance(t["name"], niche_keywords)
        badge = "🔥 HIGH" if rel >= 2 else ("⭐ MED" if rel > 0 else "—")
        link = f"[View on X](https://x.com/explore) | [Details]({t.get('url', '#')})"
        lines.append(f"| {t.get('rank', '?')} | {t['name']} | {badge} ({rel}) | {link} |")
    lines.append("")

    # Niche Hotspots
    niche_trends = sorted(
        [t for t in trends if score_relevance(t["name"], niche_keywords) > 0],
        key=lambda x: score_relevance(x["name"], niche_keywords),
        reverse=True
    )
    if niche_trends:
        lines.append("## 🔥 Niche Hotspots (Multi-Cloud / Tech Relevant)")
        for t in niche_trends[:8]:
            rel = score_relevance(t["name"], niche_keywords)
            lines.append(f"- **{t['name']}** (relevance: {rel}) — [Search on X](https://x.com/search?q={requests.utils.quote(t['name'])})")
        lines.append("")

    # Recurring / Rising
    if recurring:
        lines.append("## 📈 Recurring & Rising Trends")
        lines.append("These topics have appeared multiple times recently — strong signals for ongoing conversations.")
        for r in recurring[:5]:
            lines.append(f"- **{r['name']}** — {r.get('note', '')} (seen on ~{r.get('days_appeared', '?')} recent days)")
        lines.append("")

    # Content Research Deep Dive
    lines.append("## 🔍 Content Research & Insights")
    lines.append("For top trends, here's context from the web to help you create timely, relevant content.")
    lines.append("")
    for t in trends[:5]:
        lines.append(f"### {t['rank']}. {t['name']}")
        research = research_content(t["name"])
        if research:
            lines.append("**Related news & context:**")
            for res in research[:3]:
                lines.append(f"- [{res['title']}]({res['href']}) — {res['body']}")
        else:
            lines.append("_No specific web results found quickly. Try searching the trend name directly._")
        # Content angles
        lines.append("**💡 Content Angles for X / Threads:**")
        lines.append(f"- Explain what {t['name']} means and why it's blowing up right now.")
        lines.append(f"- Share your take as a multi-cloud expert: how does this relate to cloud infrastructure, DevOps, or AI?")
        lines.append(f"- Poll your audience: 'Is {t['name']} the next big thing in tech?'")
        lines.append(f"- Thread: Key takeaways from top posts about {t['name']} + your analysis.")
        lines.append("")

    # Recommendations
    lines.append("## ✅ Recommendations & Opportunities")
    lines.append("- Engage early with top posts on these trends (reply thoughtfully, add unique multi-cloud perspective).")
    lines.append("- Create content around niche-relevant or recurring topics for better reach.")
    lines.append("- Monitor these for 2-3 days to see if they sustain (recurring signal = higher confidence).")
    lines.append("- Use this report as input for your content calendar.")
    lines.append("")

    # Footer
    lines.append("---")
    lines.append("*Report generated automatically. Data scraped from public trend aggregators. For production use consider official X API or Apify.*")
    lines.append(f"*Next run suggestion: tomorrow or set up the GitHub Action workflow.*")

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text("\n".join(lines), encoding="utf-8")
    print(f"Report saved to {output_file}")
    if chart_path.exists():
        print(f"  Includes chart: {chart_path}")


def main():
    parser = argparse.ArgumentParser(description="Automated X Trend Analyzer & Content Researcher")
    parser.add_argument("--country", type=str, default="united-states", help="Country slug e.g. united-states, india, brazil (see getdaytrends.com)")
    parser.add_argument("--worldwide", action="store_true", help="Fetch worldwide trends instead of country")
    parser.add_argument("--niche", type=str, default=",".join(DEFAULT_NICHE_KEYWORDS), help="Comma-separated niche keywords for relevance scoring")
    parser.add_argument("--max-trends", type=int, default=30, help="Max trends to fetch")
    parser.add_argument("--history-days", type=int, default=7, help="Days of history to load for recurring detection")
    parser.add_argument("--output", type=str, default=None, help="Output Markdown file path (default: reports/daily-YYYY-MM-DD.md)")
    parser.add_argument("--min-recurring-days", type=int, default=2, help="Min days a trend must appear to be 'recurring'")
    args = parser.parse_args()

    ensure_dirs()

    niche_keywords = [k.strip() for k in args.niche.split(",") if k.strip()]

    print(f"Fetching trends for {'Worldwide' if args.worldwide else args.country}...")
    trends = fetch_trends(
        country=None if args.worldwide else args.country,
        worldwide=args.worldwide,
        max_trends=args.max_trends
    )

    if not trends:
        print("No trends fetched. Check internet or site structure. Exiting.", file=sys.stderr)
        sys.exit(1)

    print(f"Fetched {len(trends)} trends.")

    # Save snapshot for history
    save_daily_snapshot(trends, niche_keywords)

    # Load history and detect recurring
    history_df = load_history(args.history_days)
    recurring = detect_recurring_rising(history_df, trends, args.min_recurring_days)

    # Output path
    if args.output:
        out_path = Path(args.output)
    else:
        out_path = REPORTS_DIR / f"daily-{datetime.now().strftime('%Y-%m-%d')}.md"

    country_label = "Worldwide" if args.worldwide else args.country.replace("-", " ").title()
    generate_report(trends, niche_keywords, history_df, recurring, out_path, country_label)

    print("\nDone! Open the report in your editor or GitHub for best viewing.")


if __name__ == "__main__":
    main()
