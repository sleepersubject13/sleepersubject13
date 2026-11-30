import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path


# --------------------------------------------------
# Configuration
# --------------------------------------------------

USERNAME = os.environ["GITHUB_USERNAME"]
TOKEN = os.environ["REPOSITORIES_TOKEN"]

PROFILE_REPO = USERNAME.lower()
API = "https://api.github.com"

OUTPUT = Path("assets/tech-stack.svg")

# Only include actual programming languages in the chart.
# HTML, CSS, JSON, YAML, Markdown, and similar formats
# are deliberately excluded.

PROGRAMMING_LANGUAGES = {
    "C++", "C", "Python", "TypeScript", "JavaScript",
    "Dart", "Solidity", "Nim", "Rust", "Go", "Java",
    "Kotlin", "Swift", "Ruby", "PHP", "C#", "Shell",
    "Lua", "Elixir", "Haskell", "Scala", "OCaml",
    "Julia", "R", "Perl", "PowerShell", "Zig",
}

MAX_LANGUAGES = 7

LANGUAGE_COLORS = {
    "C++": "#B65D42",
    "C": "#657C91",
    "Python": "#B99750",
    "TypeScript": "#597A91",
    "JavaScript": "#C4A34E",
    "Dart": "#628B8C",
    "Solidity": "#81749A",
    "Nim": "#A66E4F",
    "Rust": "#A65F48",
    "Go": "#659B9A",
    "Java": "#B66F50",
    "Kotlin": "#81749A",
    "Swift": "#C27A50",
    "Ruby": "#A65D5D",
    "PHP": "#777B9B",
    "C#": "#71865D",
    "Shell": "#8B8B65",
    "Lua": "#7185A0",
    "Elixir": "#987DAA",
    "Haskell": "#8C795F",
    "Scala": "#A65D5D",
    "OCaml": "#B17B50",
    "Julia": "#718B75",
    "R": "#7185A0",
    "Perl": "#777B9B",
    "PowerShell": "#628B8C",
    "Zig": "#C27A50",
}

# Warm, neutral colours. The SVG has its own background,
# so it looks consistent in GitHub light and dark themes.

BG = "#F1EBDD"
INK = "#292820"
MUTED = "#777365"
FAINT = "#A59D8B"
RULE = "#D5CBB8"
ACCENT = "#A9573D"
PAPER_WHITE = "#F8F4EA"


# --------------------------------------------------
# GitHub API
# --------------------------------------------------

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "github-tech-stack-generator",
}


def request(url, accept=None):
    headers = HEADERS.copy()

    if accept:
        headers["Accept"] = accept

    req = urllib.request.Request(url, headers=headers)

    with urllib.request.urlopen(req, timeout=30) as response:
        return response.read()


def get_json(url):
    return json.loads(request(url).decode("utf-8"))


def get_repositories():
    """Fetch repositories owned by the authenticated user."""

    repositories = []
    page = 1

    while True:
        url = (
            f"{API}/user/repos"
            f"?visibility=all"
            f"&affiliation=owner"
            f"&per_page=100"
            f"&page={page}"
        )

        batch = get_json(url)

        if not batch:
            break

        for repo in batch:
            if repo["name"].lower() == PROFILE_REPO:
                continue

            if repo.get("fork") or repo.get("archived"):
                continue

            repositories.append(repo)

        page += 1

    return repositories


def get_repository_languages(repo):
    owner = repo["owner"]["login"]
    name = repo["name"]

    url = f"{API}/repos/{owner}/{name}/languages"

    return get_json(url)


def get_repository_files(repo):
    """Get file paths from the repository's default branch."""

    owner = repo["owner"]["login"]
    name = repo["name"]
    branch = repo["default_branch"]

    url = (
        f"{API}/repos/{owner}/{name}"
        f"/git/trees/{urllib.parse.quote(branch, safe='')}"
        f"?recursive=1"
    )

    data = get_json(url)

    if data.get("truncated"):
        print(f"Warning: file tree truncated for {name}")

    return [
        item["path"]
        for item in data.get("tree", [])
        if item["type"] == "blob"
    ]


