
import json
import math
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path


# =========================================================
# CONFIGURATION
# =========================================================

USERNAME = os.environ["GITHUB_USERNAME"]
TOKEN = os.environ["REPOSITORIES_TOKEN"]

PROFILE_REPO = USERNAME.lower()
API = "https://api.github.com"

HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "engineering-field-notes",
}

# Show meaningful programming languages rather than every
# format GitHub Linguist happens to identify.
CORE_LANGUAGES = {
    "C",
    "C++",
    "Dart",
    "Go",
    "Java",
    "JavaScript",
    "Kotlin",
    "Nim",
    "Python",
    "Rust",
    "Solidity",
    "Swift",
    "TypeScript",
}

LANGUAGE_LIMIT = 10
TECHNOLOGY_LIMIT = 24

# Retro technical-journal palette.
PAPER = "#F1EBDD"
PAPER_SHADE = "#E7E0CE"
INK = "#292A24"
MUTED = "#77766A"
FAINT = "#A6A08F"
RUST = "#B65F3D"
OLIVE = "#68745A"
GOLD = "#C49B55"
BLUE = "#647A83"
LINE = "#C9C1AE"
WHITE = "#FAF7EF"

LANGUAGE_PALETTE = [
    RUST,
    OLIVE,
    GOLD,
    BLUE,
    "#9A7168",
    "#858A73",
    "#A9824D",
    "#718B91",
    "#9B8A9B",
    "#74705F",
    "#BD8C72",
]


# =========================================================
# GITHUB API
# =========================================================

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

        batch = get_json(
            f"{API}/user/repos?{params}"
        )

        if not batch:
            break

        repositories.extend(batch)

        if len(batch) < 100:
            break

        page += 1

    eligible = [
        repo for repo in repositories
        if not repo["fork"]
        and not repo["archived"]
        and repo["name"].lower() != PROFILE_REPO
    ]

    return eligible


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
        print(
            f'Could not inspect {repo["name"]}: {error}'
        )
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


# =========================================================
# TECHNOLOGY DETECTION
# =========================================================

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
    # JavaScript / TypeScript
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

    if any(
        path.endswith((".js", ".jsx", ".mjs", ".cjs"))
        for path in files
    ):
        technologies.add("JavaScript")

    if "@supabase/supabase-js" in package_dependencies:
        technologies.add("Supabase")

    if any(
        dependency.startswith("firebase")
        or dependency == "@firebase/app"
        for dependency in package_dependencies
    ):
        technologies.add("Firebase")

    if "package.json" in file_names:
        technologies.add("Node.js")

    # -----------------------------------------------------
    # Dart / Flutter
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

    if any(
        path.endswith(".dart")
        for path in files
    ):
        technologies.add("Dart")

    # -----------------------------------------------------
    # C / C++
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
    # Other languages
    # -----------------------------------------------------

    if any(
        path.endswith(".sol")
        for path in files
    ):
        technologies.add("Solidity")

    if any(
        path.endswith(".nim")
        for path in files
    ):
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


# =========================================================
# COLLECT STATISTICS
# =========================================================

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
                f"{API}/repos/{owner}/{name}/languages"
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
            print(
                f"Could not scan {name}: {error}"
            )

    return language_totals, technology_counts, scanned


# =========================================================
# SVG HELPERS
# =========================================================

def text(
    x,
    y,
    value,
    size=14,
    color=INK,
    family="Courier New, monospace",
    weight="normal",
    spacing=0,
    anchor="start",
    italic=False,
):
    style = "italic" if italic else "normal"

    return (
        f'<text x="{x}" y="{y}" '
        f'fill="{color}" '
        f'font-family="{family}" '
        f'font-size="{size}" '
        f'font-weight="{weight}" '
        f'font-style="{style}" '
        f'letter-spacing="{spacing}" '
        f'text-anchor="{anchor}">'
        f'{escape(str(value))}</text>'
    )


def rule(
    x1,
    y1,
    x2,
    y2,
    color=LINE,
    stroke=1,
):
    return (
        f'<line x1="{x1}" y1="{y1}" '
        f'x2="{x2}" y2="{y2}" '
        f'stroke="{color}" stroke-width="{stroke}"/>'
    )


