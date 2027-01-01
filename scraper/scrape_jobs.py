import datetime
import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET
from xml.dom import minidom

import feedparser
import requests
from bs4 import BeautifulSoup

DATA_FILE = "data/jobs.json"
DELETED_FILE = "data/deleted_ids.json"
FEED_FILE = "feed.xml"
SITE_URL = "https://jobnewsbd.github.io"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; JobNewsBDBot/1.0)"}
BN_TO_EN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def extract_vacancies(text):
    if not text:
        return "See Circular"
    t = str(text).translate(BN_TO_EN)
    patterns = [
        r"(?:total\s*)?(?:vacanc(?:y|ies)|posts?|positions?|openings?|seats?)\s*[:\-]?\s*(\d{1,5})",
        r"(\d{1,5})\s*(?:টি|জন|টা)?\s*(?:পদে|পদ|জনবল|জন|শূন্যপদে|শূন্যপদ|স্থায়ী\s*পদে|posts?|vacancies|positions?|openings?)",
    ]
    for pat in patterns:
        m = re.search(pat, t, re.IGNORECASE)
        if m:
            num = int(m.group(1))
            if 1 <= num <= 50000 and not (2020 <= num <= 2035):
                return num
    return "See Circular"


def make_id(prefix, url_or_title):
    h = hashlib.md5(url_or_title.encode("utf-8")).hexdigest()[:10]
    return f"{prefix}-{h}"


def detect_category(text, default="Private"):
    t = text.lower()
    if any(k in t for k in ["govt", "government", "ministry", "teletalk", "সরকারি", "মন্ত্রণালয়", "অধিদপ্তর", "বিসিএস", "lged"]):
        return "Government"
    if any(k in t for k in ["security", "guard", "সিকিউরিটি", "গার্ড", "আনসার"]):
        return "Security"
    if any(k in t for k in ["sales", "retail", "shwapno", "aarong", "agora", "daraz", "rfl", "cashier", "rider", "delivery", "বিক্রয়", "সেলস"]):
        return "Retail & Sales"
    if any(k in t for k in ["bank", "ব্যাংক", "financial"]):
        return "Bank"
    if any(k in t for k in ["ngo", "reliefweb", "unicef", "brac", "undp", "save the children"]):
        return "NGO"
    if any(k in t for k in ["software", "developer", "it ", "engineer", "tech", "web", "programmer"]):
        return "IT & Tech"
    return default


def today_str():
    return datetime.datetime.utcnow().strftime("%Y-%m-%d")


def default_deadline(days=18):
    return (datetime.datetime.utcnow() + datetime.timedelta(days=days)).strftime("%Y-%m-%d")


def format_fb_date(date_str):
    if not date_str:
        return "See Circular"
    try:
        dt = datetime.datetime.strptime(str(date_str), "%Y-%m-%d")
        return dt.strftime("%d %b %Y")
    except Exception:
        return str(date_str)