def read_repository_file(repo, path):
    """Read a small repository file using the authenticated API."""

    owner = repo["owner"]["login"]
    name = repo["name"]

    encoded_path = urllib.parse.quote(path, safe="/")

    url = (
        f"{API}/repos/{owner}/{name}"
        f"/contents/{encoded_path}"
    )

    try:
        content = request(
            url,
            accept="application/vnd.github.raw+json",
        )
        return content.decode("utf-8", errors="replace")

    except (urllib.error.HTTPError, urllib.error.URLError):
        return ""


# --------------------------------------------------
# Technology detection
# --------------------------------------------------

def detect_technologies(repo, files):
    found = set()

    file_names = {
        Path(path).name.lower()
        for path in files
    }

    file_paths = {
        path.lower()
        for path in files
    }

    # File-based detection

    if "pubspec.yaml" in file_names:
        found.update({"Flutter", "Dart"})

    if "package.json" in file_names:
        found.add("JavaScript")

        package = read_repository_file(repo, "package.json")

        try:
            data = json.loads(package)

            dependencies = {}

            for section in (
                "dependencies",
                "devDependencies",
            ):
                dependencies.update(data.get(section, {}))

            if "typescript" in dependencies:
                found.add("TypeScript")

            if "react" in dependencies:
                found.add("React")

            if "next" in dependencies:
                found.add("Next.js")

            if "@supabase/supabase-js" in dependencies:
                found.add("Supabase")

            if "firebase" in dependencies:
                found.add("Firebase")

        except (json.JSONDecodeError, TypeError):
            pass

    if "dockerfile" in file_names or "docker-compose.yml" in file_names:
        found.add("Docker")

    if "cmakelists.txt" in file_names:
        found.add("CMake")

    if any(path.endswith(".sol") for path in file_paths):
        found.add("Solidity")

    if any(path.endswith((".cpp", ".cc", ".cxx", ".hpp", ".h")) for path in file_paths):
        found.add("C++")

    if any(path.endswith(".nim") for path in file_paths):
        found.add("Nim")

    if any(path.endswith(".py") for path in file_paths):
        found.add("Python")

    if any(path.endswith(".go") for path in file_paths):
        found.add("Go")

    if any(path.endswith(".rs") for path in file_paths):
        found.add("Rust")

    if any(path.endswith(".sql") for path in file_paths):
        found.add("PostgreSQL")

    # Flutter-related backend services

    if any("supabase" in path for path in file_paths):
        found.add("Supabase")

    if any("firebase" in path for path in file_paths):
        found.add("Firebase")

    return found


TECHNOLOGY_GROUPS = {
    "Languages & systems": [
        "C++", "C", "Python", "Nim", "Go", "Rust",
        "Solidity", "CMake",
    ],
    "Web": [
        "TypeScript", "JavaScript", "React", "Next.js",
    ],
    "Mobile": [
        "Flutter", "Dart",
    ],
    "Backend & data": [
        "Supabase", "Firebase", "PostgreSQL",
    ],
    "Infrastructure": [
        "Docker",
    ],
}


# --------------------------------------------------
# Statistics
# --------------------------------------------------

def collect_statistics():
    repositories = get_repositories()

    language_bytes = Counter()
    technology_repositories = Counter()

    for repo in repositories:
        name = repo["name"]

        print(f"Scanning {name}...")

        try:
            languages = get_repository_languages(repo)

            for language, size in languages.items():
                if language in PROGRAMMING_LANGUAGES:
                    language_bytes[language] += size

            files = get_repository_files(repo)

            technologies = detect_technologies(repo, files)

            for technology in technologies:
                technology_repositories[technology] += 1

        except Exception as error:
            print(f"Could not scan {name}: {error}")

    return (
        len(repositories),
        language_bytes,
        technology_repositories,
    )


def prepare_languages(language_bytes):
    if not language_bytes:
        return [], 0, 0

    # Nim is retained whenever it has actual repository data.
    ordered = sorted(
        language_bytes.items(),
        key=lambda item: item[1],
        reverse=True,
    )

    selected = ordered[:MAX_LANGUAGES]

    nim_value = language_bytes.get("Nim", 0)

    if nim_value and not any(name == "Nim" for name, _ in selected):
        selected[-1] = ("Nim", nim_value)

    # Remove duplicates and restore descending order.
    selected = list(dict(selected).items())
    selected.sort(key=lambda item: item[1], reverse=True)

    total = sum(language_bytes.values())
    selected_total = sum(value for _, value in selected)
    other = total - selected_total

    return selected, other, total


