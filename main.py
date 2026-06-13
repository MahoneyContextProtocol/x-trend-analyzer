#!/usr/bin/env python3
"""
X Trend Analyzer & Content Researcher
Main CLI and orchestrator. v1.1

See README.md for full usage and setup.
"""

import argparse
import json
import os
import re
import sys
import urllib.parse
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
    "platform engineering", "sre", "observability", "multi cloud"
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
    slug = re.sub(r'[^a-z0-9-]', '-', country.lower().strip())
    return f"{GETDAYTRENDS_BASE}/{slug}/"


def fetch_trends(country: str = None, worldwide: bool = False, max_trends: int = 50) -> list[dict]:
    """Fetch and parse current trending topics from getdaytrends.com.
    Robust parser for table-based layout with ranks and trend links.
    """
    url = get_trends_url(country, worldwide)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
        )
    }
    try:
        resp = requests.get(url, headers=headers, timeout=20)
        resp.raise_for_status()
    except Exception as e:
        print(f"[ERROR] Fetching {url}: {e}", file=sys.stderr)
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    trends = []
    seen = set()

    # Primary parsing: look for tables containing trend data
    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            tds = row.find_all("td")
            if len(tds) < 2:
                continue
            # Rank
            rank = None
            rank_text = tds[0].get_text(strip=True)
            if rank_text.isdigit():
                rank = int(rank_text)
            # Trend name & link
            a = tds[1].find("a", href=True)
            if a:
                name = a.get_text(strip=True)
                href = a["href"]
                if name and len(name) > 1 and name not in seen:
                    seen.add(name)
                    full_url = GETDAYTRENDS_BASE + href if href.startswith("/") else href
                    trends.append({
                        "rank": rank or len(trends) + 1,
                        "name": name,
                        "url": full_url,
                        "source": "getdaytrends"
                    })
                    if len(trends) >= max_trends:
                        return trends

    # Fallback: any /trend/ links
    if len(trends) < 10:
        for a in soup.find_all("a", href=re.compile(r"/trend/")):
            name = a.get_text(strip=True)
            if name and name not in seen and len(name) > 1:
                seen.add(name)
                full_url = GETDAYTRENDS_BASE + a["href"] if a["href"].startswith("/") else a["href"]
                trends.append({
                    "rank": len(trends) + 1,
                    "name": name,
                    "url": full_url,
                    "source": "getdaytrends-fallback"
                })
                if len(trends) >= max_trends:
                    break

    return trends[:max_trends]


def score_relevance(trend_name: str, niche_keywords: list[str]) -> float:
    name_lower = trend_name.lower()
    score = sum(1.0 for kw in niche_keywords if kw.lower() in name_lower)
    if any(kw.lower() == name_lower for kw in niche_keywords):
        score += 2.0
    return round(min(score, 5.0), 2)  # Cap for display


def load_history(history_days: int = 7) -> pd.DataFrame:
    history_file = DATA_DIR / "trends_history.csv"
    if not history_file.exists():
        return pd.DataFrame(columns=["date", "rank", "name", "relevance"])
    try:
        df = pd.read_csv(history_file)
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        cutoff = datetime.now() - timedelta(days=history_days)
        return df[df["date"] >= cutoff].dropna(subset=["date"]).copy()
    except Exception:
        return pd.DataFrame(columns=["date", "rank", "name", "relevance"])


def save_daily_snapshot(trends: list[dict], niche_keywords: list[str]):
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
        try:
            old_df = pd.read_csv(history_file)
            combined = pd.concat([old_df, new_df], ignore_index=True)
            combined = combined.drop_duplicates(subset=["date", "name"], keep="last")
            combined.to_csv(history_file, index=False)
        except Exception:
            new_df.to_csv(history_file, index=False)
    else:
        new_df.to_csv(history_file, index=False)


def detect_recurring_rising(history_df: pd.DataFrame, current_trends: list[dict], min_days: int = 2) -> list[dict]:
    if history_df.empty or "name" not in history_df.columns:
        return []
    try:
        counts = history_df.groupby("name").size().reset_index(name="days_appeared")
        recurring_names = counts[counts["days_appeared"] >= min_days]["name"].tolist()
        current_names = {t["name"] for t in current_trends}
        result = []
        for name in recurring_names:
            if name in current_names:
                result.append({
                    "name": name,
                    "days_appeared": int(counts[counts["name"] == name]["days_appeared"].iloc[0]),
                    "note": "Appeared on multiple recent days — strong recurring signal"
                })
        return result[:8]
    except Exception:
        return []