def generate_hashtags(job):
    tags = ["#JobNewsBD"]
    text = f"{job.get('title', '')} {job.get('organization', '')} {job.get('location', '')}".lower()
    cat = str(job.get("category", "")).lower()

    cat_map = {
        "government": ["#BDGovtJob", "#SorkariChakri", "#TeletalkJob"],
        "bank": ["#BankJobBD", "#BankingCareer", "#BankCircular"],
        "ngo": ["#NGOJobBD", "#UNJobsBD", "#DevelopmentJobs"],
        "retail & sales": ["#SalesJobBD", "#SuperShopJob", "#RetailJobs"],
        "security": ["#SecurityJobBD", "#SecurityGuardJob", "#GuardJobs"],
        "it & tech": ["#ITJobBD", "#SoftwareJobsBD", "#TechCareerBD"],
        "private": ["#PrivateJobBD", "#CorporateJobsBD", "#CompanyJob"],
    }
    cat_tags = cat_map.get(cat, ["#BDJobs", "#BangladeshJobs"])
    tags.append(cat_tags[0])

    keyword_tags = [
        (["lged", "এলজিইডি"], "#LGEDJob"),
        (["civil surgeon", "সিভিল সার্জন"], "#CivilSurgeonJob"),
        (["ministry", "মন্ত্রণালয়"], "#MinistryJob"),
        (["health", "স্বাস্থ্য", "hospital", "হাসপাতাল", "doctor", "nurse"], "#HealthJobBD"),
        (["teacher", "শিক্ষক", "school", "college", "university", "বিশ্ববিদ্যালয়"], "#TeachingJobBD"),
        (["police", "পুলিশ", "army", "সেনাবাহিনী", "navy", "air force", "ansar", "আনসার", "bgb"], "#DefenseJobBD"),
        (["engineer", "প্রকৌশলী", "ইঞ্জিনিয়ার"], "#EngineerJobBD"),
        (["officer", "অফিসার"], "#OfficerJob"),
        (["driver", "ড্রাইভার"], "#DriverJobBD"),
        (["accountant", "হিসাব", "finance"], "#AccountsJobBD"),
        (["computer", "ডাটা এন্ট্রি", "data entry", "operator", "অপারেটর"], "#ComputerOperatorJob"),
        (["shwapno", "স্বপ্ন"], "#ShwapnoJob"),
        (["aarong", "আড়ং"], "#AarongJob"),
        (["daraz", "দারাজ"], "#DarazJob"),
        (["rfl", "pran"], "#PRANRFLJob"),
        (["brac", "ব্র্যাক"], "#BRACJob"),
        (["unicef"], "#UNICEFJob"),
        (["bpc", "পেট্রোলিয়াম"], "#BPCJob"),
        (["railway", "রেলওয়ে"], "#RailwayJobBD"),
        (["bank", "ব্যাংক"], "#BankJobBD"),
    ]
    for kws, tag in keyword_tags:
        if any(k in text for k in kws) and tag not in tags:
            tags.append(tag)
            if len(tags) >= 4:
                break

    district_tags = [
        (["dhaka", "ঢাকা"], "#DhakaJobs"),
        (["chattogram", "chittagong", "চট্টগ্রাম"], "#ChattogramJobs"),
        (["manikganj", "মানিকগঞ্জ"], "#ManikganjJobs"),
        (["rajshahi", "রাজশাহী"], "#RajshahiJobs"),
        (["khulna", "খুলনা"], "#KhulnaJobs"),
        (["sylhet", "সিলেট"], "#SylhetJobs"),
        (["barishal", "barisal", "বরিশাল"], "#BarishalJobs"),
        (["rangpur", "রংপুর"], "#RangpurJobs"),
        (["mymensingh", "ময়মনসিংহ"], "#MymensinghJobs"),
        (["comilla", "cumilla", "কুমিল্লা"], "#CumillaJobs"),
        (["gazipur", "গাজীপুর"], "#GazipurJobs"),
        (["narayanganj", "নারায়ণগঞ্জ"], "#NarayanganjJobs"),
    ]
    for kws, tag in district_tags:
        if any(k in text for k in kws) and tag not in tags:
            tags.append(tag)
            break

    year = datetime.datetime.utcnow().year
    year_tag = f"#JobCircular{year}"
    if year_tag not in tags:
        tags.append(year_tag)

    for extra in cat_tags[1:] + ["#BDJobs", "#BangladeshJobs", "#JobAlertBD"]:
        if len(tags) >= 6:
            break
        if extra not in tags:
            tags.append(extra)

    return " ".join(tags[:6])


def make_fb_caption(job):
    title = job.get("title") or "New Job Circular"
    org = job.get("organization") or "Bangladesh Employer"
    cat = job.get("category") or "Job"
    vac = job.get("vacancies") or "See Circular"
    edu = job.get("education") or job.get("qualification") or "See Official Notice"
    salary = job.get("salary") or "As per Official Circular"
    location = job.get("location") or "Bangladesh"
    deadline = format_fb_date(job.get("deadline"))
    hashtags = generate_hashtags(job)

    return (
        f"📢 NEW JOB CIRCULAR: {title}\n"
        f"🏢 Organization: {org}\n"
        f"📂 Category: {cat} Job\n"
        f"👥 Vacancies: {vac}\n"
        f"🎓 Qualification: {edu}\n"
        f"💰 Salary: {salary}\n"
        f"📍 Location: {location}\n"
        f"⏰ Deadline: {deadline}\n\n"
        f"🔗 Full details & apply link: Check comment\n\n"
        f"{hashtags}"
    )