# --------------------------------------------------
# SVG helpers
# --------------------------------------------------

def svg_text(x, y, value, size=14, color=INK,
             family="Arial, sans-serif", weight="normal",
             anchor="start", letter_spacing=None):

    spacing = (
        f' letter-spacing="{letter_spacing}"'
        if letter_spacing is not None
        else ""
    )

    return (
        f'<text x="{x}" y="{y}" '
        f'font-family="{family}" '
        f'font-size="{size}" '
        f'font-weight="{weight}" '
        f'fill="{color}" '
        f'text-anchor="{anchor}"'
        f'{spacing}>'
        f'{escape(str(value))}</text>'
    )


def svg_line(x1, y1, x2, y2, color=RULE, width=1):
    return (
        f'<line x1="{x1}" y1="{y1}" '
        f'x2="{x2}" y2="{y2}" '
        f'stroke="{color}" stroke-width="{width}"/>'
    )


def pie_slice(cx, cy, radius, start_angle, end_angle, color):
    """Create a filled SVG pie slice."""

    start_x = cx + radius * math.cos(start_angle)
    start_y = cy + radius * math.sin(start_angle)

    end_x = cx + radius * math.cos(end_angle)
    end_y = cy + radius * math.sin(end_angle)

    large_arc = 1 if end_angle - start_angle > math.pi else 0

    return (
        f'<path d="M {cx} {cy} '
        f'L {start_x:.2f} {start_y:.2f} '
        f'A {radius} {radius} 0 {large_arc} 1 '
        f'{end_x:.2f} {end_y:.2f} Z" '
        f'fill="{color}" stroke="{BG}" stroke-width="2"/>'
    )


def build_pie_chart(languages, other, total):
    if total == 0:
        return (
            '<circle cx="250" cy="355" r="115" '
            f'fill="{RULE}"/>'
        )

    pieces = []
    angle = -math.pi / 2

    values = list(languages)

    if other > 0:
        values.append(("Other", other))

    for language, value in values:
        next_angle = angle + (value / total) * 2 * math.pi

        color = (
            LANGUAGE_COLORS.get(language, FAINT)
            if language != "Other"
            else "#BDB5A5"
        )

        pieces.append(
            pie_slice(
                250,
                355,
                115,
                angle,
                next_angle,
                color,
            )
        )

        angle = next_angle

    return "\n".join(pieces)


# --------------------------------------------------
# SVG generation
# --------------------------------------------------

