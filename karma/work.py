"""Apps for work and projects: GitLab, Todoist, Notion and Kaggle."""

import base64
import json
import re
import time
from urllib.parse import urlencode

from .apps import App, Trouble, fetch_json, flat, happened, seconds, site_of, utc, waits
from .i18n import t

TODOIST = "https://api.todoist.com/api/v1"
NOTION = "https://api.notion.com/v1"
KAGGLE = "https://api.kaggle.com/v1/competitions.CompetitionApiService"
DAY = 86400
TOKEN = {"name": "token", "label": "Token", "secret": True}


# ---------- GitLab ----------

class GitLab(App):
    id, name, every = "gitlab", "GitLab", 60.0
    kind = "Code"
    sees = "merge requests, issues, reviews and pushes on GitLab"
    says = "I look at your merge requests, issues, reviews and pushes, and send Sarvam what's new when a task may need it."
    form = {"steps": "Make an access token with only the read_api scope, and paste it here.",
            "link": ["Make a token on gitlab.com", "https://gitlab.com/-/user_settings/personal_access_tokens?name=Karma&scopes=read_api"],
            "fields": [TOKEN, {"name": "site", "label": "GitLab address, only if it isn't gitlab.com"}], "note": "It's saved only on this laptop."}
    DID = {"opened": "Opened", "closed": "Closed", "accepted": "Merged", "approved": "Approved"}

    def call(self, key, path, **given):
        return fetch_json(self.name, f"{key['site']}/api/v4/{path}{'?' + urlencode(given) if given else ''}", headers={"PRIVATE-TOKEN": key["token"]})

    def connect(self, given):
        site = site_of(str(given.get("site", "")).strip() or "gitlab.com", self.name, "gitlab.yourcollege.edu", "token")
        token = str(given.get("token", "")).strip()
        if not re.fullmatch(r"[\w.-]{20,255}", token):
            raise Trouble(t("That doesn't look like a GitLab token."))
        key = {"site": site, "token": token}
        me = self.call(key, "user")
        key["user"] = me["id"]
        return flat(me["username"], 60), key

    def look(self, key, since, known, wanted):
        found = []
        for event in self.call(key, "events", after=utc(since - DAY, "%Y-%m-%d"), per_page=100):
            at, action, push = seconds(event["created_at"]), event.get("action_name", ""), event.get("push_data")
            if at < since:
                continue
            if push:
                what = f"Pushed to branch {flat(push.get('ref'), 60)}" + (f': "{flat(push["commit_title"], 90)}"' if push.get("commit_title") else "")
                found.append(happened(self.id, event["id"], at, what))
                continue
            kind = {"MergeRequest": "mr", "Issue": "issue"}.get(event.get("target_type"))
            if kind and action in self.DID:
                thing = f"{event['project_id']}:{event['target_iid']}"
                settles = action == ("closed" if kind == "issue" else "approved")
                words = f'{self.DID[action]} {"merge request !" if kind == "mr" else "issue #"}{event["target_iid"]} "{flat(event["target_title"], 120)}"'
                found.append(happened(self.id, event["id"], at, words, item=f"gitlab:{kind}:{thing}" if settles else ""))
        due = [waits(self.id, f"issue:{i['project_id']}:{i['iid']}", i["title"], f"Issue #{i['iid']} is closed", i["references"]["full"], seconds(i.get("due_date")))
               for i in self.call(key, "issues", scope="assigned_to_me", state="opened", per_page=20)]
        due += [waits(self.id, f"mr:{m['project_id']}:{m['iid']}", f"Review {m['title']}", f"Merge request !{m['iid']} is approved", m["references"]["full"])
                for m in self.call(key, "merge_requests", scope="all", state="opened", reviewer_id=key["user"], per_page=20)]
        return found, due


# ---------- Todoist ----------