def scrape_teletalk_rss():
    jobs = []
    try:
        feed = feedparser.parse("https://teletalkjob.com/feed/")
        for entry in feed.entries[:10]:
            title = entry.get("title", "").strip()
            link = entry.get("link", "").strip()
            summary = BeautifulSoup(entry.get("summary", ""), "html.parser").get_text(" ", strip=True)
            if not title or not link:
                continue
            vac = extract_vacancies(f"{title} {summary}")
            jobs.append({
                "id": make_id("tt", link),
                "title": title,
                "organization": "Bangladesh Govt / Circular Portal",
                "category": detect_category(title, "Government"),
                "location": "Bangladesh",
                "education": "See Official Notice",
                "salary": "As per Official Circular",
                "vacancies": vac,
                "ageLimit": "18 - 32 Years",
                "postedAt": today_str(),
                "deadline": default_deadline(18),
                "summary": summary[:260] if summary else title,
                "applySteps": "Click Official Portal / Apply to view the complete circular and apply online.",
                "applyUrl": link,
                "source": "TeletalkJob",
            })
    except Exception as e:
        print("Teletalk RSS error:", e)
    return jobs


def scrape_alljobs():
    jobs = []
    try:
        r = requests.get("https://alljobs.teletalk.com.bd/jobs?keyword=&orgid=1", headers=HEADERS, timeout=20)
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.select("a[href*='/job/'], a[href*='job']")[:15]:
            title = a.get_text(" ", strip=True)
            href = a.get("href", "").strip()
            if len(title) < 8 or not href:
                continue
            link = href if href.startswith("http") else f"https://alljobs.teletalk.com.bd{href}"
            jobs.append({
                "id": make_id("aj", link),
                "title": title,
                "organization": "Teletalk AllJobs Portal",
                "category": "Government",
                "location": "Bangladesh",
                "education": "See Official Notice",
                "salary": "As per Govt Pay Scale",
                "vacancies": extract_vacancies(title),
                "ageLimit": "18 - 32 Years",
                "postedAt": today_str(),
                "deadline": default_deadline(20),
                "summary": title,
                "applySteps": "Apply online via Teletalk AllJobs portal.",
                "applyUrl": link,
                "source": "AllJobs Teletalk",
            })
    except Exception as e:
        print("AllJobs error:", e)
    return jobs


def scrape_reliefweb():
    jobs = []
    try:
        url = "https://api.reliefweb.int/v1/jobs?appname=jobnewsbd&filter[field]=country.name&filter[value]=Bangladesh&limit=10&preset=latest"
        r = requests.get(url, headers=HEADERS, timeout=20)
        data = r.json().get("data", [])
        for item in data:
            fields = item.get("fields", {})
            title = fields.get("title", "").strip()
            link = fields.get("url", "").strip()
            if not title or not link:
                continue
            jobs.append({
                "id": make_id("rw", link),
                "title": title,
                "organization": "International NGO / UN Agency",
                "category": "NGO",
                "location": "Bangladesh",
                "education": "Bachelor's / Master's Degree",
                "salary": "Competitive NGO Package",
                "vacancies": extract_vacancies(title),
                "ageLimit": "As per NGO Policy",
                "postedAt": today_str(),
                "deadline": default_deadline(15),
                "summary": title,
                "applySteps": "Submit application through ReliefWeb official job link.",
                "applyUrl": link,
                "source": "ReliefWeb",
            })
    except Exception as e:
        print("ReliefWeb error:", e)
    return jobs


def scrape_shomvob():
    jobs = []
    try:
        r = requests.get("https://app.shomvob.co/all-jobs/", headers=HEADERS, timeout=20)
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.select("a[href*='job']")[:15]:
            title = a.get_text(" ", strip=True)
            href = a.get("href", "").strip()
            if len(title) < 6 or not href:
                continue
            link = href if href.startswith("http") else f"https://app.shomvob.co{href}"
            jobs.append({
                "id": make_id("sh", link),
                "title": title,
                "organization": "Private / Retail Employer",
                "category": detect_category(title, "Retail & Sales"),
                "location": "Dhaka / Bangladesh",
                "education": "SSC / HSC / Graduate",
                "salary": "As per Company Policy",
                "vacancies": extract_vacancies(title),
                "ageLimit": "18 - 35 Years",
                "postedAt": today_str(),
                "deadline": default_deadline(15),
                "summary": title,
                "applySteps": "Apply directly via Shomvob job portal.",
                "applyUrl": link,
                "source": "Shomvob",
            })
    except Exception as e:
        print("Shomvob error:", e)
    return jobs