def research_content(trend_name: str, max_results: int = 4) -> list[dict]:
    query = f"why is {trend_name} trending on X Twitter" 
    results = []
    try:
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=max_results, region="us-en"):
                results.append({
                    "title": r.get("title", ""),
                    "href": r.get("href", ""),
                    "body": (r.get("body", "")[:180] + "...") if r.get("body") else ""
                })
    except Exception as e:
        print(f"[WARN] Research failed for '{trend_name}': {e}", file=sys.stderr)
    return results


def generate_chart(trends: list[dict], output_path: Path):
    if not trends:
        return False
    try:
        top = trends[:12]
        names = [t["name"][:28] + ("..." if len(t["name"]) > 28 else "") for t in top]
        # Lower rank number = more popular -> taller bar
        popularity = [max(1, 51 - t.get("rank", i+1)) for i, t in enumerate(top)]

        fig, ax = plt.subplots(figsize=(11, 6))
        colors = ["#1DA1F2" if score_relevance(t["name"], DEFAULT_NICHE_KEYWORDS) > 0 else "#657786" for t in top]
        ax.barh(names[::-1], popularity[::-1], color=colors[::-1])
        ax.set_xlabel("Relative Popularity (higher bar = hotter)")
        ax.set_title("Top X Trends — Popularity Proxy (niche-relevant in blue)")
        ax.invert_yaxis()
        plt.tight_layout()
        plt.savefig(output_path, dpi=140, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        return True
    except Exception as e:
        print(f"[WARN] Chart failed: {e}", file=sys.stderr)
        return False


def generate_report(trends: list[dict], niche_keywords: list[str], history_df: pd.DataFrame,
                    recurring: list[dict], output_file: Path, country_label: str):
    ensure_dirs()
    chart_path = IMAGES_DIR / f"chart-{datetime.now().strftime('%Y%m%d-%H%M')}.png"
    has_chart = generate_chart(trends, chart_path)

    lines = []
    ts = datetime.now().strftime("%Y-%m-%d %H:%M UTC")
    lines.append(f"# 📊 X Trends & Content Research Report — {ts}")
    lines.append(f"**Scope**: {country_label}  |  **Niche**: {', '.join(niche_keywords[:6])}{'...' if len(niche_keywords)>6 else ''}")
    lines.append("*Powered by automated analyzer • Data: public trend sources + web research*")
    lines.append("")

    # Summary
    lines.append("## Executive Summary")
    if trends:
        lines.append(f"- **#1 Trend**: {trends[0]['name']}")
    niche_hits = [t for t in trends if score_relevance(t['name'], niche_keywords) > 0]
    lines.append(f"- **Niche-relevant trends**: {len(niche_hits)} highlighted (🔥 = high overlap with your keywords)")
    if recurring:
        lines.append(f"- **Recurring signals**: {len(recurring)} topics persisting — good for sustained content efforts")
    lines.append("")

    # Main table
    lines.append("## 🔥 Top Trends Right Now")
    lines.append("| # | Trend | Niche Relevance | Quick Actions |")
    lines.append("|---|---|---|---|")
    for t in trends[:15]:
        rel = score_relevance(t["name"], niche_keywords)
        badge = "🔥 HIGH" if rel >= 2 else ("⭐ MED" if rel >= 1 else "—")
        safe_name = urllib.parse.quote(t["name"])
        x_search = f"https://x.com/search?q={safe_name}"
        detail = t.get("url", "#")
        lines.append(f"| {t.get('rank','?')} | **{t['name']}** | {badge} ({rel}) | [Search X]({x_search}) • [Details]({detail}) |")
    lines.append("")

    # Niche section
    if niche_hits:
        lines.append("## 🎯 Your Niche Hotspots (Multi-Cloud / Tech)")
        for t in sorted(niche_hits, key=lambda x: score_relevance(x['name'], niche_keywords), reverse=True)[:7]:
            rel = score_relevance(t['name'], niche_keywords)
            safe = urllib.parse.quote(t['name'])
            lines.append(f"- **{t['name']}** `{rel}` — [Search on X](https://x.com/search?q={safe})")
        lines.append("")

    # Recurring
    if recurring:
        lines.append("## 📈 Recurring & Rising Topics")
        lines.append("*These have shown staying power — excellent signals for deeper content or threads.*")
        for r in recurring:
            safe = urllib.parse.quote(r['name'])
            lines.append(f"- **{r['name']}** — seen on ~{r['days_appeared']} recent days | [Search X](https://x.com/search?q={safe})")
        lines.append("")

    # Research
    lines.append("## 🔬 Content Research & Creation Angles")
    lines.append("Quick context + ready-to-use ideas tailored for a multi-cloud / tech voice.")
    for idx, t in enumerate(trends[:4], 1):
        lines.append(f"### {idx}. {t['name']}")
        res_list = research_content(t["name"])
        if res_list:
            lines.append("**Web context & news:**")
            for r in res_list:
                lines.append(f"- [{r['title']}]({r['href']}) — {r['body']}")
        lines.append("**💡 X Content Ideas:**")
        lines.append(f"  • Break down *why* {t['name']} is trending and what it means for cloud infrastructure.")
        lines.append(f"  • 'As someone in multi-cloud: here's how this trend connects to real-world platform engineering...'")
        lines.append(f"  • Quick poll or 'hot take' thread on whether this will impact DevOps/AI workloads.")
        lines.append(f"  • Curate top posts + add your unique analysis or prediction.")
        lines.append("")

    # Recommendations
    lines.append("## ✅ Actionable Recommendations")
    lines.append("1. **Engage today**: Reply to 3-5 high-engagement posts on the top 2-3 trends with thoughtful, niche-specific value.")
    lines.append("2. **Create content**: Prioritize recurring or high-relevance niche trends for threads/posts — they have proven interest.")
    lines.append("3. **Track over time**: Check tomorrow's report (or Git history) to see what sustains vs fades.")
    lines.append("4. **Personalize**: Edit niche keywords in this script or CLI to better match your audience (e.g. add specific tools or verticals).")
    lines.append("")

    lines.append("---")
    lines.append("*This report was generated automatically by your X Trend Analyzer. Scraped data for personal use.*")
    if has_chart:
        rel_path = chart_path.relative_to(REPORTS_DIR.parent)
        lines.append(f"![Trends Chart]({rel_path})")

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text("\n".join(lines), encoding="utf-8")
    print(f"✅ Report written: {output_file}")
    if has_chart:
        print(f"   📈 Chart included: {chart_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Automated recurring X (Twitter) trend analyzer and content researcher",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  python main.py --country united-states
  python main.py --worldwide --niche "ai,llm,cloud" --output reports/ai-trends.md
  python main.py --country india --history-days 14
"""
    )
    parser.add_argument("--country", default="united-states", help="getdaytrends.com country slug (united-states, united-kingdom, india, etc.)")
    parser.add_argument("--worldwide", action="store_true", help="Use worldwide trends")
    parser.add_argument("--niche", default=",".join(DEFAULT_NICHE_KEYWORDS),
                        help="Comma separated keywords to score relevance against your niche")
    parser.add_argument("--max-trends", type=int, default=25, help="How many trends to include")
    parser.add_argument("--history-days", type=int, default=7, help="Look back this many days for recurring detection")
    parser.add_argument("--output", help="Custom output .md path")
    parser.add_argument("--min-recurring-days", type=int, default=2)
    args = parser.parse_args()

    ensure_dirs()
    niche_keywords = [k.strip() for k in args.niche.split(",") if k.strip()]

    print(f"📡 Fetching trends ({'Worldwide' if args.worldwide else args.country})...")
    trends = fetch_trends(
        country=None if args.worldwide else args.country,
        worldwide=args.worldwide,
        max_trends=args.max_trends
    )

    if not trends:
        print("❌ No trends retrieved. Possible network/site change. Try --worldwide or check getdaytrends.com manually.", file=sys.stderr)
        sys.exit(1)

    print(f"✅ {len(trends)} trends loaded.")

    save_daily_snapshot(trends, niche_keywords)
    history_df = load_history(args.history_days)
    recurring = detect_recurring_rising(history_df, trends, args.min_recurring_days)

    out_path = Path(args.output) if args.output else (REPORTS_DIR / f"daily-{datetime.now().strftime('%Y-%m-%d')}.md")
    country_label = "Worldwide" if args.worldwide else args.country.replace("-", " ").title()

    generate_report(trends, niche_keywords, history_df, recurring, out_path, country_label)
    print("\n🎉 Done. View the Markdown report for full insights and visuals.")


if __name__ == "__main__":
    main()