def rect(
    x,
    y,
    width,
    height,
    color,
    radius=0,
):
    return (
        f'<rect x="{x}" y="{y}" '
        f'width="{width}" height="{height}" '
        f'rx="{radius}" fill="{color}"/>'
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

    large_arc = (
        1 if end_angle - start_angle > 180 else 0
    )

    return (
        f'<path d="'
        f'M {x1:.3f} {y1:.3f} '
        f'A {outer_radius} {outer_radius} 0 '
        f'{large_arc} 1 {x2:.3f} {y2:.3f} '
        f'L {x3:.3f} {y3:.3f} '
        f'A {inner_radius} {inner_radius} 0 '
        f'{large_arc} 0 {x4:.3f} {y4:.3f} '
        f'Z" fill="{color}" '
        f'stroke="{PAPER}" stroke-width="2"/>'
    )


# =========================================================
# LANGUAGE PRESENTATION
# =========================================================

def prepare_languages(languages):
    core = Counter({
        name: amount
        for name, amount in languages.items()
        if name in CORE_LANGUAGES
    })

    items = core.most_common(LANGUAGE_LIMIT)

    # Nim is deliberately retained when detected, even if
    # its byte count would otherwise put it below the cutoff.
    if "Nim" in core and "Nim" not in {
        name for name, _ in items
    }:
        if len(items) >= LANGUAGE_LIMIT:
            items[-1] = ("Nim", core["Nim"])
        else:
            items.append(("Nim", core["Nim"]))

    items.sort(
        key=lambda item: item[1],
        reverse=True,
    )

    all_bytes = sum(languages.values())

    displayed_bytes = sum(
        amount for _, amount in items
    )

    other_bytes = max(
        all_bytes - displayed_bytes,
        0,
    )

    return items, other_bytes, len(core)


# =========================================================
# REPORT DESIGN
# =========================================================

def generate_svg(languages, technologies, scanned):
    width = 1100
    margin = 64

    language_items, other_bytes, core_language_count = (
        prepare_languages(languages)
    )

    total_bytes = sum(languages.values())

    technology_items = technologies.most_common(
        TECHNOLOGY_LIMIT
    )

    categories = [
        (
            "01 / SYSTEMS & LANGUAGES",
            {
                "C++", "C", "Python", "Go",
                "Rust", "Nim", "Solidity",
            },
        ),
        (
            "02 / PRODUCT ENGINEERING",
            {
                "Flutter", "Dart", "React",
                "Next.js", "TypeScript", "JavaScript",
                "Node.js",
            },
        ),
        (
            "03 / PLATFORMS & TOOLING",
            {
                "Docker", "Firebase", "Supabase",
                "CMake", "OpenCV", "SFML",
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
            grouped.append(
                (category_name, matches)
            )

    remaining = [
        item for item in technology_items
        if item[0] not in assigned
    ]

    if remaining:
        grouped.append(
            ("04 / OTHER SYSTEMS", remaining)
        )

    # Technology columns.
    column_count = min(
        max(len(grouped), 1),
        3,
    )

    columns = [
        [] for _ in range(column_count)
    ]

    for index, group in enumerate(grouped):
        columns[index % column_count].append(group)

    column_x = [64, 414, 764]
    column_width = 272

    column_heights = []

    for column in columns:
        used = 0

        for _, members in column:
            used += 43 + len(members) * 36 + 24

        column_heights.append(used)

    technology_height = max(
        column_heights,
        default=0,
    )

    # Fixed chart area leaves a dedicated line for Other.
    chart_top = 350
    chart_bottom = 680
    technology_start = 740
    technology_top = technology_start + 112

    footer_space = 90

    height = max(
        1120,
        technology_top + technology_height + footer_space,
    )

    parts = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">'
        ),
        rect(0, 0, width, height, PAPER),
    ]

    # -----------------------------------------------------
    # Subtle print-style details
    # -----------------------------------------------------

    parts += [
        rect(0, 0, width, 12, INK),
        rect(margin, 0, 5, height, RUST),
        text(
            1036, 30,
            "VOL. 01",
            9, MUTED,
            anchor="end",
            spacing=1.5,
        ),
    ]

    # -----------------------------------------------------
    # Masthead
    # -----------------------------------------------------

    parts += [
        text(
            margin, 57,
            "THE ENGINEERING NOTEBOOK",
            11, RUST,
            spacing=2.2,
            weight="bold",
        ),
        text(
            1036, 57,
            "A PERSONAL TECHNICAL INDEX",
            9, MUTED,
            anchor="end",
            spacing=1,
        ),
        rule(margin, 78, 1036, 78, INK, 1.5),
        text(
            margin, 163,
            "Engineering,",
            63,
            INK,
            "Georgia, serif",
            weight="bold",
        ),
        text(
            margin, 226,
            "in practice.",
            63,
            RUST,
            "Georgia, serif",
            weight="bold",
            italic=True,
        ),
        text(
            1036, 160,
            "A FIELD RECORD",
            10, OLIVE,
            anchor="end",
            spacing=1.5,
        ),
        text(
            1036, 185,
            "OF CODE, SYSTEMS",
            9, MUTED,
            anchor="end",
            spacing=1,
        ),
        text(
            1036, 202,
            "AND THINGS BUILT",
            9, MUTED,
            anchor="end",
            spacing=1,
        ),
        rule(margin, 260, 1036, 260),
    ]

    # -----------------------------------------------------
    # Overview figures
    # -----------------------------------------------------

    metric_y = 293

    metrics = [
        (
            f"{scanned:02d}",
            "REPOSITORIES",
        ),
        (
            f"{core_language_count:02d}",
            "CORE LANGUAGES",
        ),
        (
            f"{len(technologies):02d}",
            "TECHNOLOGIES",
        ),
    ]

    metric_positions = [margin, 414, 764]

    for index, (value, label) in enumerate(metrics):
        x = metric_positions[index]

        parts += [
            text(
                x, metric_y,
                value,
                26,
                RUST if index == 0 else INK,
                "Georgia, serif",
                weight="bold",
            ),
            text(
                x + 52, metric_y - 2,
                label,
                9, MUTED,
                spacing=1,
            ),
        ]

    parts.append(
        rule(margin, 315, 1036, 315)
    )

    # -----------------------------------------------------
    # Language composition
    # -----------------------------------------------------

    parts += [
        text(
            margin, 352,
            "01",
            12, RUST,
            weight="bold",
        ),
        text(
            94, 352,
            "THE LANGUAGE MIX",
            11, INK,
            spacing=1.5,
            weight="bold",
        ),
        text(
            1036, 352,
            "BY CODE VOLUME",
            9, MUTED,
            anchor="end",
            spacing=1,
        ),
        text(
            margin, 385,
            "What the repositories are written in.",
            20, INK,
            "Georgia, serif",
        ),
    ]

    if total_bytes and language_items:
        cx = 220
        cy = 520
        outer_radius = 112
        inner_radius = 72

        display_items = list(language_items)

        if other_bytes:
            display_items.append(
                ("Other", other_bytes)
            )

        angle = -90

        for index, (name, amount) in enumerate(
            display_items
        ):
            sweep = amount / total_bytes * 360

            color = (
                FAINT
                if name == "Other"
                else LANGUAGE_PALETTE[
                    index % len(LANGUAGE_PALETTE)
                ]
            )

            parts.append(
                donut_segment(
                    cx,
                    cy,
                    outer_radius,
                    inner_radius,
                    angle,
                    angle + sweep,
                    color,
                )
            )

            angle += sweep

        parts += [
            text(
                cx, cy - 5,
                f"{core_language_count:02d}",
                37, INK,
                "Georgia, serif",
                weight="bold",
                anchor="middle",
            ),
            text(
                cx, cy + 19,
                "LANGUAGES",
                9, MUTED,
                anchor="middle",
                spacing=1,
            ),
        ]

        # Two-column legend.
        legend_x = [430, 735]

        for index, (name, amount) in enumerate(
            language_items
        ):
            column = index // 5
            row = index % 5

            x = legend_x[column]
            y = 425 + row * 43

            percentage = (
                amount / total_bytes * 100
            )

            color = LANGUAGE_PALETTE[
                index % len(LANGUAGE_PALETTE)
            ]

            parts += [
                rect(
                    x, y - 12,
                    9, 9,
                    color,
                ),
                text(
                    x + 20, y - 3,
                    name,
                    13, INK,
                    weight="bold",
                ),
                text(
                    x + 20, y + 15,
                    f"{percentage:.1f}%",
                    10, MUTED,
                ),
            ]

        # Other gets its own full-width row below the
        # chart and all legend entries.
        if other_bytes:
            other_percentage = (
                other_bytes / total_bytes * 100
            )

            parts += [
                rule(
                    margin, chart_bottom - 4,
                    1036, chart_bottom - 4,
                    LINE,
                ),
                rect(
                    margin, chart_bottom + 15,
                    9, 9,
                    FAINT,
                ),
                text(
                    margin + 20,
                    chart_bottom + 24,
                    "Other / supporting formats",
                    11, INK,
                    weight="bold",
                ),
                text(
                    1036,
                    chart_bottom + 24,
                    (
                        f"{other_percentage:.1f}%"
                        " of total code volume"
                    ),
                    10, MUTED,
                    anchor="end",
                ),
            ]

    else:
        parts.append(
            text(
                margin, 480,
                "No language data available.",
                13, MUTED,
            )
        )

    parts += [
        text(
            margin, 715,
            "Language proportions are based on GitHub Linguist byte counts.",
            9, MUTED,
            italic=True,
        ),
        rule(
            margin, technology_start,
            1036, technology_start,
            INK, 1.5,
        ),
    ]

    # -----------------------------------------------------
    # Technology index
    # -----------------------------------------------------

    parts += [
        text(
            margin, technology_start + 38,
            "02",
            12, RUST,
            weight="bold",
        ),
        text(
            94, technology_start + 38,
            "THE WORKING TOOLKIT",
            11, INK,
            spacing=1.5,
            weight="bold",
        ),
        text(
            margin, technology_start + 76,
            "Tools used across projects.",
            20, INK,
            "Georgia, serif",
        ),
        text(
            1036, technology_start + 76,
            "PROJECT FREQUENCY",
            9, MUTED,
            anchor="end",
            spacing=1,
        ),
    ]

    for column_index, column in enumerate(columns):
        x = column_x[column_index]
        y = technology_top

        for category_name, members in column:
            parts += [
                text(
                    x, y,
                    category_name,
                    9, OLIVE,
                    spacing=0.8,
                    weight="bold",
                ),
                rule(
                    x, y + 15,
                    x + column_width, y + 15,
                    LINE,
                ),
            ]

            y += 44

            for name, count in members:
                percentage = (
                    count / scanned * 100
                    if scanned else 0
                )

                parts += [
                    text(
                        x, y,
                        name,
                        12, INK,
                        weight="bold",
                    ),
                    text(
                        x + column_width,
                        y,
                        f"{count:02d} / {scanned:02d}",
                        10, MUTED,
                        anchor="end",
                    ),
                    rect(
                        x, y + 10,
                        column_width, 3,
                        PAPER_SHADE,
                    ),
                    rect(
                        x, y + 10,
                        column_width * percentage / 100,
                        3,
                        RUST,
                    ),
                ]

                y += 36

            y += 24

    # -----------------------------------------------------
    # Footer
    # -----------------------------------------------------

    timestamp = datetime.now(
        timezone.utc
    ).strftime(
        "%d %b %Y  /  %H:%M UTC"
    ).upper()

    footer_y = height - 48

    parts += [
        rule(
            margin, footer_y - 24,
            1036, footer_y - 24,
            INK, 1.5,
        ),
        text(
            margin, footer_y,
            "AN AGGREGATE INDEX OF PUBLIC & PRIVATE REPOSITORIES",
            9, MUTED,
            spacing=0.7,
        ),
        text(
            1036, footer_y,
            timestamp,
            9, RUST,
            anchor="end",
            spacing=0.7,
        ),
        "</svg>",
    ]

    return "\n".join(parts)


# =========================================================
# MAIN
# =========================================================

def main():
    print("Starting engineering field notes...")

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

    print()
    print("Analysis complete.")
    print(f"Repositories scanned: {scanned}")
    print(f"Languages detected: {len(languages)}")
    print(f"Technologies detected: {len(technologies)}")
    print(f"Generated: {output}")


if __name__ == "__main__":
    main()
