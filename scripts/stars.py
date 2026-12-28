"""Ask people who submit a tool to star the repository, and mark who has.

Reads every open submission: a pull request, or an issue made with the "Add a tool" form. One comment at most, because
the label remembers it. Runs again whenever somebody stars the repository. `--dry-run` only prints.
"""

import json
import os
import subprocess
import sys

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
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def pages(path: str) -> list[dict]:
    return [item for page in json.loads(gh("api", "--paginate", "--slurp", path)) for item in page]


def change(dry: bool, *args: str) -> None:
    print("would run:" if dry else "ran:", " ".join(args)[:120].replace("\n", " "))
    if not dry:
        gh(*args)


def main(dry: bool) -> None:
    stars = {user["login"].lower() for user in pages(f"repos/{REPO}/stargazers?per_page=100")}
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
        starred = login.lower() in stars
        print(f"#{number} {login}: {'starred' if starred else 'no star'}")
        if starred and READY not in labels:
            change(dry, "issue", "edit", number, "--repo", REPO, "--add-label", READY)
            if WAITING in labels:
                change(dry, "issue", "edit", number, "--repo", REPO, "--remove-label", WAITING)
        if not starred and not labels & {WAITING, READY}:
            change(dry, "issue", "comment", number, "--repo", REPO, "--body", TEXT.format(rules=RULES, next=NEXT[is_pull]))
            change(dry, "issue", "edit", number, "--repo", REPO, "--add-label", WAITING)


if __name__ == "__main__":
    main("--dry-run" in sys.argv)
