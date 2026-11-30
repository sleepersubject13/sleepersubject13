
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

USERNAME = os.environ["GITHUB_USERNAME"]
TOKEN = os.environ["REPOSITORIES_TOKEN"]

PROFILE_REPO = USERNAME.lower()

API = "https://api.github.com"

HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "engineering-footprint-generator",
}

LANGUAGE_LIMIT = 8
TECHNOLOGY_LIMIT = 18

BACKGROUND = "#171916"
PAPER = "#E9E5D9"
MUTED = "#A5A597"
FAINT = "#65695F"
ACCENT = "#D87850"
SAGE = "#A4AD8D"
LINE = "#42463E"

LANGUAGE_PALETTE = [
    "#D87850",
    "#A4AD8D",
    "#D4B77A",
    "#899BB0",
    "#C2A4A0",
    "#B7B6A7",
    "#788B77",
    "#C28D61",
    "#777D92",
]


# ---------------------------------------------------------
# GITHUB API
# ---------------------------------------------------------

def get_json(url):
    request = urllib.request.Request(
        url,
        headers=HEADERS,
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def get_text(url):
    headers = {
        **HEADERS,
        "Accept": "application/vnd.github.raw+json",
    }

    request = urllib.request.Request(
        url,
        headers=headers,
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode(
            "utf-8",
            errors="replace",
        )


def get_repositories():
    repositories = []
    page = 1

    while True:
        params = urllib.parse.urlencode({
            "visibility": "all",
            "affiliation": "owner",
            "per_page": 100,
            "page": page,
        })

        url = f"{API}/user/repos?{params}"

        batch = get_json(url)

        if not batch:
            break

        repositories.extend(batch)

        if len(batch) < 100:
            break

        page += 1

    return [
        repo for repo in repositories
        if not repo["fork"]
        and not repo["archived"]
        and repo["name"].lower() != PROFILE_REPO
    ]


def get_repository_files(repo):
    owner = repo["owner"]["login"]

    branch = urllib.parse.quote(
        repo["default_branch"],
        safe="",
    )

    url = (
        f'{API}/repos/{owner}/{repo["name"]}'
        f'/git/trees/{branch}?recursive=1'
    )

    try:
        result = get_json(url)

        if result.get("truncated"):
            print(
                f'Warning: file listing was truncated for '
                f'{repo["name"]}'
            )

        return {
            item["path"]
            for item in result.get("tree", [])
            if item["type"] == "blob"
        }

    except (
        urllib.error.HTTPError,
        urllib.error.URLError,
    ) as error:
        print(f'Could not inspect {repo["name"]}: {error}')
        return set()


def read_manifest(repo, path):
    owner = repo["owner"]["login"]

    encoded_path = urllib.parse.quote(
        path,
        safe="/",
    )

    params = urllib.parse.urlencode({
        "ref": repo["default_branch"],
    })

    url = (
        f'{API}/repos/{owner}/{repo["name"]}'
        f'/contents/{encoded_path}?{params}'
    )

    try:
        return get_text(url)

    except (
        urllib.error.HTTPError,
        urllib.error.URLError,
    ) as error:
        print(
            f'Could not read {path} in '
            f'{repo["name"]}: {error}'
        )
        return ""


# ---------------------------------------------------------
# TECHNOLOGY DETECTION
# ---------------------------------------------------------

def detect_technologies(repo, files):
    technologies = set()

    file_names = {
        path.rsplit("/", 1)[-1]
        for path in files
    }

    relevant_names = {
        "package.json",
        "pubspec.yaml",
        "CMakeLists.txt",
        "Cargo.toml",
        "pyproject.toml",
        "requirements.txt",
        "go.mod",
        "firebase.json",
        "Dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
    }

    manifests = {}

    for path in files:
        name = path.rsplit("/", 1)[-1]

        if (
            name in relevant_names
            or path.endswith("supabase/config.toml")
        ):
            manifests[path] = read_manifest(repo, path)

    # -----------------------------------------------------
    # JavaScript / TypeScript ecosystem
    # -----------------------------------------------------

    package_dependencies = set()

    for path, content in manifests.items():
        if path.endswith("package.json"):
            try:
                package = json.loads(content)

                for section in (
                    "dependencies",
                    "devDependencies",
                    "peerDependencies",
                    "optionalDependencies",
                ):
                    package_dependencies.update(
                        package.get(section, {}).keys()
                    )

            except (
                json.JSONDecodeError,
                AttributeError,
            ):
                print(f"Could not parse {path}")

    if "next" in package_dependencies:
        technologies.add("Next.js")

    if "react" in package_dependencies:
        technologies.add("React")

    if (
        "typescript" in package_dependencies
        or any(
            path.endswith((".ts", ".tsx"))
            for path in files
        )
    ):
        technologies.add("TypeScript")

    if "@supabase/supabase-js" in package_dependencies:
        technologies.add("Supabase")

    if any(
        dependency.startswith("firebase")
        or dependency == "@firebase/app"
        for dependency in package_dependencies
    ):
        technologies.add("Firebase")

    # -----------------------------------------------------
    # Dart / Flutter ecosystem
    # -----------------------------------------------------

    for path, content in manifests.items():
        if path.endswith("pubspec.yaml"):

            if re.search(
                r"^\s*flutter\s*:\s*\n\s+sdk\s*:\s*flutter",
                content,
                re.MULTILINE,
            ):
                technologies.add("Flutter")

            if re.search(
                r"^\s*supabase_flutter\s*:",
                content,
                re.MULTILINE,
            ):
                technologies.add("Supabase")

            if re.search(
                r"^\s*(firebase_core|firebase_auth|"
                r"cloud_firestore|firebase_messaging)\s*:",
                content,
                re.MULTILINE,
            ):
                technologies.add("Firebase")

    if any(path.endswith(".dart") for path in files):
        technologies.add("Dart")

    # -----------------------------------------------------
    # C / C++ ecosystem
    # -----------------------------------------------------

    if "CMakeLists.txt" in file_names:
        technologies.add("CMake")

    if any(
        path.endswith((
            ".cpp", ".cc", ".cxx",
            ".hpp", ".hh", ".hxx",
        ))
        for path in files
    ):
        technologies.add("C++")

    if any(
        path.endswith(".c")
        for path in files
    ):
        technologies.add("C")

    cmake_content = "\n".join(
        content.lower()
        for path, content in manifests.items()
        if path.endswith("CMakeLists.txt")
    )

    if "opencv" in cmake_content:
        technologies.add("OpenCV")

    if "sfml" in cmake_content:
        technologies.add("SFML")

    # -----------------------------------------------------
    # Other programming languages
    # -----------------------------------------------------

    if any(path.endswith(".sol") for path in files):
        technologies.add("Solidity")

    if any(path.endswith(".nim") for path in files):
        technologies.add("Nim")

    if "go.mod" in file_names:
        technologies.add("Go")

    if "Cargo.toml" in file_names:
        technologies.add("Rust")

    if (
        "pyproject.toml" in file_names
        or "requirements.txt" in file_names
        or any(path.endswith(".py") for path in files)
    ):
        technologies.add("Python")

    # -----------------------------------------------------
    # Infrastructure
    # -----------------------------------------------------

    if (
        "Dockerfile" in file_names
        or any(
            name in file_names
            for name in (
                "docker-compose.yml",
                "docker-compose.yaml",
            )
        )
    ):
        technologies.add("Docker")

    if any(
        path.endswith("supabase/config.toml")
        for path in manifests
    ):
        technologies.add("Supabase")

    return technologies


# ---------------------------------------------------------
# COLLECT STATISTICS
# ---------------------------------------------------------

def collect_statistics():
    repositories = get_repositories()

    language_totals = Counter()
    technology_counts = Counter()

    scanned = 0

    print(
        f"Found {len(repositories)} eligible repositories."
    )

    for repo in repositories:
        name = repo["name"]
        owner = repo["owner"]["login"]

        print(f"Scanning {name}...")

        try:
            languages = get_json(
                f'{API}/repos/{owner}/{name}/languages'
            )

            language_totals.update(languages)

            files = get_repository_files(repo)

            technologies = detect_technologies(
                repo,
                files,
            )

            technology_counts.update(technologies)

            scanned += 1

        except (
            urllib.error.HTTPError,
            urllib.error.URLError,
        ) as error:
            print(f"Could not scan {name}: {error}")

    return language_totals, technology_counts, scanned


# ---------------------------------------------------------
# SVG DRAWING HELPERS
# ---------------------------------------------------------

def text(
    x,
    y,
    value,
    size=14,
    color=PAPER,
    family="monospace",
    weight="normal",
    spacing=0,
    anchor="start",
):
    return (
        f'<text x="{x}" y="{y}" '
        f'fill="{color}" '
        f'font-family="{family}" '
        f'font-size="{size}" '
        f'font-weight="{weight}" '
        f'letter-spacing="{spacing}" '
        f'text-anchor="{anchor}">'
        f'{escape(str(value))}</text>'
    )


def rule(x1, y1, x2, y2, color=LINE, stroke=1):
    return (
        f'<line x1="{x1}" y1="{y1}" '
        f'x2="{x2}" y2="{y2}" '
        f'stroke="{color}" stroke-width="{stroke}"/>'
    )


def rect(x, y, width, height, color):
    return (
        f'<rect x="{x}" y="{y}" '
        f'width="{width}" height="{height}" '
        f'fill="{color}"/>'
    )


def donut_segment(
    cx,
    cy,
    outer_radius,
    inner_radius,
    start_angle,
    end_angle,
    color,
):
    import math

    start = math.radians(start_angle)
    end = math.radians(end_angle)

    x1 = cx + outer_radius * math.cos(start)
    y1 = cy + outer_radius * math.sin(start)

    x2 = cx + outer_radius * math.cos(end)
    y2 = cy + outer_radius * math.sin(end)

    x3 = cx + inner_radius * math.cos(end)
    y3 = cy + inner_radius * math.sin(end)

    x4 = cx + inner_radius * math.cos(start)
    y4 = cy + inner_radius * math.sin(start)

    large_arc = 1 if end_angle - start_angle > 180 else 0

    return (
        f'<path d="'
        f'M {x1:.3f} {y1:.3f} '
        f'A {outer_radius} {outer_radius} 0 '
        f'{large_arc} 1 {x2:.3f} {y2:.3f} '
        f'L {x3:.3f} {y3:.3f} '
        f'A {inner_radius} {inner_radius} 0 '
        f'{large_arc} 0 {x4:.3f} {y4:.3f} '
        f'Z" fill="{color}"/>'
    )


# ---------------------------------------------------------
# REPORT DESIGN
# ---------------------------------------------------------

def generate_svg(languages, technologies, scanned):
    width = 1000

    language_items = languages.most_common(
        LANGUAGE_LIMIT
    )

    technology_items = technologies.most_common(
        TECHNOLOGY_LIMIT
    )

    total_bytes = sum(languages.values())
    total_languages = len(languages)

    categories = [
        (
            "01 / SYSTEMS & LANGUAGES",
            {
                "C++", "C", "Python", "Go",
                "Rust", "Nim", "Solidity",
            },
        ),
        (
            "02 / APPLICATION ENGINEERING",
            {
                "Flutter", "Dart", "React",
                "Next.js", "TypeScript",
            },
        ),
        (
            "03 / INFRASTRUCTURE & TOOLS",
            {
                "Docker", "Firebase", "Supabase",
                "AWS", "CMake", "OpenCV", "SFML",
            },
        ),
    ]

    grouped = []
    assigned = set()

    for category_name, members in categories:
        matches = [
            (name, count)
            for name, count in technology_items
            if name in members
        ]

        assigned.update(
            name for name, _ in matches
        )

        if matches:
            grouped.append((category_name, matches))

    remaining = [
        item
        for item in technology_items
        if item[0] not in assigned
    ]

    if remaining:
        grouped.append(
            ("04 / OTHER TOOLS", remaining)
        )

    column_count = min(
        max(len(grouped), 1),
        3,
    )

    columns = [
        [] for _ in range(column_count)
    ]

    for index, group in enumerate(grouped):
        columns[index % column_count].append(group)

    column_x = [54, 378, 702]
    column_width = 244

    column_heights = []

    for column in columns:
        height_used = 0

        for _, members in column:
            height_used += (
                44 + len(members) * 32 + 22
            )

        column_heights.append(height_used)

    technology_section_height = max(
        column_heights,
        default=0,
    )

    language_rows = (
        len(language_items) + 1
    ) // 2

    language_section_bottom = max(
        520,
        375 + language_rows * 35 + 20,
    )

    technology_start = language_section_bottom

    height = max(
        760,
        technology_start
        + 130
        + technology_section_height
        + 70,
    )

    parts = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">'
        ),
        (
            f'<rect width="{width}" '
            f'height="{height}" fill="{BACKGROUND}"/>'
        ),
    ]

    # -----------------------------------------------------
    # HEADER
    # -----------------------------------------------------

    parts += [
        text(
            54, 44,
            "JKM / ENGINEERING NOTEBOOK",
            11, ACCENT, spacing=2,
        ),
        text(
            946, 44,
            "REPOSITORY INTELLIGENCE",
            10, MUTED, anchor="end", spacing=1,
        ),
        rule(54, 66, 946, 66),
        text(
            54, 145,
            "A record of",
            49, PAPER, "serif",
        ),
        text(
            54, 199,
            "things built.",
            49, PAPER, "serif",
        ),
        text(
            56, 235,
            "LANGUAGES, SYSTEMS & TOOLS ACROSS MY REPOSITORIES",
            10, MUTED, spacing=1.2,
        ),
        text(
            946, 144,
            "01", 54, ACCENT, "serif",
            anchor="end",
        ),
        text(
            946, 169,
            "FIELD REPORT",
            10, MUTED, anchor="end", spacing=1,
        ),
        text(
            946, 188,
            "AUTOMATED INDEX",
            9, FAINT, anchor="end", spacing=1,
        ),
        rule(54, 265, 946, 265),
    ]

    # -----------------------------------------------------
    # LANGUAGE COMPOSITION
    # -----------------------------------------------------

    parts += [
        text(
            54, 300,
            "01 / LANGUAGE COMPOSITION",
            11, ACCENT, spacing=1.5,
        ),
        text(
            54, 328,
            "What the code is written in",
            20, PAPER, "serif",
        ),
        text(
            946, 328,
            f"{total_languages:02d} LANGUAGES DETECTED",
            9, MUTED, anchor="end",
        ),
    ]

    if total_bytes:
        display_items = list(language_items)

        displayed_bytes = sum(
            amount for _, amount in display_items
        )

        other_bytes = total_bytes - displayed_bytes

        if other_bytes > 0:
            display_items.append(
                ("Other", other_bytes)
            )

        # Draw the doughnut chart.
        cx = 165
        cy = 422

        outer_radius = 83
        inner_radius = 52

        angle = -90

        for index, (name, amount) in enumerate(
            display_items
        ):
            sweep = (
                amount / total_bytes
            ) * 360

            color = (
                FAINT
                if name == "Other"
                else LANGUAGE_PALETTE[
                    index % len(LANGUAGE_PALETTE)
                ]
            )

            # Slightly shorten a full-circle segment
            # so the SVG arc remains valid.
            end_angle = angle + sweep

            if sweep >= 360:
                end_angle = angle + 359.999

            parts.append(
                donut_segment(
                    cx,
                    cy,
                    outer_radius,
                    inner_radius,
                    angle,
                    end_angle,
                    color,
                )
            )

            angle += sweep

        parts += [
            text(
                cx, cy - 4,
                f"{total_languages:02d}",
                27, PAPER, "serif",
                anchor="middle",
            ),
            text(
                cx, cy + 17,
                "LANGUAGES",
                8, MUTED,
                anchor="middle",
                spacing=1,
            ),
        ]

        # Two-column language legend.
        for index, (name, amount) in enumerate(
            language_items
        ):
            column = index // 4
            row = index % 4

            x = 340 + column * 285
            y = 378 + row * 39

            percentage = (
                amount / total_bytes * 100
            )

            color = LANGUAGE_PALETTE[
                index % len(LANGUAGE_PALETTE)
            ]

            parts += [
                rect(
                    x, y - 10,
                    7, 7,
                    color,
                ),
                text(
                    x + 17, y - 3,
                    name,
                    12, PAPER,
                ),
                text(
                    x + 17, y + 15,
                    f"{percentage:.1f}%",
                    10, MUTED,
                ),
            ]

        if other_bytes > 0:
            percentage = (
                other_bytes / total_bytes * 100
            )

            parts += [
                rect(
                    340, 378 + 4 * 39 - 10,
                    7, 7,
                    FAINT,
                ),
                text(
                    357, 378 + 4 * 39 - 3,
                    "Other",
                    12, PAPER,
                ),
                text(
                    357, 378 + 4 * 39 + 15,
                    f"{percentage:.1f}%",
                    10, MUTED,
                ),
            ]

    else:
        parts.append(
            text(
                54, 390,
                "No language data available.",
                12, MUTED,
            )
        )

    # -----------------------------------------------------
    # TECHNOLOGY SECTION
    # -----------------------------------------------------

    parts += [
        rule(
            54, technology_start,
            946, technology_start,
        ),
        text(
            54, technology_start + 34,
            "02 / THE TOOLKIT",
            11, ACCENT, spacing=1.5,
        ),
        text(
            54, technology_start + 63,
            "Technologies across projects",
            20, PAPER, "serif",
        ),
        text(
            946, technology_start + 63,
            f"{scanned:02d} REPOSITORIES SCANNED",
            10, MUTED, anchor="end",
        ),
    ]

    technology_top = technology_start + 104

    for column_index, column in enumerate(columns):
        x = column_x[column_index]
        y = technology_top

        for category_name, members in column:
            parts += [
                text(
                    x, y,
                    category_name,
                    9, SAGE, spacing=0.8,
                ),
                rule(
                    x, y + 14,
                    x + column_width, y + 14,
                ),
            ]

            y += 43

            for name, count in members:
                percentage = (
                    count / scanned * 100
                    if scanned else 0
                )

                parts += [
                    text(
                        x, y,
                        name,
                        12, PAPER,
                    ),
                    text(
                        x + column_width,
                        y,
                        f"{count:02d}/{scanned:02d}",
                        10, MUTED,
                        anchor="end",
                    ),
                    rect(
                        x, y + 9,
                        column_width, 2,
                        LINE,
                    ),
                    rect(
                        x, y + 9,
                        column_width * percentage / 100,
                        2,
                        ACCENT,
                    ),
                ]

                y += 32

            y += 22

    # -----------------------------------------------------
    # FOOTER
    # -----------------------------------------------------

    timestamp = datetime.now(
        timezone.utc
    ).strftime(
        "%d %b %Y / %H:%M UTC"
    ).upper()

    footer_y = height - 42

    parts += [
        rule(
            54, footer_y - 20,
            946, footer_y - 20,
        ),
        text(
            54, footer_y,
            "MEASURED FROM PUBLIC & PRIVATE REPOSITORIES",
            9, MUTED, spacing=1,
        ),
        text(
            946, footer_y,
            timestamp,
            9, ACCENT,
            anchor="end",
            spacing=1,
        ),
        "</svg>",
    ]

    return "\n".join(parts)


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

def main():
    print("Starting repository analysis...")

    languages, technologies, scanned = (
        collect_statistics()
    )

    svg = generate_svg(
        languages,
        technologies,
        scanned,
    )

    output = Path("assets/tech-stack.svg")

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    output.write_text(
        svg,
        encoding="utf-8",
    )

    print(f"Scanned {scanned} repositories.")
    print(
        f"Found {len(languages)} programming languages."
    )
    print(
        f"Detected {len(technologies)} technologies."
    )
    print(f"Generated {output}")


if __name__ == "__main__":
    main()
