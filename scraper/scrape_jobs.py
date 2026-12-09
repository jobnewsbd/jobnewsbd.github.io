import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from html import unescape
from urllib.parse import quote_plus
from xml.sax.saxutils import escape

import feedparser
import requests
from bs4 import BeautifulSoup

DATA_FILE = os.path.join("data", "jobs.json")
RSS_FILE = "feed.xml"
SITE_URL = "https://jobnewsbd.github.io"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"
}


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = BeautifulSoup(unescape(text), "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def make_id(prefix: str, key: str) -> str:
    digest = hashlib.md5(key.encode("utf-8")).hexdigest()[:10]
    return f"{prefix}-{digest}"


def format_pretty_date(date_str: str) -> str:
    try:
        dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
        return dt.strftime("%d %b %Y")
    except Exception:
        return date_str


def is_real_job_circular(title: str) -> bool:
    t = title.lower()
    blocked_words = [
        "mandatory", "protest", "demand", "scam", "leak", "postponed",
        "high court", "supreme court", "rule", "policy", "opinion",
        "editorial", "strike", "demonstration", "arrest", "bribe",
        "দাবি", "বিক্ষোভ", "আন্দোলন", "স্থগিত", "বাতিল", "প্রশ্নফাঁস", "দুর্নীতি"
    ]
    if any(b in t for b in blocked_words):
        return False

    required_words = [
        "circular", "recruitment", "hiring", "vacancy", "vacancies", "job",
        "officer", "executive", "engineer", "assistant", "manager", "teacher",
        "salesman", "sales", "security", "guard", "supervisor", "cashier",
        "delivery", "rider", "operator", "typist", "intern", "trainee",
        "নিয়োগ", "নিয়োগ", "বিজ্ঞপ্তি", "সার্কুলার", "পদে", "চাকরি"
    ]
    return any(r in t for r in required_words)


def detect_category(title: str, org: str = "", default: str = "Private") -> str:
    text = f"{title} {org}".lower()
    if any(k in text for k in ["security", "guard", "ansar", "watchman", "নিরাপত্তা", "গার্ড"]):
        return "Security"
    if any(k in text for k in ["shwapno", "aarong", "agora", "daraz", "rfl", "salesman", "sales executive", "showroom", "cashier", "outlet", "delivery", "rider", "super shop", "স্বপ্ন", "আড়ং", "বিক্রয়"]):
        return "Retail & Sales"
    if any(k in text for k in ["bank", "bb.org", "sonali", "janata", "agrani", "brac bank", "dutch-bangla", "ব্যাংক"]):
        return "Bank"
    if any(k in text for k in ["ngo", "brac", "asa", "proshika", "unicef", "undp", "save the children", "এনজিও"]):
        return "NGO"
    if any(k in text for k in ["software", "developer", "programmer", "it ", "tech", "engineer", "cse"]):
        return "IT & Tech"
    if any(k in text for k in ["ministry", "govt", "government", "teletalk", "bpsc", "directorate", "dc office", "police", "army", "railway", "সরকারি", "সৈনিক", "মন্ত্রণালয়", "অধিদপ্তর"]):
        return "Government"
    return default


def fetch_teletalk_govt_jobs() -> list:
    jobs = []
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    default_deadline = (datetime.now(timezone.utc) + timedelta(days=20)).strftime("%Y-%m-%d")
    url = "https://alljobs.teletalk.com.bd/jobs?keyword=&orgid=1"
    try:
        res = requests.get(url, headers=HEADERS, timeout=20)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")
        for link in soup.find_all("a", href=True):
            href = link["href"]
            text = clean_text(link.get_text())
            if len(text) < 5:
                continue
            if "teletalk.com.bd" in href or "/jobs/" in href:
                full_url = href if href.startswith("http") else f"https://alljobs.teletalk.com.bd{href}"
                cat = detect_category(text, "Bangladesh Government", "Government")
                jobs.append({
                    "id": make_id("gov", f"{text}-{full_url}"),
                    "title": text[:140],
                    "organization": "Bangladesh Government (Teletalk Portal)",
                    "category": cat,
                    "vacancies": 1,
                    "salary": "As per Govt Pay Scale",
                    "qualification": "See Official Notice",
                    "location": "Bangladesh",
                    "postedDate": today,
                    "deadline": default_deadline,
                    "ageLimit": "18 - 32 Years",
                    "applyUrl": full_url,
                    "summary": f"Official government job circular for {text}. Check official Teletalk portal for post details and fees.",
                    "applySteps": "Apply online through the official Teletalk recruitment portal before the closing date."
                })
                if len(jobs) >= 12:
                    break
    except Exception as exc:
        print(f"[Teletalk] skipped: {exc}")
    return jobs


def fetch_teletalkjob_portal_feed() -> list:
    jobs = []
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    default_deadline = (datetime.now(timezone.utc) + timedelta(days=18)).strftime("%Y-%m-%d")
    try:
        feed = feedparser.parse("https://teletalkjob.com/feed/")
        for entry in feed.entries[:8]:
            title = clean_text(entry.get("title", ""))
            if not title or not is_real_job_circular(title):
                continue
            link = entry.get("link", SITE_URL)
            posted = today
            if entry.get("published_parsed"):
                posted = datetime(*entry.published_parsed[:3]).strftime("%Y-%m-%d")
            cat = detect_category(title, "BD Job Circular", "Government")
            jobs.append({
                "id": make_id("tj", link or title),
                "title": title[:140],
                "organization": "Bangladesh Govt / Circular Portal",
                "category": cat,
                "vacancies": 1,
                "salary": "As per Official Circular",
                "qualification": "See Official Notice",
                "location": "Bangladesh",
                "postedDate": posted,
                "deadline": default_deadline,
                "ageLimit": "18 - 32 Years",
                "applyUrl": link,
                "summary": clean_text(entry.get("summary", ""))[:260] or f"Official circular: {title}",
                "applySteps": "Click Official Portal / Apply to view the complete circular and apply online."
            })
    except Exception as exc:
        print(f"[TeletalkJob Feed] skipped: {exc}")
    return jobs


def fetch_reliefweb_ngo_jobs() -> list:
    jobs = []
    url = (
        "https://api.reliefweb.int/v1/jobs?appname=jobnewsbd"
        "&filter[field]=country.name&filter[value]=Bangladesh"
        "&limit=10&preset=latest"
    )
    try:
        res = requests.get(url, headers=HEADERS, timeout=20)
        res.raise_for_status()
        data = res.json().get("data", [])
        for item in data:
            fields = item.get("fields", {})
            title = clean_text(fields.get("title", ""))
            if not title:
                continue
            org_list = fields.get("source", [])
            org = org_list[0].get("name", "NGO / International Org") if org_list else "NGO / International Org"
            date_info = fields.get("date", {})
            posted = (date_info.get("created") or datetime.now(timezone.utc).isoformat())[:10]
            closing = (date_info.get("closing") or (datetime.now(timezone.utc) + timedelta(days=15)).isoformat())[:10]
            apply_url = fields.get("url") or "https://reliefweb.int/jobs"
            jobs.append({
                "id": make_id("ngo", str(item.get("id", title))),
                "title": title[:140],
                "organization": org,
                "category": detect_category(title, org, "NGO"),
                "vacancies": 1,
                "salary": "As per Organization Policy",
                "qualification": "Graduate / Relevant Experience",
                "location": "Bangladesh",
                "postedDate": posted,
                "deadline": closing,
                "ageLimit": "As per circular",
                "applyUrl": apply_url,
                "summary": f"Live NGO & development sector opening at {org} in Bangladesh.",
                "applySteps": "Open the official ReliefWeb job link to view full JD and submit application."
            })
    except Exception as exc:
        print(f"[ReliefWeb] skipped: {exc}")
    return jobs


def fetch_filtered_circular_rss() -> list:
    queries = [
        ("Retail & Sales", '"Shwapno" OR "Aarong" OR "Agora" OR "Daraz" OR "PRAN-RFL" "job circular" Bangladesh'),
        ("Security", '"Security Guard" "job circular" Bangladesh'),
        ("Private", '"job circular" "apply" Bangladesh company OR bank'),
    ]
    jobs = []
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    default_deadline = (datetime.now(timezone.utc) + timedelta(days=14)).strftime("%Y-%m-%d")

    for default_cat, query in queries:
        rss_url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-BD&gl=BD&ceid=BD:en"
        try:
            feed = feedparser.parse(rss_url)
            for entry in feed.entries[:6]:
                raw_title = clean_text(entry.get("title", ""))
                if not raw_title:
                    continue
                parts = raw_title.rsplit(" - ", 1)
                title = parts[0].strip()
                if not is_real_job_circular(title):
                    continue
                source = parts[1].strip() if len(parts) > 1 else "BD Job Circular"
                link = entry.get("link", SITE_URL)
                cat = detect_category(title, source, default_cat)

                posted = today
                if entry.get("published_parsed"):
                    posted = datetime(*entry.published_parsed[:3]).strftime("%Y-%m-%d")

                jobs.append({
                    "id": make_id("bd", link or title),
                    "title": title[:140],
                    "organization": source,
                    "category": cat,
                    "vacancies": 1,
                    "salary": "As per Company / Govt Scale",
                    "qualification": "See Official Circular",
                    "location": "Bangladesh",
                    "postedDate": posted,
                    "deadline": default_deadline,
                    "ageLimit": "As per circular",
                    "applyUrl": link,
                    "summary": clean_text(entry.get("summary", ""))[:260] or f"Latest {cat} job circular from {source}.",
                    "applySteps": "Click Official Portal / Apply below to read the full circular and apply."
                })
        except Exception as exc:
            print(f"[RSS {default_cat}] skipped: {exc}")
    return jobs


def write_rss_feed(jobs: list):
    now_rfc = format_datetime(datetime.now(timezone.utc))
    items_xml = []
    for job in jobs[:25]:
        cat = job.get("category", "Job")
        cat_tag = re.sub(r"[^a-zA-Z0-9]", "", cat)
        title = escape(f"[{cat}] {job.get('title', '')}")

        fb_caption = (
            f"📢 NEW JOB CIRCULAR: {job.get('title', '')}\n"
            f"🏢 Organization: {job.get('organization', '')}\n"
            f"📂 Category: {cat} Job\n"
            f"👥 Vacancies: {job.get('vacancies', 1)}\n"
            f"🎓 Qualification: {job.get('qualification', 'See Official Notice')}\n"
            f"💰 Salary: {job.get('salary', 'As per Official Circular')}\n"
            f"📍 Location: {job.get('location', 'Bangladesh')}\n"
            f"⏰ Deadline: {format_pretty_date(job.get('deadline', ''))}\n\n"
            f"🔗 Full Details & Apply:\n{SITE_URL}\n\n"
            f"#JobNewsBD #BDJobs #{cat_tag}Job #BangladeshJobs"
        )

        link = escape(f"{SITE_URL}/?job={job.get('id', '')}")
        guid = escape(job.get("id", ""))
        items_xml.append(
            f"    <item>\n"
            f"      <title>{title}</title>\n"
            f"      <link>{link}</link>\n"
            f"      <guid isPermaLink=\"false\">{guid}</guid>\n"
            f"      <pubDate>{now_rfc}</pubDate>\n"
            f"      <description>{escape(fb_caption)}</description>\n"
            f"    </item>"
        )

    rss_content = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n'
        '  <channel>\n'
        '    <title>Job News BD — Latest Bangladesh Job Circulars</title>\n'
        f'    <link>{SITE_URL}</link>\n'
        '    <description>Daily Bangladesh Govt, Private, Super Shop, Security, Bank &amp; NGO Job Circulars</description>\n'
        '    <language>en-us</language>\n'
        f'    <lastBuildDate>{now_rfc}</lastBuildDate>\n'
        + "\n".join(items_xml)
        + "\n  </channel>\n</rss>\n"
    )
    with open(RSS_FILE, "w", encoding="utf-8") as f:
        f.write(rss_content)


def main():
    os.makedirs("data", exist_ok=True)
    existing = []
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = []

    existing = [item for item in existing if is_real_job_circular(item.get("title", ""))]
    seen_ids = {item.get("id") for item in existing if item.get("id")}

    collected = []
    collected.extend(fetch_teletalk_govt_jobs())
    collected.extend(fetch_teletalkjob_portal_feed())
    collected.extend(fetch_reliefweb_ngo_jobs())
    collected.extend(fetch_filtered_circular_rss())

    new_jobs = []
    for job in collected:
        if job["id"] not in seen_ids:
            seen_ids.add(job["id"])
            new_jobs.append(job)

    merged = new_jobs + existing
    merged.sort(key=lambda x: x.get("postedDate", ""), reverse=True)
    merged = merged[:80]

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)

    write_rss_feed(merged)
    print(f"Done: {len(new_jobs)} new real circulars added. Total stored: {len(merged)}")


if __name__ == "__main__":
    main()
