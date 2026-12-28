"""Ask people who submit a tool to star the repository, and mark who has.

Reads every open submission: a pull request, or an issue made with the "Add a tool" form. One comment at most, because
the label remembers it. Runs again whenever somebody stars the repository. `--dry-run` only prints.

GitHub shows a repository's list of stars only to its admins and collaborators, so this reads each person's own public
list. Someone who hides that list is still seen at the moment they star, because the event names them.
"""

import json
import os
import subprocess
import sys
from urllib.parse import quote

REPO = os.environ["GITHUB_REPOSITORY"]
WAITING, READY = "needs star", "ready to review"
RULES = f"https://github.com/{REPO}/blob/main/CONTRIBUTING.md"
TEXT = (
    "Thanks for your submission! Before we review it, please star this repository. It's one of our [rules]({rules}) "
    "and helps more people find the tools here.\n\n{next}"
)
NEXT = {
    True: "We'll see the star by ourselves, so you don't need to change this pull request.",
    False: "We'll see the star by ourselves. You don't need to open a pull request: if the tool fits, we add it for you.",
}


def gh(*args: str) -> str:
    done = subprocess.run(["gh", *args], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(done.stderr.strip())
    return done.stdout


def pages(path: str) -> list[dict]:
    return [item for page in json.loads(gh("api", "--paginate", "--slurp", path)) for item in page]


def has_starred(login: str, since: str) -> bool:
    """Newest stars come first, so stop at the first one older than the repository."""
    if os.environ.get("GITHUB_EVENT_NAME") == "watch" and os.environ["GITHUB_ACTOR"].lower() == login.lower():
        return True
    for page in range(1, 100):
        path = f"users/{login}/starred?sort=created&direction=desc&per_page=100&page={page}"
        stars = json.loads(gh("api", "-H", "Accept: application/vnd.github.star+json", path))
        if any(star["repo"]["full_name"].lower() == REPO.lower() for star in stars):
            return True
        if len(stars) < 100 or stars[-1]["starred_at"] < since:
            return False
    return False


def change(dry: bool, *args: str) -> None:
    print("would run:" if dry else "ran:", " ".join(args)[:120].replace("\n", " "))
    if not dry:
        gh(*args)


def main(dry: bool) -> None:
    since = json.loads(gh("api", f"repos/{REPO}"))["created_at"]
    if not dry:
        for name, color in ((WAITING, "d4a72c"), (READY, "2da44e")):
            gh("label", "create", name, "--color", color, "--force", "--repo", REPO)
    for item in pages(f"repos/{REPO}/issues?state=open&per_page=100"):
        is_pull = "pull_request" in item
        ours = item["user"]["type"] == "Bot" or item["author_association"] in ("OWNER", "MEMBER")
        if ours or not (is_pull or item["title"].startswith("Add:")):
            continue
        number, login = str(item["number"]), item["user"]["login"]
        labels = {label["name"] for label in item["labels"]}
        starred = has_starred(login, since)
        print(f"#{number} {login}: {'starred' if starred else 'no star'}")
        path = f"repos/{REPO}/issues/{number}"
        if starred and READY not in labels:
            change(dry, "api", f"{path}/labels", "-f", f"labels[]={READY}")
            if WAITING in labels:
                change(dry, "api", "-X", "DELETE", f"{path}/labels/{quote(WAITING)}")
        if not starred and not labels & {WAITING, READY}:
            change(dry, "api", f"{path}/labels", "-f", f"labels[]={WAITING}")
            change(dry, "api", f"{path}/comments", "-f", "body=" + TEXT.format(rules=RULES, next=NEXT[is_pull]))


if __name__ == "__main__":
    main("--dry-run" in sys.argv)
