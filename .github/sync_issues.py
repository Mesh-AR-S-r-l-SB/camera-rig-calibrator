"""One-way copy of GitHub issues, comments and labels into Forgejo.

Run by workflows/sync-issues.yaml. Imported items carry a hidden marker, so the next run
updates them instead of creating them again. Nothing is ever deleted.
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request

ISSUE_MARK = re.compile(r"<!-- gh-issue:(\d+) -->\s*$")
COMMENT_MARK = re.compile(r"<!-- gh-comment:(\d+) -->\s*$")


class Api:
    def __init__(self, base, token, page_param):
        self.base = base.rstrip("/")
        self.token = token
        self.page_param = page_param

    def request(self, method, path, data=None):
        headers = {"Accept": "application/json", "User-Agent": "issue-sync"}
        if self.token:
            headers["Authorization"] = f"token {self.token}"
        body = None
        if data is not None:
            body = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, body, headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                raw = response.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")[:500]
            sys.exit(f"{method} {self.base + path}: HTTP {error.code} {detail}")
        return json.loads(raw) if raw else None

    def pages(self, path):
        sep = "&" if "?" in path else "?"
        page = 1
        while True:
            items = self.request("GET", f"{path}{sep}{self.page_param}&page={page}")
            if not items:
                return
            yield from items
            page += 1


def text(item, mark):
    """Body of the copy: author and link, original text without pings, marker."""
    author = item["user"]["login"] if item.get("user") else "ghost"
    original = (item.get("body") or "").replace("\r\n", "\n").strip()
    # A zero-width space stops @name from notifying whoever has that name on Forgejo
    original = re.sub(r"@(?=\w)", "@\u200b", original)
    head = f"*From GitHub, by **{author}** on {item['created_at'][:10]}: {item['html_url']}*"
    return "\n\n".join(part for part in (head, original, mark) if part)


def same(a, b):
    return (a or "").replace("\r\n", "\n").strip() == (b or "").replace("\r\n", "\n").strip()


def marked(items, mark):
    found = {}
    for item in items:
        match = mark.search(item.get("body") or "")
        if match:
            found.setdefault(int(match.group(1)), item)
    return found


def sync(github, forge):
    source_labels = list(github.pages("/labels"))
    labels = {label["name"]: label["id"] for label in forge.pages("/labels")}
    for label in source_labels:
        if label["name"] not in labels:
            created = forge.request("POST", "/labels", {
                "name": label["name"], "color": "#" + label["color"],
                "description": label.get("description") or ""})
            labels[label["name"]] = created["id"]
    from_github = {label["name"] for label in source_labels}

    copies = marked(forge.pages("/issues?state=all&type=issues"), ISSUE_MARK)
    numbers = {}  # GitHub number -> Forgejo number
    # Oldest first, so that new copies are numbered in the same order
    for issue in github.pages("/issues?state=all&sort=created&direction=asc"):
        if "pull_request" in issue:
            continue
        number = issue["number"]
        body = text(issue, f"<!-- gh-issue:{number} -->")
        copy = copies.get(number)
        if copy is None:
            copy = forge.request("POST", "/issues", {"title": issue["title"], "body": body})
            print(f"#{number} -> #{copy['number']}: created")
        numbers[number] = copy["number"]
        path = f"/issues/{copy['number']}"

        if (copy["title"] != issue["title"] or copy["state"] != issue["state"]
                or not same(copy.get("body"), body)):
            forge.request("PATCH", path, {
                "title": issue["title"], "body": body, "state": issue["state"]})
            print(f"#{number}: updated")

        current = {label["name"] for label in copy.get("labels") or []}
        # Labels that exist only on Forgejo are left where they are
        wanted = {label["name"] for label in issue["labels"]} | (current - from_github)
        if wanted != current:
            forge.request("PUT", f"{path}/labels", {"labels": sorted(labels[n] for n in wanted)})

    comments = marked(forge.pages("/issues/comments"), COMMENT_MARK)
    for comment in github.pages("/issues/comments?sort=created&direction=asc"):
        number = int(comment["issue_url"].rsplit("/", 1)[1])
        if number not in numbers:  # comment on a pull request
            continue
        body = text(comment, f"<!-- gh-comment:{comment['id']} -->")
        copy = comments.get(comment["id"])
        if copy is None:
            forge.request("POST", f"/issues/{numbers[number]}/comments", {"body": body})
            print(f"#{number}: comment {comment['id']} copied")
        elif not same(copy["body"], body):
            forge.request("PATCH", f"/issues/comments/{copy['id']}", {"body": body})
            print(f"#{number}: comment {comment['id']} updated")


def main():
    env = os.environ
    github = Api(f"https://api.github.com/repos/{env['SOURCE_REPO']}",
                 env.get("SOURCE_TOKEN"), "per_page=100")
    forge = Api(f"{env['TARGET_API']}/repos/{env['TARGET_REPO']}",
                env["TARGET_TOKEN"], "limit=50")
    sync(github, forge)


if __name__ == "__main__":
    main()