class Todoist(App):
    id, name, every = "todoist", "Todoist", 120.0
    kind = "Planning"
    sees = "tasks they complete in Todoist"
    says = "I look at your tasks there, and send Sarvam what you complete when a task may need it."
    private = True
    form = {"steps": "Copy your API token from Todoist's settings, under Integrations, then Developer.",
            "link": ["Open Todoist's developer settings", "https://app.todoist.com/app/settings/integrations/developer"],
            "fields": [TOKEN], "note": "The token could do more than read, but Karma only reads. It's saved only on this laptop."}

    def call(self, key, path, **given):
        return fetch_json(self.name, f"{TODOIST}/{path}{'?' + urlencode(given) if given else ''}", headers={"Authorization": f"Bearer {key['token']}"})

    def connect(self, given):
        token = str(given.get("token", "")).strip()
        if not re.fullmatch(r"\w{30,80}", token):
            raise Trouble(t("A Todoist token is a long run of letters and numbers."))
        key = {"token": token}
        me = self.call(key, "user")
        return flat(me.get("full_name") or me.get("email"), 60), key

    def look(self, key, since, known, wanted):
        found, due, now = [], [], time.time()
        done = self.call(key, "tasks/completed/by_completion_date", since=utc(since), until=utc(now + DAY), limit=100)
        for task in done["items"]:
            at = seconds(task.get("completed_at"))
            if at >= since:
                found.append(happened(self.id, task["id"], at, f'Completed "{flat(task["content"], 120)}" in Todoist', item=f"todoist:{task['id']}"))
        for task in self.call(key, "tasks", limit=200)["results"]:
            day = (task.get("due") or {}).get("date")
            if not day:
                continue
            at = seconds(day if "T" in day else f"{day}T23:59:00")
            if at < now + 14 * DAY or f"todoist:{task['id']}" in wanted:
                due.append(waits(self.id, task["id"], task["content"], "Completed in Todoist", "In Todoist", at))
        return found, sorted(due, key=lambda d: d["at"])[:20]


# ---------- Notion ----------

DONE = {"done", "complete", "completed"}


def title_of(page):
    for value in page.get("properties", {}).values():
        if value.get("type") == "title":
            return "".join(t.get("plain_text", "") for t in value["title"])
    return ""


def finished(page):
    """True or False for a page that is a task, going by its status or a Done box. None for any other page."""
    for name, value in page.get("properties", {}).items():
        if value.get("type") == "status" and value.get("status"):
            return value["status"]["name"].strip().lower() in DONE
        if value.get("type") == "checkbox" and name.strip().lower() in DONE:
            return value["checkbox"]
    return None


class Notion(App):
    id, name, every = "notion", "Notion", 120.0
    kind = "Writing and email"
    sees = "pages they edit and tasks they tick off in Notion"
    says = "I look at pages edited lately and tasks ticked off. Sarvam gets a page only when a task looks in Notion, or when the two share a word."
    private = True
    MOST = 6  # pages whose words are read in one go
    form = {"steps": "Make a personal access token in Notion. An integration secret works too, if you share your pages with it.",
            "link": ["Make a token in Notion", "https://www.notion.so/developers/tokens"],
            "fields": [TOKEN], "note": "Give it only read access. It's saved only on this laptop."}

    def call(self, key, path, body=None):
        headers = {"Authorization": f"Bearer {key['token']}", "Notion-Version": "2026-03-11", "Content-Type": "application/json"}
        return fetch_json(self.name, f"{NOTION}/{path}", None if body is None else json.dumps(body).encode(), headers)

    def connect(self, given):
        token = str(given.get("token", "")).strip()
        if not re.fullmatch(r"(ntn|secret)_\w{20,200}", token):
            raise Trouble(t("A Notion token starts with ntn_ or secret_."))
        key = {"token": token}
        me = self.call(key, "users/me")
        owner = (me.get("bot") or {}).get("owner") or {}
        key["user"] = (owner.get("user") or {}).get("id", "")  # empty for an integration that no one person owns
        return flat((me.get("bot") or {}).get("workspace_name") or me.get("name"), 60), key

    def words(self, key, page):
        try:
            blocks = self.call(key, f"blocks/{page}/children?page_size=50")["results"]
        except Trouble:
            return ""  # the token may see the page's name and not its words
        text = " ".join("".join(t.get("plain_text", "") for t in (b.get(b.get("type")) or {}).get("rich_text", [])) for b in blocks)
        return flat(text, 600)

    def look(self, key, since, known, wanted):
        reply = self.call(key, "search", {"filter": {"property": "object", "value": "page"}, "sort": {"direction": "descending", "timestamp": "last_edited_time"}, "page_size": 100})
        found, due, read = [], [], 0
        for page in reply["results"]:
            at, title, done = seconds(page["last_edited_time"]), flat(title_of(page) or "Untitled", 120), finished(page)
            if done is False:
                day = next((v["date"]["start"] for v in page["properties"].values() if v.get("type") == "date" and v.get("date")), "")
                if day:
                    due.append(waits(self.id, page["id"], title, "Marked done in Notion", "In Notion", seconds(day if "T" in day else f"{day}T23:59:00")))
            editor = (page.get("last_edited_by") or {}).get("id")
            if at < since or (key["user"] and editor != key["user"]):
                continue  # someone else's edit is not the user's work
            if done:
                found.append(happened(self.id, page["id"], at, f'Ticked off "{title}" in Notion', item=f"notion:{page['id']}"))
                continue
            more = ""
            if read < self.MOST:
                more, read = self.words(key, page["id"]), read + 1
            found.append(happened(self.id, page["id"], at, f'Edited the Notion page "{title}"', more))
        return found, sorted(due, key=lambda d: d["at"])[:20]


