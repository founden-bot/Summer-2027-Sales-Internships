#!/usr/bin/env python3
"""Rebuilds a public list of sales jobs for students or new graduates from the file SalesJobs.Now publishes: README.md, one
page per state, city, field, kind of work, season and employer, and the same rows as data. Standard library only.

    LIST=internships python3 update.py     sales internships for students
    LIST=graduates python3 update.py       sales training programs, trainee jobs and new graduate seats

Which jobs are on the list, the season a title names, the pay a posting states, who can apply and every address come from that file
(https://salesjobs.now/feeds/student-sales-jobs.json). This script only lays them out, and it writes nothing when the file
looks broken, so the last good list stays.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request

SOURCE = os.environ.get("SOURCE", "https://salesjobs.now/feeds/student-sales-jobs.json")
SITE = "https://salesjobs.now"
OWNER = "founden-bot"
ROOT = os.environ.get("ROOT", os.path.dirname(os.path.abspath(__file__)))

FEWEST = 100        # fewer rows than this is a broken file, not a list
# An assistant reads the first 100,000 characters of a page and no more (Claude, 29 Dec 2026, on a README of 111,203): the README
# ends before that, and the state, city and field pages hold every row.
README_SIZE = 90_000
GROUP_MIN = 5       # an employer or a season has its own page from this many jobs

STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado", "CT": "Connecticut",
    "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska",
    "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island",
    "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}

# The kinds of work people name when they look, by the board's own key for each; the other kinds are the lists as a whole.
KINDS = {"sales-development": "Sales development (SDR and BDR)", "sales-engineering": "Sales engineering", "revenue-operations": "Revenue operations",
         "account-management": "Account management", "partner-sales": "Partner sales", "customer-success": "Customer success", "retail-sales": "Retail sales"}

# The year of college someone can be in today and still qualify, as the posting says it.
YEARS = {"freshman": "Freshmen", "sophomore": "Sophomores", "junior": "Juniors", "senior": "Seniors", "graduate": "Graduate students"}

LISTS = {
    "internships": {
        "repo": "Summer-2027-Sales-Internships",
        "tag": "utm_source=github&utm_medium=sales-internship-list",
        "title": "Sales Internships, Summer 2027",
        "what": "sales internships",
        "group": "Sales internships",
        "of": "internships",
        "term": ": summer and spring 2027",
        "page": "/intern-sales-jobs",
        "intro": "Open sales and business development internships at US companies, for students in any major. You work beside a "
                 "salesperson for a summer or a semester: finding companies that might buy, writing to them, joining calls and visits.",
        "before": "Read the job page for what the title leaves out, such as whether you need a driver's license. Many companies close a "
                  "posting once enough people have applied.",
        "guides": [
            ("Sales internships by season, state and company", "/intern-sales-jobs"),
            ("How to get into sales: the first seats and how people get them", "/learn/how-to-get-into-sales"),
            ("Practice a sales call with a buyer who answers back, free", "/cold-call-practice"),
            ("Practice a sales interview, free", "/sales-interview-practice"),
        ],
        "other": ("graduates", "Graduating in 2027? Sales training programs and new graduate jobs have their own list"),
    },
    "graduates": {
        "repo": "2027-New-Grad-Sales-Jobs",
        "tag": "utm_source=github&utm_medium=new-grad-sales-list",
        "title": "New Grad Sales Jobs and Sales Training Programs, 2027",
        "what": "new grad sales jobs and training programs",
        "group": "New grad sales jobs and training programs",
        "of": "jobs for new graduates and training programs",
        "term": " (2027)",
        "page": "/programs",
        "intro": "Open US jobs whose company trains you to sell: sales development programs, rotational programs, trainee jobs and "
                 "seats kept for new graduates. These are normal paid jobs whose first months are training.",
        "before": "Ask three things before you sign: where you will work after training, what you earn once the training pay ends, and "
                  "whether you owe the training cost back if you leave early. A real employer never asks you to pay to start.",
        "guides": [
            ("Sales training programs and trainee jobs by state and company", "/programs"),
            ("Every entry-level sales job", "/entry-level-sales-jobs"),
            ("Companies that hire with no sales experience", "/companies-that-hire-with-no-sales-experience"),
            ("Practice a sales interview, free", "/sales-interview-practice"),
        ],
        "other": ("internships", "Still studying? Sales internships have their own list"),
    },
}


# On every page (29 Dec 2026: Claude found the internships first for "sales internships summer 2027", took its posting dates for
# deadlines and told the person several jobs were "likely closed by now").
OPEN = ("Every job here was still on its company's own careers page at our last reading, and leaves this list when the company takes "
        "it down. \"Posted\" is the day the company put it up, not a deadline.")


def text(value):
    """A title or a name as one plain table cell: no table, link, emphasis or template marks of its own."""
    value = re.sub(r"\s+", " ", str(value or "")).strip()
    value = value.replace("|", "/").replace("[", "(").replace("]", ")").replace("{", "(").replace("}", ")")
    value = value.replace("<", "").replace(">", "").replace("`", "'")
    return re.sub(r"([*_~#\\])", r"\\\1", value)


def day(iso, year=False):
    d = dt.date.fromisoformat(iso)
    # A job that has been up for most of a year says which year it went up in.
    year = year or (dt.date.today() - d).days > 300
    return f"{d.strftime('%b')} {d.day}{', ' + str(d.year) if year else ''}"


def where(job):
    places = job.get("places") or []
    if not places:
        return ", ".join(job.get("states") or [])
    more = len(places) - 1
    return text(places[0]) + (f" and {more} more place{'s' if more > 1 else ''}" if more else "")


def names(items, n):
    return ", ".join(items[:n]) + (" and others" if len(items) > n else "")


def first_up(words):
    """"tech sales" as a title begins: "Tech sales", with "SaaS sales" as it is."""
    return words[0].upper() + words[1:]


def slug(label):
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def main():
    kind = os.environ.get("LIST")
    if kind not in LISTS:
        sys.exit(f"LIST must be one of {', '.join(LISTS)}")
    me = LISTS[kind]

    def link(url):
        base, _, section = (url if url.startswith("http") else SITE + url).partition("#")
        return f"{base}{'&' if '?' in base else '?'}{me['tag']}{'#' + section if section else ''}"

    if SOURCE.startswith("http"):
        req = urllib.request.Request(SOURCE, headers={"User-Agent": "salesjobsnow-public-list/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as r:
            doc = json.load(r)
    else:
        with open(SOURCE) as f:
            doc = json.load(f)
    jobs = sorted(doc[kind], key=lambda j: (j["posted"], j["employer"], j["title"]), reverse=True)
    data_file = os.path.join(ROOT, "data", "jobs.json")
    before = 0
    if os.path.exists(data_file):
        with open(data_file) as f:
            before = len(json.load(f)["jobs"])
    if len(jobs) < FEWEST or len(jobs) < before / 2:
        sys.exit(f"{len(jobs)} jobs read, {before} on the last list: keeping the last list")

    read = doc["read"]
    updated = day(read, year=True)
    by_state, by_city, by_field, by_kind, by_employer, by_start, by_year = {}, {}, {}, {}, {}, {}, {}
    for j in jobs:
        by_employer.setdefault(j["employer_slug"], []).append(j)
        for code in j["states"]:
            if code in STATES:
                by_state.setdefault(code, []).append(j)
        for city in j.get("cities") or []:
            by_city.setdefault(city, []).append(j)
        for field in j.get("fields") or []:
            by_field.setdefault(field, []).append(j)
        if j.get("kind") in KINDS:
            by_kind.setdefault(KINDS[j["kind"]], []).append(j)
        for y in (j.get("terms") or {}).get("years") or []:
            if kind == "internships" and y in YEARS:
                by_year.setdefault(y, []).append(j)
        if j.get("start"):
            by_start.setdefault((j["start"]["order"], j["start"]["label"]), []).append(j)
    # The site's own page of a state, a city or a year of college, where it has one.
    on_site = (doc.get("pages") or {}).get(kind) or []
    state_page = {p["state"]: p["url"] for p in on_site if p.get("state")}
    year_page = {YEARS[p["year"]]: p["url"] for p in on_site if p.get("year") in YEARS}
    city_page = {p["name"]: p["url"] for p in on_site if p.get("city")}
    told = any(j.get("facts") for j in jobs)
    big = [(k, v) for k, v in sorted(by_employer.items(), key=lambda x: (-len(x[1]), x[1][0]["employer"])) if len(v) >= GROUP_MIN]
    ranked = sorted(by_state.items(), key=lambda x: (-len(x[1]), STATES[x[0]]))
    cities = [(c, v) for c, v in sorted(by_city.items(), key=lambda x: (-len(x[1]), x[0])) if len(v) >= GROUP_MIN]
    fields = [(f, v) for f, v in sorted(by_field.items(), key=lambda x: (-len(x[1]), x[0])) if len(v) >= GROUP_MIN]
    kinds = [(k, v) for k, v in sorted(by_kind.items(), key=lambda x: (-len(x[1]), x[0])) if len(v) >= GROUP_MIN]
    starts = [(label, v) for (_, label), v in sorted(by_start.items()) if len(v) >= GROUP_MIN]
    years = [(YEARS[y], by_year[y]) for y in YEARS if len(by_year.get(y, [])) >= GROUP_MIN]

    def says(job):
        """What the posting states of who can apply and when, under its title."""
        facts = " · ".join(text(f) for f in job.get("facts") or [])
        return f"<br>{facts}" if facts else ""

    def rows(some):
        out = ["| Company | Job | Where | Pay in the posting | Posted |", "|---|---|---|---|---|"]
        for j in some:
            out.append(f"| {text(j['employer'])} | [{text(j['title'])}]({link(j['url'])}){says(j)} | {where(j)} | {text(j['pay'])} | {day(j['posted'])} |")
        return out

    def employers_of(some):
        count = {}
        for j in some:
            count[j["employer"]] = count.get(j["employer"], 0) + 1
        return sorted(count, key=lambda n: (-count[n], n))

    written, best = {}, {}

    def page(path, title, description, lines, size=0):
        best[path] = size
        head = ["---", f"title: {json.dumps(title)}", f"description: {json.dumps(description)}", "---", "", f"# {title}", ""]
        written[path] = "\n".join(head + lines + [""])

    back = f"[All {me['what']}](../README.md)"
    for code, some in ranked:
        state, who, n = STATES[code], employers_of(some), len(some)
        page(f"states/{slug(state)}.md", f"{me['group']} in {state}{me['term']}",
             f"{n} open {me['what']} in {state}, at {names(who, 3)}. Updated every day.",
             [f"**{n} open at {len(who)} compan{'ies' if len(who) != 1 else 'y'}, newest first. Updated {updated}.**", "",
              f"{OPEN} [{state} on SalesJobs.Now]({link(state_page.get(code) or me['page'] + '?state=' + slug(state))}) has the same jobs with filters.", "",
              f"{back} · [Other states](../README.md#by-state)", ""] + rows(some), n)
    for city, some in cities:
        who, n = employers_of(some), len(some)
        page(f"cities/{slug(city)}.md", f"{me['group']} in {city}{me['term']}",
             f"{n} open {me['what']} in and around {city}, at {names(who, 3)}. Updated every day.",
             [f"**{n} open at {len(who)} compan{'ies' if len(who) != 1 else 'y'}, newest first. Updated {updated}.**", "",
              OPEN + (f" [{city} on SalesJobs.Now]({link(city_page[city])}) has the same jobs with filters." if city in city_page else ""), "",
              f"{back} · [Other cities](../README.md#by-city)", ""] + rows(some), n)
    for field, some in fields:
        who, n = employers_of(some), len(some)
        page(f"fields/{slug(field)}.md", f"{first_up(field)} {me['of']}{me['term']}",
             f"{n} open {field} {me['of']}, at {names(who, 3)}. Updated every day.",
             [f"**{n} open at {len(who)} compan{'ies' if len(who) != 1 else 'y'}, newest first. Updated {updated}.**", "",
              f"{OPEN} The field is what the company sells, so one company can be in two.", "",
              f"{back} · [Other fields](../README.md#by-field)", ""] + rows(some), n)
    for work, some in kinds:
        who, n = employers_of(some), len(some)
        page(f"work/{slug(work)}.md", f"{work} {me['of']}{me['term']}",
             f"{n} open {work[0].lower() + work[1:]} {me['of']}, at {names(who, 3)}. Updated every day.",
             [f"**{n} open at {len(who)} compan{'ies' if len(who) != 1 else 'y'}, newest first. Updated {updated}.**", "",
              OPEN, "",
              f"{back} · [Other kinds of work](../README.md#by-kind-of-work)", ""] + rows(some), n)
    for key, some in big:
        name, n = some[0]["employer"], len(some)
        page(f"employers/{key}.md", f"{name}: {me['what']} (2027)",
             f"{n} open {me['what']} at {name}. Updated every day.",
             [f"**{n} open, newest first. Updated {updated}.**", "",
              f"{OPEN} [{text(name)} on SalesJobs.Now]({link('/platforms/' + key)}) says how it hires and pays.", "",
              f"{back} · [Other companies](../README.md#by-company)", ""] + rows(some), n)
    for label, some in starts:
        who = employers_of(some)
        page(f"starts/{slug(label)}.md", f"{me['group']}, {label}",
             f"{len(some)} open {me['what']} whose title names {label}, at {names(who, 3)}. Updated every day.",
             [f"**{len(some)} open at {len(who)} compan{'ies' if len(who) != 1 else 'y'}, newest first. Updated {updated}.**", "",
              f"{OPEN} Only jobs whose title names this season are here. Many postings leave it out of the title.", "",
              f"{back} · [Other seasons](../README.md#by-season)", ""] + rows(some), len(some))

    for label, some in years:
        who = employers_of(some)
        page(f"years/{slug(label)}.md", f"{me['group']} for {label.lower()} (2027)",
             f"{len(some)} open {me['what']} whose posting says {label.lower()} can apply, at {names(who, 3)}. Updated every day.",
             [f"**{len(some)} open at {len(who)} compan{'ies' if len(who) != 1 else 'y'}, newest first. Updated {updated}.**", "",
              OPEN, "",
              "This is your year in college today: a posting for rising juniors is for this year's sophomores. Many postings name no year, so look through the whole list too."
              + (f" [{label} on SalesJobs.Now]({link(year_page[label])}) has the same jobs with filters." if label in year_page else ""), "",
              f"{back} · [Other years](../README.md#by-your-year-in-college)", ""] + rows(some), len(some))

    states_only = len([c for c in by_state if c != "DC"])
    places = f"{'all 50' if states_only == 50 else states_only} states{' and the District of Columbia' if 'DC' in by_state else ''}"
    other_kind, other_words = me["other"]
    other = LISTS[other_kind]
    with_pay = sum(1 for j in jobs if j.get("pay"))
    readme = [
        f"# {me['title']}", "", me["intro"], "",
        f"**{len(jobs):,} open jobs at {len(by_employer)} companies in {places}. Updated {updated}.**", "",
        f"[SalesJobs.Now]({link(me['page'])}) reads the companies' own careers pages every day and this list follows once a day. "
        f"{OPEN} Pay is shown only where the posting states it ({with_pay:,} of them do).", "",
        *(["Under a title stands what its posting states: which students or graduates it takes, when it runs, the last day to apply and its visa rule.", ""] if told else []),
        me["before"], "",
        f"- {other_words}: [{other['title']}](https://github.com/{OWNER}/{other['repo']})",
        f"- Looking for a permanent role? [Remote US sales development jobs]({link('/?work=sales-development&remote=1&sort=recent&country=US#live-roles')})"
        f" or [compare roles and countries](https://{OWNER}.github.io/us-sales-jobs-ote-dataset-2027/europe-us-b2b-sales-jobs.html?role=sdr&country=US).",
        f"- New sales jobs by email, free: [salesjobs.now]({link('/')})",
        "- The same list as data: [data/jobs.json](data/jobs.json), free to reuse with credit (CC BY 4.0)", "",
    ]
    if starts:
        readme += ["## By season", "", ", ".join(f"[{label}](starts/{slug(label)}.md) ({len(some)})" for label, some in starts), "",
                   "Only the jobs whose title names a season are counted here.", ""]
    if years:
        readme += ["## By your year in college", "", ", ".join(f"[{label}](years/{slug(label)}.md) ({len(some)})" for label, some in years), "",
                   "Your year today. Only the jobs whose posting names one are counted here.", ""]
    if kinds:
        readme += ["## By kind of work", "", ", ".join(f"[{k}](work/{slug(k)}.md) ({len(some)})" for k, some in kinds), ""]
    if fields:
        readme += ["## By field", "", ", ".join(f"[{first_up(f)}](fields/{slug(f)}.md) ({len(some)})" for f, some in fields), "",
                   "The field is what the company sells.", ""]
    readme += ["## By state", "", ", ".join(f"[{STATES[c]}](states/{slug(STATES[c])}.md) ({len(some)})" for c, some in ranked), "",
               *(["## By city", "", ", ".join(f"[{c}](cities/{slug(c)}.md) ({len(some)})" for c, some in cities), ""] if cities else []),
               "## By company", "", ", ".join(f"[{text(some[0]['employer'])}](employers/{key}.md) ({len(some)})" for key, some in big), "",
               "## Guides", ""] + [f"- [{label}]({link(path)})" for label, path in me["guides"]] + [""]
    # At most GROUP_MIN of a company here, its newest: one chain's hundred offices would fill the page, and its own page has them all.
    seen, front = {}, []
    for j in jobs:
        seen[j["employer_slug"]] = seen.get(j["employer_slug"], 0) + 1
        if seen[j["employer_slug"]] <= GROUP_MIN:
            front.append(j)
    table, room = rows(front), README_SIZE - len("\n".join(readme))
    fits = 2
    while fits < len(table) and (room := room - len(table[fits]) - 1) > 0:
        fits += 1
    table, shown = table[:fits], front[:fits - 2]
    readme += [f"## {'The newest jobs' if len(shown) < len(jobs) else 'All ' + str(len(jobs)) + ' jobs'}", ""]
    if len(shown) < len(jobs):
        readme += [f"{len(shown)} jobs, at most {GROUP_MIN} of each company. The other {len(jobs) - len(shown)} are on the pages by state, city, field and company above.", ""]
    readme += table + ["", "## Missing a company, or is a job closed?", "",
                             "Write to hello@salesjobs.now with the company or the job, and we look at it.", ""]
    written["README.md"] = "\n".join(readme)

    written["data/jobs.json"] = json.dumps({
        "source": "SalesJobs.Now (https://salesjobs.now)", "license": "CC BY 4.0", "updated": read,
        "jobs": [{"company": j["employer"], "title": j["title"], "places": j["places"], "states": j["states"], "cities": j.get("cities") or [], "fields": j.get("fields") or [], "kind": j.get("kind"), "pay": j["pay"],
                  "season": j["start"]["label"] if j.get("start") else None, "posted": j["posted"], "url": link(j["url"]),
                  **({"facts": j["facts"], "terms": j["terms"]} if j.get("facts") else {})} for j in jobs],
    }, indent=1, ensure_ascii=False) + "\n"
    pages = f"https://{OWNER}.github.io/{me['repo']}/"
    written["data/pages.txt"] = "\n".join([pages] + [pages + p[:-3] + ".html" for p in sorted(best, key=lambda p: (-best[p], p))]) + "\n"

    for path, body in written.items():
        full = os.path.join(ROOT, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(body)
    # A company or a season that no longer has enough jobs has no page: an old one would show closed jobs as open.
    for folder in ("states", "cities", "fields", "work", "employers", "starts", "years"):
        full = os.path.join(ROOT, folder)
        for name in os.listdir(full) if os.path.isdir(full) else []:
            if name.endswith(".md") and f"{folder}/{name}" not in written:
                os.remove(os.path.join(full, name))
    print(f"{len(jobs)} jobs, {len(by_employer)} companies, {len(ranked)} state pages, {len(cities)} city pages, {len(fields)} field pages, {len(kinds)} kinds of work, {len(years)} year pages, {len(big)} company pages, {len(starts)} season pages, "
          f"README {len(written['README.md']) // 1024} KB")


if __name__ == "__main__":
    main()