def scrape_bdjobslive():
    jobs = []
    try:
        r = requests.get("https://www.bdjobslive.com/", headers=HEADERS, timeout=20)
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.select("h2 a, h3 a, .job-title a")[:15]:
            title = a.get_text(" ", strip=True)
            href = a.get("href", "").strip()
            if len(title) < 8 or not href:
                continue
            link = href if href.startswith("http") else f"https://www.bdjobslive.com{href}"
            jobs.append({
                "id": make_id("bl", link),
                "title": title,
                "organization": "Bangladesh Employer",
                "category": detect_category(title, "Private"),
                "location": "Bangladesh",
                "education": "See Official Notice",
                "salary": "Negotiable / Company Scale",
                "vacancies": extract_vacancies(title),
                "ageLimit": "As per Circular",
                "postedAt": today_str(),
                "deadline": default_deadline(16),
                "summary": title,
                "applySteps": "Open official circular link and follow application instructions.",
                "applyUrl": link,
                "source": "BDJobsLive",
            })
    except Exception as e:
        print("BDJobsLive error:", e)
    return jobs


def is_within_two_months(job):
    cutoff = datetime.datetime.utcnow() - datetime.timedelta(days=60)
    date_val = job.get("deadline") or job.get("postedAt") or job.get("postedDate")
    if not date_val:
        return True
    try:
        dt = datetime.datetime.strptime(str(date_val), "%Y-%m-%d")
        return dt >= cutoff
    except Exception:
        return True


def write_rss_feed(jobs):
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "Job News BD — Latest Bangladesh Job Circulars"
    ET.SubElement(channel, "link").text = SITE_URL
    ET.SubElement(channel, "description").text = "Daily Govt, Private, Super Shop, Security, Bank & NGO Job Circulars in Bangladesh"

    for job in jobs[:30]:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = job.get("title") or "New Job Circular"
        ET.SubElement(item, "link").text = SITE_URL
        ET.SubElement(item, "guid").text = str(job.get("id") or make_id("job", job.get("title", "")))
        ET.SubElement(item, "description").text = make_fb_caption(job)

    xml_str = minidom.parseString(ET.tostring(rss, encoding="utf-8")).toprettyxml(indent="  ")
    with open(FEED_FILE, "w", encoding="utf-8") as f:
        f.write(xml_str)


def main():
    os.makedirs("data", exist_ok=True)
    existing = []
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = []

    deleted_ids = set()
    if os.path.exists(DELETED_FILE):
        try:
            with open(DELETED_FILE, "r", encoding="utf-8") as f:
                deleted_ids = set(json.load(f))
        except Exception:
            deleted_ids = set()

    cleaned_existing = []
    for job in existing:
        jid = str(job.get("id", ""))
        if jid.startswith("bd-") or jid in deleted_ids:
            continue
        if not is_within_two_months(job):
            continue
        if not job.get("education"):
            job["education"] = job.get("qualification") or "See Official Notice"
        if str(job.get("vacancies", "")).strip() in ("", "1"):
            job["vacancies"] = extract_vacancies(f"{job.get('title', '')} {job.get('summary', '')}")
        cleaned_existing.append(job)

    fresh = []
    fresh.extend(scrape_teletalk_rss())
    fresh.extend(scrape_alljobs())
    fresh.extend(scrape_reliefweb())
    fresh.extend(scrape_shomvob())
    fresh.extend(scrape_bdjobslive())

    by_id = {j["id"]: j for j in cleaned_existing if j.get("id")}
    for j in reversed(fresh):
        if j["id"] not in by_id and j["id"] not in deleted_ids:
            by_id[j["id"]] = j

    merged = list(by_id.values())
    merged.sort(key=lambda x: str(x.get("postedAt") or x.get("postedDate") or ""), reverse=True)
    merged = [j for j in merged if is_within_two_months(j)][:120]

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)

    write_rss_feed(merged)
    print(f"Saved {len(merged)} jobs and updated {FEED_FILE}")


if __name__ == "__main__":
    main()