# ---------- Kaggle ----------

class Kaggle(App):
    id, name, every = "kaggle", "Kaggle", 600.0
    kind = "Coding practice"
    sees = "competition submissions on Kaggle"
    says = "I look at the competitions you entered and what you submit, and send Sarvam what's new when a task may need it."
    MOST = 6  # competitions looked at in one go
    form = {"steps": "Make an API token in Kaggle's settings and paste it here. For an older kaggle.json key, type your username too.",
            "link": ["Open Kaggle's settings", "https://www.kaggle.com/settings"],
            "fields": [TOKEN, {"name": "user", "label": "Username, only for a kaggle.json key"}], "note": "It's saved only on this laptop."}

    def call(self, key, method, **body):
        if key["user"]:
            sign = "Basic " + base64.b64encode(f"{key['user']}:{key['token']}".encode()).decode()
        else:
            sign = f"Bearer {key['token']}"
        return fetch_json(self.name, f"{KAGGLE}/{method}", json.dumps(body).encode(), {"Authorization": sign, "Content-Type": "application/json"})

    def connect(self, given):
        token, user = str(given.get("token", "")).strip(), str(given.get("user", "")).strip()
        if not re.fullmatch(r"[\w-]{20,200}", token):
            raise Trouble(t("That doesn't look like a Kaggle token."))
        key = {"token": token, "user": user}
        self.call(key, "ListCompetitions", group="COMPETITION_LIST_TAB_ENTERED")
        return user or "your token", key

    def look(self, key, since, known, wanted):
        now, found, due = time.time(), [], []
        entered = self.call(key, "ListCompetitions", group="COMPETITION_LIST_TAB_ENTERED").get("competitions", [])
        live = [(c, seconds(c.get("deadline"))) for c in entered]
        live = sorted((pair for pair in live if pair[1] > since), key=lambda pair: pair[1])[:self.MOST]
        for competition, at in live:
            slug = competition["ref"].rstrip("/").rsplit("/", 1)[-1]
            title = flat(competition.get("title") or slug, 100)
            for sent in self.call(key, "ListSubmissions", competitionName=slug).get("submissions", []):
                when = seconds(sent.get("date") and sent["date"].rstrip("Z") + "Z")  # Kaggle's times are UTC
                if when >= since:
                    score = f", scoring {flat(sent['publicScore'], 20)}" if sent.get("publicScore") else ""
                    found.append(happened(self.id, sent["ref"], when, f'Submitted to the Kaggle competition "{title}"{score}', flat(sent.get("description"), 100), item=f"kaggle:{slug}"))
            if at > now:
                due.append(waits(self.id, slug, f"Submit to {title}", f"A submission is made to {title}", "Kaggle competition deadline", at))
        return found, due


def apps():
    return [GitLab(), Todoist(), Notion(), Kaggle()]
