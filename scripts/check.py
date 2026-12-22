"""Check README.md: entry format, order, duplicates, contents links and (with --links) dead links.

--links also writes the check date into README.md. Sites that refuse automated
requests are reported as blocked, not dead.
"""

import concurrent.futures
import datetime
import pathlib
import re
import subprocess
import sys

README = pathlib.Path(__file__).resolve().parent.parent / "README.md"
ENTRY = re.compile(r"^- \[([^\]]+)\]\((https://[^)\s]+)\) - (.+)\.$")
AGENT = "Mozilla/5.0 (compatible; awesome-list-link-check)"
DEAD = {"404", "410"}


def entries(text):
    section, found, problems = "", [], []
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("## ") or line.startswith("### "):
            section = line.lstrip("# ")
        elif line.startswith("- [") and "](#" not in line:
            match = ENTRY.match(line)
            if match:
                found.append((section, match[1], match[2]))
            else:
                problems.append(f"line {number}: wrong format: {line[:80]}")
    return found, problems


def broken_anchors(text):
    slugs = {
        re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        for heading in re.findall(r"^#+ (.+)$", text, re.M)
    }
    return [f"contents link goes nowhere: #{a}"
            for a in re.findall(r"\]\(#([^)]+)\)", text) if a not in slugs]


def order_and_duplicates(found):
    problems, seen = [], set()
    for section in dict.fromkeys(s for s, _, _ in found):
        names = [n.lower() for s, n, _ in found if s == section]
        for before, after in zip(names, names[1:]):
            if before > after:
                problems.append(f"{section}: '{after}' should come before '{before}'")
    for _, name, url in found:
        key = url.rstrip("/").lower()
        if key in seen:
            problems.append(f"duplicate link: {name} {url}")
        seen.add(key)
    return problems


def status(url):
    code = "000"
    for _ in range(2):
        result = subprocess.run(
            ["curl", "-sL", "-o", "/dev/null", "-m", "20", "-A", AGENT,
             "-w", "%{http_code}", "--", url],
            capture_output=True, text=True,
        )
        code = result.stdout or "000"
        if code.startswith("2") or code in DEAD:
            break
    return code


def check_links(found):
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        codes = list(pool.map(status, [url for _, _, url in found]))
    dead = []
    for (_, name, url), code in zip(found, codes):
        if code in DEAD or code == "000":
            dead.append(f"dead ({code}): {name} {url}")
        elif not code.startswith("2"):
            print(f"blocked ({code}): {name} {url}")
    return dead


def main():
    text = README.read_text()
    found, problems = entries(text)
    problems += broken_anchors(text) + order_and_duplicates(found)
    if "--links" in sys.argv:
        problems += check_links(found)
        today = datetime.datetime.now(datetime.timezone.utc)
        stamp = f"**Links last checked:** {today:%B} {today.day}, {today.year}"
        README.write_text(re.sub(
            r"(<!-- checked:start -->\n).*?(\n<!-- checked:end -->)",
            lambda m: m[1] + stamp + m[2], text, flags=re.S))
    print(f"{len(found)} entries, {len(problems)} problems")
    print("\n".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