def generate_svg(
    repository_count,
    language_bytes,
    technology_repositories,
):
    languages, other, total = prepare_languages(language_bytes)

    width = 1000

    technology_rows = []

    for group, known_technologies in TECHNOLOGY_GROUPS.items():
        present = [
            technology
            for technology in known_technologies
            if technology_repositories.get(technology, 0) > 0
        ]

        if present:
            technology_rows.append((group, present))

    technology_height = len(technology_rows) * 78

    height = 760 + technology_height

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}">',

        f'<rect width="{width}" height="{height}" fill="{BG}"/>',

        # Header
        svg_text(
            55, 48,
            "FIELD NOTES  /  ENGINEERING",
            12, MUTED,
            family="'Courier New', monospace",
            weight="bold",
            letter_spacing="1.5",
        ),

        svg_text(
            945, 48,
            datetime.now(timezone.utc).strftime("%Y"),
            12, MUTED,
            family="'Courier New', monospace",
            anchor="end",
        ),

        svg_text(
            55, 112,
            "Technologies",
            43, INK,
            family="Georgia, serif",
        ),

        svg_text(
            57, 145,
            "A snapshot of the tools behind my projects.",
            15, MUTED,
        ),

        svg_line(55, 177, 945, 177),

        # Language section
        svg_text(
            55, 220,
            "01 / Languages",
            25, INK,
            family="Georgia, serif",
        ),

        svg_text(
            55, 250,
            "DISTRIBUTION BY REPOSITORY LANGUAGE BYTES",
            11, MUTED,
            family="'Courier New', monospace",
            letter_spacing="0.7",
        ),

        # Pie chart
        build_pie_chart(languages, other, total),

        # Language legend
        svg_text(
            490, 285,
            "LANGUAGE",
            11, MUTED,
            family="'Courier New', monospace",
            weight="bold",
        ),

        svg_text(
            900, 285,
            "SHARE",
            11, MUTED,
            family="'Courier New', monospace",
            weight="bold",
            anchor="end",
        ),
    ]

    legend_y = 325

    if languages:
        for language, value in languages:
            percentage = value / total * 100

            color = LANGUAGE_COLORS.get(language, FAINT)

            svg.append(
                f'<rect x="490" y="{legend_y - 12}" '
                f'width="12" height="12" fill="{color}"/>'
            )

            svg.append(
                svg_text(
                    515, legend_y,
                    language,
                    16, INK,
                )
            )

            svg.append(
                svg_text(
                    900, legend_y,
                    f"{percentage:.1f}%",
                    15, MUTED,
                    family="'Courier New', monospace",
                    anchor="end",
                )
            )

            legend_y += 36

    else:
        svg.append(
            svg_text(
                490, 340,
                "No programming language data available.",
                14, MUTED,
            )
        )

    # Other appears below the complete chart and legend.
    other_y = max(legend_y + 5, 510)

    svg.append(svg_line(55, other_y, 945, other_y))

    if other > 0 and total > 0:
        other_percentage = other / total * 100

        svg.append(
            f'<rect x="55" y="{other_y + 22}" '
            f'width="12" height="12" fill="#BDB5A5"/>'
        )

        svg.append(
            svg_text(
                80, other_y + 34,
                "OTHER / REMAINING PROGRAMMING LANGUAGES",
                12, MUTED,
                family="'Courier New', monospace",
            )
        )

        svg.append(
            svg_text(
                945, other_y + 34,
                f"{other_percentage:.1f}%",
                13, MUTED,
                family="'Courier New', monospace",
                anchor="end",
            )
        )

    # Technology section
    technology_top = other_y + 95

    svg.append(svg_line(55, technology_top, 945, technology_top))

    svg.append(
        svg_text(
            55, technology_top + 43,
            "02 / Tools & frameworks",
            25, INK,
            family="Georgia, serif",
        )
    )

    svg.append(
        svg_text(
            55, technology_top + 70,
            "DETECTED ACROSS PROJECT REPOSITORIES",
            11, MUTED,
            family="'Courier New', monospace",
            letter_spacing="0.7",
        )
    )

    group_y = technology_top + 120

    for group, technologies in technology_rows:
        svg.append(
            svg_text(
                55, group_y,
                group.upper(),
                11, ACCENT,
                family="'Courier New', monospace",
                weight="bold",
                letter_spacing="0.7",
            )
        )

        svg.append(
            svg_text(
                300, group_y,
                "  ·  ".join(technologies),
                16, INK,
            )
        )

        group_y += 60
        svg.append(svg_line(55, group_y - 25, 945, group_y - 25))

    # Footer
    footer_y = group_y + 25

    svg.append(
        svg_text(
            55, footer_y,
            f"{repository_count} REPOSITORIES SCANNED",
            11, MUTED,
            family="'Courier New', monospace",
        )
    )

    svg.append(
        svg_text(
            945, footer_y,
            "AUTOMATICALLY UPDATED",
            11, MUTED,
            family="'Courier New', monospace",
            anchor="end",
        )
    )

    svg.append("</svg>")

    return "\n".join(svg)


# --------------------------------------------------
# Main
# --------------------------------------------------

def main():
    print("Collecting GitHub repository statistics...")

    (
        repository_count,
        language_bytes,
        technology_repositories,
    ) = collect_statistics()

    print(f"Repositories scanned: {repository_count}")
    print(f"Programming languages found: {len(language_bytes)}")

    svg = generate_svg(
        repository_count,
        language_bytes,
        technology_repositories,
    )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(svg, encoding="utf-8")

    print(f"Generated {OUTPUT}")


if __name__ == "__main__":
    main()
