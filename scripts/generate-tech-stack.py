#!/usr/bin/env python3
"""Generate a 1989 handheld cartridge manual technology statistics SVG."""

from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request
from xml.sax.saxutils import escape as xml_escape

GITHUB_API_BASE = "https://api.github.com"
DEFAULT_OUTPUT_PATH = Path("assets/tech-stack.svg")
REQUEST_TIMEOUT_SECONDS = 20
MAX_DISPLAYED_LANGUAGES = 7
MAX_MANIFESTS_PER_TYPE = 5
MAX_SWIFT_INSPECTION_FILES = 6

SVG_WIDTH = 1000
MARGIN_X = 52
RIGHT_X = SVG_WIDTH - MARGIN_X
CONTENT_WIDTH = SVG_WIDTH - (2 * MARGIN_X)

LCD_WIDTH = 332
LCD_HEIGHT = 320
LCD_SCREEN_X = MARGIN_X + 42
LCD_SCREEN_SIZE = 270
PIE_RADIUS = 108.0
PIE_CX = float(LCD_SCREEN_X + LCD_SCREEN_SIZE / 2.0)

LEGEND_X = 412
LEGEND_SLOT_X = LEGEND_X
LEGEND_SWATCH_X = LEGEND_X + 52
LEGEND_NAME_X = LEGEND_X + 74
LEGEND_VOLUME_X = 824
LEGEND_ROW_HEIGHT = 40

# 1989 Cartridge Manual & DMG Dot-Matrix LCD Palette
COLOR_PAPER = "#EAE5CE"
COLOR_INK = "#222C22"
COLOR_TEXT_MUTED = "#525A48"
COLOR_FRAME_INNER = "#8C876E"
COLOR_RULE_SUBTLE = "#C8C2AA"
COLOR_RULE_DIVIDER = "#B6B096"
COLOR_BEZEL = "#474C46"
COLOR_BEZEL_TEXT = "#D5D8CC"
COLOR_LED_RED = "#C44D3B"
COLOR_LCD_SCREEN = "#C5CFA1"
COLOR_LCD_TICK = "#475436"
COLOR_MODULE_BG = "#DFDAC1"
COLOR_OTHER = "#928B77"

SLICE_PALETTE = (
    "#9E4735",  # Cartridge terracotta
    "#3B5D6B",  # Deep slate blue
    "#334B35",  # DMG forest ink
    "#AD8330",  # Vintage ochre
    "#4E7875",  # Muted teal
    "#6F576A",  # Dusty plum
    "#7D644B",  # Warm umber
)

FONT_MONO = "'Courier New', Courier, monospace"
FONT_SANS = "Arial, Helvetica, sans-serif"

# Explicit allowlist of actual programming languages (excludes markup, styles,
# configuration, documentation, build files, and notebooks).
PROGRAMMING_LANGUAGES = frozenset(
    {
        "Ada",
        "Assembly",
        "Bash",
        "C",
        "C#",
        "C++",
        "Cairo",
        "Clojure",
        "COBOL",
        "CoffeeScript",
        "Common Lisp",
        "Crystal",
        "Cuda",
        "D",
        "Dart",
        "Elixir",
        "Elm",
        "Emacs Lisp",
        "Erlang",
        "F#",
        "Fortran",
        "GDScript",
        "Go",
        "Groovy",
        "Haskell",
        "Haxe",
        "Java",
        "JavaScript",
        "Julia",
        "Kotlin",
        "Lua",
        "Mojo",
        "Move",
        "Nim",
        "Objective-C",
        "Objective-C++",
        "OCaml",
        "Pascal",
        "Perl",
        "PHP",
        "PowerShell",
        "PureScript",
        "Python",
        "R",
        "Racket",
        "Reason",
        "ReScript",
        "Ruby",
        "Rust",
        "Scala",
        "Scheme",
        "Shell",
        "Solidity",
        "Swift",
        "Tcl",
        "TypeScript",
        "V",
        "Vala",
        "Vim Script",
        "Visual Basic .NET",
        "Vyper",
        "WebAssembly",
        "Zig",
    }
)

IGNORED_PATH_PARTS = frozenset(
    {
        ".dart_tool",
        ".git",
        ".next",
        ".venv",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "Pods",
        "target",
        "vendor",
        "venv",
    }
)

FLUTTER_BOILERPLATE_PREFIXES = (
    "ios/runner/",
    "macos/runner/",
    "android/app/src/main/",
)

CATEGORY_ORDER: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Systems", ("C++", "C", "Python", "Nim", "Go", "Rust", "Solidity", "CMake")),
    ("Web", ("TypeScript", "JavaScript", "React", "Next.js")),
    (
        "Mobile",
        (
            "Flutter",
            "Dart",
            "React Native",
            "Swift",
            "SwiftUI",
            "UIKit",
            "Kotlin",
            "Jetpack Compose",
        ),
    ),
    ("Backend & data", ("Supabase", "Firebase", "PostgreSQL")),
    ("Infrastructure", ("Docker",)),
)

CPP_EXTENSIONS = (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx")
NIM_EXTENSIONS = (".nim", ".nims", ".nimble")
TS_EXTENSIONS = (".ts", ".tsx")
JS_EXTENSIONS = (".js", ".jsx", ".mjs", ".cjs")
DOCKER_COMPOSE_FILENAMES = frozenset(
    {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
)
GRADLE_FILENAMES = frozenset({"build.gradle", "build.gradle.kts", "libs.versions.toml"})

POSTGRES_PACKAGES = frozenset(
    {
        "pg",
        "postgres",
        "pg-promise",
        "@neondatabase/serverless",
        "psycopg2",
        "psycopg2-binary",
        "psycopg",
        "asyncpg",
        "pg8000",
    }
)


class GitHubAPIError(RuntimeError):
    """Raised when a GitHub API call fails."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"GitHub API error ({status}): {message}")
        self.status = status
        self.message = message


@dataclass(frozen=True)
class LanguageSlice:
    """Single language entry prepared for pie chart and cartridge ledger rendering."""

    name: str
    bytes_count: int
    percentage: float
    color: str


@dataclass(frozen=True)
class TechItem:
    """Detected technology and the count of repositories where it appears."""

    name: str
    repo_count: int


@dataclass(frozen=True)
class TechCategory:
    """Detected technologies grouped under a cartridge module category."""

    name: str
    items: tuple[TechItem, ...]


@dataclass(frozen=True)
class CollectedStats:
    """Aggregated GitHub statistics across scanned repositories."""

    repositories_scanned: int
    language_bytes: dict[str, int]
    categories: tuple[TechCategory, ...]
    nim_files_detected: bool


def escape_svg_text(value: object) -> str:
    """Escape text for safe inclusion inside SVG attributes and text nodes."""
    return xml_escape(str(value), {'"': "&quot;", "'": "&apos;"})


def format_bytes(num_bytes: int) -> str:
    """Format byte counts concisely for the ROM size column."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024.0:.1f} KB"
    if num_bytes < 1024 * 1024 * 1024:
        return f"{num_bytes / (1024.0 * 1024.0):.1f} MB"
    return f"{num_bytes / (1024.0 * 1024.0 * 1024.0):.2f} GB"


def format_percentage(percentage: float, bytes_count: int) -> str:
    """Avoid displaying 0.0% for languages that have non-zero bytes."""
    if bytes_count > 0 and percentage < 0.05:
        return "<0.1%"
    return f"{percentage:.1f}%"


def _parse_next_link(link_header: str | None) -> str | None:
    if not link_header:
        return None
    for part in link_header.split(","):
        segments = [seg.strip() for seg in part.split(";")]
        if len(segments) >= 2 and 'rel="next"' in segments[1:]:
            url_part = segments[0]
            if url_part.startswith("<") and url_part.endswith(">"):
                return url_part[1:-1]
    return None


def _get_json_once(url: str, token: str, timeout: int = REQUEST_TIMEOUT_SECONDS) -> tuple[Any, dict[str, str]]:
    """Perform an authenticated GET request and return parsed JSON plus lowercased headers."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "retro-tech-stack-svg-generator",
    }
    request = urllib.request.Request(url, headers=headers, method="GET")

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw_body = response.read().decode("utf-8")
            resp_headers = {k.lower(): v for k, v in response.headers.items()}
            data = json.loads(raw_body) if raw_body else None
            remaining = resp_headers.get("x-ratelimit-remaining")
            if remaining is not None and remaining.isdigit() and int(remaining) <= 5:
                print(f"Warning: GitHub API rate limit low ({remaining} remaining).", file=sys.stderr)
            return data, resp_headers
    except urllib.error.HTTPError as exc:
        resp_headers = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
        body_text = ""
        try:
            body_text = exc.read().decode("utf-8", errors="replace")
        except Exception:
            body_text = ""

        detail = exc.reason or "HTTP error"
        if body_text:
            try:
                parsed_err = json.loads(body_text)
                if isinstance(parsed_err, dict) and parsed_err.get("message"):
                    detail = str(parsed_err["message"])
            except json.JSONDecodeError:
                detail = body_text.strip()[:200] or detail

        if exc.code in (403, 429) and (
            resp_headers.get("x-ratelimit-remaining") == "0" or "rate limit" in detail.lower()
        ):
            reset_raw = resp_headers.get("x-ratelimit-reset")
            if reset_raw and reset_raw.isdigit():
                wait_s = max(0, int(reset_raw) - int(time.time()))
                detail = f"{detail} (rate limit resets in ~{wait_s}s)"
        raise GitHubAPIError(exc.code, detail) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error contacting GitHub API: {exc.reason}") from exc
    except TimeoutError as exc:
        raise RuntimeError(f"Timed out contacting GitHub API after {timeout}s") from exc


def get_json(
    url: str,
    token: str,
    timeout: int = REQUEST_TIMEOUT_SECONDS,
) -> tuple[Any, dict[str, str]]:
    """Perform an authenticated GET request with bounded exponential backoff."""
    max_attempts = 5
    retryable_statuses = {500, 502, 503, 504}

    for attempt in range(1, max_attempts + 1):
        try:
            return _get_json_once(url, token, timeout)
        except GitHubAPIError as exc:
            if exc.status not in retryable_statuses or attempt == max_attempts:
                raise

            delay = 2 ** attempt
            print(
                f"Warning: GitHub API returned HTTP {exc.status}. "
                f"Retrying in {delay}s (attempt {attempt + 1}/{max_attempts}).",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(delay)

    raise RuntimeError("GitHub API retry attempts exhausted.")


def get_repositories(username: str, token: str) -> list[dict[str, Any]]:
    """Fetch owned public/private repositories, excluding forks, archives, and the profile repo."""
    target_user = username.strip().lower()
    next_url: str | None = (
        f"{GITHUB_API_BASE}/user/repos?affiliation=owner&visibility=all&sort=updated&per_page=100"
    )
    repositories: list[dict[str, Any]] = []

    while next_url:
        payload, headers = get_json(next_url, token)
        if not isinstance(payload, list):
            raise RuntimeError("Unexpected GitHub API response when listing repositories.")

        for repo in payload:
            owner_login = str(repo.get("owner", {}).get("login", "")).lower()
            repo_name = str(repo.get("name", ""))
            if target_user and owner_login != target_user:
                continue
            if repo_name.lower() == target_user:
                continue
            if repo.get("fork") or repo.get("archived"):
                continue
            repositories.append(repo)

        next_url = _parse_next_link(headers.get("link"))

    return repositories


def get_repository_languages(owner: str, repo_name: str, token: str) -> dict[str, int]:
    """Fetch Linguist byte counts for a repository."""
    encoded_owner = urllib.parse.quote(owner, safe="")
    encoded_repo = urllib.parse.quote(repo_name, safe="")
    url = f"{GITHUB_API_BASE}/repos/{encoded_owner}/{encoded_repo}/languages"
    payload, _ = get_json(url, token)
    if not isinstance(payload, dict):
        raise RuntimeError(f"Unexpected language payload for {owner}/{repo_name}.")

    result: dict[str, int] = {}
    for lang, count in payload.items():
        if isinstance(lang, str) and isinstance(count, int) and count > 0:
            result[lang] = count
    return result


def get_repository_files(
    owner: str,
    repo_name: str,
    default_branch: str,
    token: str,
    repo_size: int = 1,
) -> list[str]:
    """Fetch all blob file paths from the repository's default branch tree."""
    if not default_branch:
        return []

    encoded_owner = urllib.parse.quote(owner, safe="")
    encoded_repo = urllib.parse.quote(repo_name, safe="")
    encoded_branch = urllib.parse.quote(default_branch, safe="")
    url = f"{GITHUB_API_BASE}/repos/{encoded_owner}/{encoded_repo}/git/trees/{encoded_branch}?recursive=1"

    try:
        payload, _ = get_json(url, token)
    except GitHubAPIError as exc:
        if exc.status == 409 and "empty" in exc.message.lower():
            return []
        if exc.status == 404 and repo_size == 0:
            return []
        raise

    if not isinstance(payload, dict):
        raise RuntimeError(f"Unexpected git tree payload for {owner}/{repo_name}.")

    if payload.get("truncated"):
        print(f"Warning: Git tree truncated for {owner}/{repo_name}; some files were skipped.", file=sys.stderr)

    paths: list[str] = []
    for entry in payload.get("tree", []):
        if entry.get("type") == "blob" and isinstance(entry.get("path"), str):
            paths.append(entry["path"])
    return paths


def read_repository_file(
    owner: str,
    repo_name: str,
    file_path: str,
    token: str,
    ref: str | None = None,
) -> str | None:
    """Read a repository file via the authenticated GitHub Contents API."""
    encoded_owner = urllib.parse.quote(owner, safe="")
    encoded_repo = urllib.parse.quote(repo_name, safe="")
    encoded_path = urllib.parse.quote(file_path, safe="/")
    url = f"{GITHUB_API_BASE}/repos/{encoded_owner}/{encoded_repo}/contents/{encoded_path}"
    if ref:
        url = f"{url}?ref={urllib.parse.quote(ref, safe='')}"

    try:
        payload, _ = get_json(url, token)
    except GitHubAPIError as exc:
        if exc.status == 404:
            return None
        raise

    if not isinstance(payload, dict):
        return None
    if payload.get("encoding") != "base64" or not isinstance(payload.get("content"), str):
        return None

    try:
        raw_bytes = base64.b64decode(payload["content"])
        return raw_bytes.decode("utf-8", errors="replace")
    except Exception:
        return None


def _is_ignored_path(path: str) -> bool:
    parts = path.split("/")
    return any(part in IGNORED_PATH_PARTS for part in parts[:-1])


def _is_flutter_boilerplate(path: str) -> bool:
    lowered = path.lower()
    return any(lowered.startswith(prefix) for prefix in FLUTTER_BOILERPLATE_PREFIXES)


def _parse_package_json(content: str, detected: set[str]) -> None:
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return
    if not isinstance(data, dict):
        return

    deps: set[str] = set()
    for section in ("dependencies", "devDependencies", "peerDependencies"):
        block = data.get(section)
        if isinstance(block, dict):
            deps.update(str(name).lower() for name in block.keys())

    if "typescript" in deps:
        detected.add("TypeScript")
    if "react-native" in deps or "expo" in deps:
        detected.add("React Native")
    if "react" in deps or "react-dom" in deps:
        detected.add("React")
    if "next" in deps:
        detected.add("Next.js")
    if "supabase" in deps or any(d.startswith("@supabase/") for d in deps):
        detected.add("Supabase")
    if "firebase" in deps or "firebase-admin" in deps or any(d.startswith("@firebase/") for d in deps):
        detected.add("Firebase")
    if deps & POSTGRES_PACKAGES:
        detected.add("PostgreSQL")


def _parse_pubspec_yaml(content: str, detected: set[str]) -> bool:
    detected.add("Dart")
    is_flutter = False
    in_deps = False
    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if indent == 0:
            in_deps = stripped in ("dependencies:", "dev_dependencies:", "dependency_overrides:")
            continue
        if in_deps and ":" in stripped and indent <= 4:
            pkg = stripped.split(":", 1)[0].strip().lower()
            if pkg == "flutter":
                detected.add("Flutter")
                is_flutter = True
            elif pkg in ("supabase", "supabase_flutter"):
                detected.add("Supabase")
            elif pkg in ("firebase_core", "firebase_auth", "cloud_firestore", "firebase_database"):
                detected.add("Firebase")
    return is_flutter


def _parse_python_requirements(content: str, detected: set[str]) -> None:
    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].strip().lower()
        if not line or line.startswith("-"):
            continue
        match = re.match(r"^([a-z0-9_.-]+)", line)
        if not match:
            continue
        pkg = match.group(1).replace("_", "-")
        if pkg in ("supabase", "supabase-py"):
            detected.add("Supabase")
        elif pkg in ("firebase-admin", "pyrebase4"):
            detected.add("Firebase")
        elif pkg in POSTGRES_PACKAGES:
            detected.add("PostgreSQL")


def _parse_pyproject_toml(content: str, detected: set[str]) -> None:
    lowered = content.lower()
    if re.search(r"""["']supabase(-py)?["'\s<>=~]""", lowered):
        detected.add("Supabase")
    if re.search(r"""["']firebase-admin["'\s<>=~]""", lowered):
        detected.add("Firebase")
    if re.search(r"""["'](psycopg2(-binary)?|psycopg|asyncpg|pg8000)["'\s<>=~]""", lowered):
        detected.add("PostgreSQL")


def _parse_docker_compose(content: str, detected: set[str]) -> None:
    if re.search(r"^\s*image\s*:\s*['\"]?[^#\n]*postgres", content, flags=re.IGNORECASE | re.MULTILINE):
        detected.add("PostgreSQL")


def _parse_swift_source(content: str, detected: set[str]) -> None:
    if re.search(r"^\s*import\s+SwiftUI\b", content, flags=re.MULTILINE):
        detected.add("SwiftUI")
    if re.search(r"^\s*import\s+UIKit\b", content, flags=re.MULTILINE):
        detected.add("UIKit")


def _parse_gradle_file(content: str, detected: set[str]) -> None:
    lowered = content.lower()
    if "org.jetbrains.kotlin" in lowered or "kotlin(" in lowered:
        detected.add("Kotlin")
    if (
        "androidx.compose" in lowered
        or "org.jetbrains.compose" in lowered
        or re.search(r"\bcompose\s*=\s*true\b", lowered)
    ):
        detected.add("Jetpack Compose")


def _swift_inspection_priority(path: str) -> tuple[int, int, str]:
    lower_name = path.rsplit("/", 1)[-1].lower()
    is_priority_name = 0 if (
        lower_name.endswith(("app.swift", "view.swift", "controller.swift"))
        or lower_name in ("contentview.swift", "appdelegate.swift", "scenedelegate.swift")
    ) else 1
    return (is_priority_name, path.count("/"), path)


def detect_technologies(
    repo_files: list[str],
    read_file_fn: Callable[[str], str | None],
) -> tuple[set[str], bool]:
    """Detect technologies and whether .nim files exist from repository paths and manifests."""
    detected: set[str] = set()
    has_nim_files = False

    active_files = [path for path in repo_files if not _is_ignored_path(path)]

    # Inspect pubspec.yaml first so Flutter boilerplate runner folders don't cause false
    # positives for Swift, UIKit, or Kotlin.
    pubspecs = [p for p in active_files if p.rsplit("/", 1)[-1].lower() == "pubspec.yaml"]
    is_flutter_repo = False
    for manifest_path in sorted(pubspecs, key=lambda p: (p.count("/"), len(p)))[:MAX_MANIFESTS_PER_TYPE]:
        content = read_file_fn(manifest_path)
        if content and _parse_pubspec_yaml(content, detected):
            is_flutter_repo = True

    package_jsons: list[str] = []
    req_files: list[str] = []
    pyprojects: list[str] = []
    compose_files: list[str] = []
    swift_files: list[str] = []
    gradle_files: list[str] = []

    for path in active_files:
        parts = path.split("/")
        filename = parts[-1]
        lower_name = filename.lower()

        if "supabase" in (seg.lower() for seg in parts[:-1]):
            detected.add("Supabase")

        if is_flutter_repo and _is_flutter_boilerplate(path):
            continue

        if lower_name.endswith(CPP_EXTENSIONS):
            detected.add("C++")
        elif lower_name.endswith(".c"):
            detected.add("C")
        elif lower_name.endswith(".py"):
            detected.add("Python")
        elif lower_name.endswith(NIM_EXTENSIONS):
            detected.add("Nim")
            has_nim_files = True
        elif lower_name.endswith(".go") or lower_name == "go.mod":
            detected.add("Go")
        elif lower_name.endswith(".rs") or lower_name == "cargo.toml":
            detected.add("Rust")
        elif lower_name.endswith(".sol"):
            detected.add("Solidity")
        elif filename == "CMakeLists.txt" or lower_name.endswith(".cmake"):
            detected.add("CMake")
        elif lower_name.endswith(TS_EXTENSIONS) or lower_name == "tsconfig.json":
            detected.add("TypeScript")
        elif lower_name.endswith(JS_EXTENSIONS):
            detected.add("JavaScript")
        elif lower_name.endswith(".dart"):
            detected.add("Dart")
        elif lower_name.endswith(".swift") or filename == "Package.swift":
            detected.add("Swift")
            if lower_name.endswith(".swift"):
                swift_files.append(path)
        elif lower_name.endswith(".kt"):
            detected.add("Kotlin")
        elif lower_name.endswith(".sql"):
            detected.add("PostgreSQL")

        if filename == "Dockerfile" or filename.startswith("Dockerfile."):
            detected.add("Docker")
        elif lower_name in DOCKER_COMPOSE_FILENAMES:
            detected.add("Docker")
            compose_files.append(path)

        if lower_name in ("next.config.js", "next.config.mjs", "next.config.ts", "next.config.cjs"):
            detected.add("Next.js")
        if lower_name in ("firebase.json", ".firebaserc", "google-services.json", "googleservice-info.plist"):
            detected.add("Firebase")

        if lower_name == "package.json":
            package_jsons.append(path)
        elif lower_name == "requirements.txt" or (
            lower_name.startswith("requirements") and lower_name.endswith(".txt")
        ):
            req_files.append(path)
        elif lower_name == "pyproject.toml":
            pyprojects.append(path)
        elif lower_name in GRADLE_FILENAMES:
            gradle_files.append(path)

    def _inspect_manifests(paths: list[str], parser: Callable[[str, set[str]], None]) -> None:
        for manifest_path in sorted(paths, key=lambda p: (p.count("/"), len(p)))[:MAX_MANIFESTS_PER_TYPE]:
            content = read_file_fn(manifest_path)
            if content:
                parser(content, detected)

    _inspect_manifests(package_jsons, _parse_package_json)
    _inspect_manifests(req_files, _parse_python_requirements)
    _inspect_manifests(pyprojects, _parse_pyproject_toml)
    _inspect_manifests(compose_files, _parse_docker_compose)
    _inspect_manifests(gradle_files, _parse_gradle_file)

    for swift_path in sorted(swift_files, key=_swift_inspection_priority)[:MAX_SWIFT_INSPECTION_FILES]:
        content = read_file_fn(swift_path)
        if content:
            _parse_swift_source(content, detected)

    return detected, has_nim_files


def group_technologies(tech_counts: dict[str, int] | set[str]) -> tuple[TechCategory, ...]:
    """Arrange detected technologies into ordered, non-empty cartridge categories."""
    counts = (
        {tech: 1 for tech in tech_counts}
        if isinstance(tech_counts, set)
        else tech_counts
    )
    categories: list[TechCategory] = []
    for cat_name, ordered_techs in CATEGORY_ORDER:
        present = tuple(
            TechItem(name=tech, repo_count=counts[tech])
            for tech in ordered_techs
            if counts.get(tech, 0) > 0
        )
        if present:
            categories.append(TechCategory(name=cat_name, items=present))
    return tuple(categories)


def collect_statistics(username: str, token: str) -> CollectedStats:
    """Scan all eligible GitHub repositories and aggregate language & technology stats."""
    print(f"Fetching repositories for '{username}'...")
    repositories = get_repositories(username, token)
    print(f"Found {len(repositories)} eligible repositories (excluding profile repo, forks, and archives).")

    language_bytes: dict[str, int] = {}
    tech_repo_counts: dict[str, int] = {}
    nim_files_detected = False

    for index, repo in enumerate(repositories, start=1):
        owner = str(repo["owner"]["login"])
        name = str(repo["name"])
        default_branch = str(repo.get("default_branch") or "")
        repo_size = int(repo.get("size") or 0)
        print(f"[{index}/{len(repositories)}] Scanning {owner}/{name}...")

        repo_langs = get_repository_languages(owner, name, token)
        for lang, count in repo_langs.items():
            language_bytes[lang] = language_bytes.get(lang, 0) + count

        repo_files = get_repository_files(owner, name, default_branch, token, repo_size=repo_size)
        repo_techs, repo_has_nim = detect_technologies(
            repo_files,
            lambda file_path, o=owner, n=name, b=default_branch: read_repository_file(
                o, n, file_path, token, ref=b or None
            ),
        )
        for tech in repo_techs:
            tech_repo_counts[tech] = tech_repo_counts.get(tech, 0) + 1
        nim_files_detected = nim_files_detected or repo_has_nim

    return CollectedStats(
        repositories_scanned=len(repositories),
        language_bytes=language_bytes,
        categories=group_technologies(tech_repo_counts),
        nim_files_detected=nim_files_detected,
    )


def _round_percentages_tenths(byte_counts: list[int]) -> list[float]:
    """Round percentages to 0.1% using largest-remainder so displayed values sum to 100.0%."""
    total = sum(byte_counts)
    if total <= 0 or not byte_counts:
        return [0.0 for _ in byte_counts]

    exact_tenths = [(1000.0 * count / total) for count in byte_counts]
    floored = [int(math.floor(val)) for val in exact_tenths]
    remainder = 1000 - sum(floored)

    if remainder > 0:
        ranked_indices = sorted(
            range(len(byte_counts)),
            key=lambda idx: (exact_tenths[idx] - floored[idx], byte_counts[idx]),
            reverse=True,
        )
        for idx in ranked_indices[:remainder]:
            floored[idx] += 1

    return [tenths / 10.0 for tenths in floored]


def prepare_languages(
    language_bytes: dict[str, int],
    max_displayed: int = MAX_DISPLAYED_LANGUAGES,
) -> tuple[list[LanguageSlice], LanguageSlice | None]:
    """Select programming languages, retain Nim if reported, and compute accurate percentages."""
    filtered = [
        (lang, count)
        for lang, count in language_bytes.items()
        if lang in PROGRAMMING_LANGUAGES and count > 0
    ]
    if not filtered:
        return [], None

    filtered.sort(key=lambda item: (-item[1], item[0]))

    if len(filtered) <= max_displayed:
        displayed = filtered
        other_bytes = 0
    else:
        displayed = list(filtered[:max_displayed])
        remaining = list(filtered[max_displayed:])

        # Never drop Nim into "Other" if GitHub reported Nim language bytes.
        nim_idx = next((i for i, (lang, _) in enumerate(remaining) if lang == "Nim"), None)
        if nim_idx is not None and max_displayed >= 1:
            nim_entry = remaining.pop(nim_idx)
            displaced = displayed.pop()
            remaining.append(displaced)
            displayed.append(nim_entry)
            displayed.sort(key=lambda item: (-item[1], item[0]))

        other_bytes = sum(count for _, count in remaining)

    counts_for_rounding = [count for _, count in displayed]
    if other_bytes > 0:
        counts_for_rounding.append(other_bytes)

    rounded_pcts = _round_percentages_tenths(counts_for_rounding)

    slices: list[LanguageSlice] = []
    for idx, (lang, count) in enumerate(displayed):
        color = SLICE_PALETTE[idx % len(SLICE_PALETTE)]
        slices.append(
            LanguageSlice(
                name=lang,
                bytes_count=count,
                percentage=rounded_pcts[idx],
                color=color,
            )
        )

    other_slice: LanguageSlice | None = None
    if other_bytes > 0:
        other_slice = LanguageSlice(
            name="Other programming languages",
            bytes_count=other_bytes,
            percentage=rounded_pcts[-1],
            color=COLOR_OTHER,
        )

    return slices, other_slice


def build_pie_chart(
    slices: list[LanguageSlice],
    cx: float,
    cy: float,
    radius: float,
) -> list[str]:
    """Build native SVG paths for a solid-center pie chart inside the LCD screen."""
    total_bytes = sum(s.bytes_count for s in slices)
    if not slices or total_bytes <= 0:
        return [
            f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{radius:.2f}" '
            f'fill="none" stroke="{COLOR_LCD_TICK}" stroke-width="1.5" />'
        ]

    if len(slices) == 1:
        only = slices[0]
        return [
            f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{radius:.2f}" '
            f'fill="{only.color}" stroke="{COLOR_LCD_SCREEN}" stroke-width="1.5" />'
        ]

    elements: list[str] = []
    current_deg = -90.0

    for idx, sl in enumerate(slices):
        fraction = sl.bytes_count / total_bytes
        if idx == len(slices) - 1:
            end_deg = 270.0
            sweep_deg = end_deg - current_deg
        else:
            sweep_deg = fraction * 360.0
            end_deg = current_deg + sweep_deg

        if sweep_deg >= 359.999:
            elements.append(
                f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{radius:.2f}" '
                f'fill="{sl.color}" stroke="{COLOR_LCD_SCREEN}" stroke-width="1.5" />'
            )
            current_deg = end_deg
            continue

        start_rad = math.radians(current_deg)
        end_rad = math.radians(end_deg)
        x1 = cx + radius * math.cos(start_rad)
        y1 = cy + radius * math.sin(start_rad)
        x2 = cx + radius * math.cos(end_rad)
        y2 = cy + radius * math.sin(end_rad)
        large_arc = 1 if sweep_deg > 180.0 else 0

        path_d = (
            f"M {cx:.2f} {cy:.2f} "
            f"L {x1:.2f} {y1:.2f} "
            f"A {radius:.2f} {radius:.2f} 0 {large_arc} 1 {x2:.2f} {y2:.2f} Z"
        )
        elements.append(
            f'  <path d="{path_d}" fill="{sl.color}" '
            f'stroke="{COLOR_LCD_SCREEN}" stroke-width="1.3" stroke-linejoin="round" />'
        )
        current_deg = end_deg

    return elements


def _choose_module_columns(category_count: int) -> int:
    if category_count <= 1:
        return 1
    if category_count in (2, 4):
        return 2
    return 3


def generate_svg(stats: CollectedStats, year: int | None = None) -> str:
    """Render the complete 1989 handheld cartridge manual SVG with dynamic height."""
    report_year = year if year is not None else datetime.now(timezone.utc).year
    displayed_slices, other_slice = prepare_languages(stats.language_bytes)
    pie_slices = list(displayed_slices)
    if other_slice is not None:
        pie_slices.append(other_slice)

    nim_in_api = "Nim" in stats.language_bytes and stats.language_bytes["Nim"] > 0
    show_nim_note = stats.nim_files_detected and not nim_in_api

    body: list[str] = []

    # Cartridge grip lines & top model badges
    for line_y in (48, 55, 62):
        body.append(
            f'  <line x1="{MARGIN_X}" y1="{line_y}" x2="210" y2="{line_y}" '
            f'stroke="{COLOR_INK}" stroke-width="3" />'
        )
    body.append(f'  <rect x="228" y="45" width="232" height="22" fill="{COLOR_INK}" />')
    body.append(
        f'  <text x="240" y="60" font-family="{FONT_MONO}" font-weight="bold" '
        f'font-size="12" letter-spacing="1.5" fill="{COLOR_PAPER}">ROM-CART // TECH-STACK</text>'
    )
    model_tag = f"MODEL DMG-{report_year} · {stats.repositories_scanned} REPOS"
    body.append(
        f'  <text x="{RIGHT_X}" y="60" text-anchor="end" font-family="{FONT_MONO}" font-weight="bold" '
        f'font-size="12" letter-spacing="1.4" fill="{COLOR_TEXT_MUTED}">{escape_svg_text(model_tag)}</text>'
    )

    # Title block
    body.append(
        f'  <text x="{MARGIN_X}" y="114" font-family="{FONT_MONO}" font-weight="bold" '
        f'font-size="38" letter-spacing="2" fill="{COLOR_INK}">SYSTEM INVENTORY</text>'
    )
    body.append(
        f'  <text x="{MARGIN_X}" y="138" font-family="{FONT_SANS}" '
        f'font-size="15" fill="{COLOR_TEXT_MUTED}">'
        f'Compiled cartridge telemetry of languages, frameworks, and tools.</text>'
    )
    body.append(
        f'  <line x1="{MARGIN_X}" y1="158" x2="{RIGHT_X}" y2="158" stroke="{COLOR_INK}" stroke-width="2" />'
    )

    # Section 01: Language Distribution
    body.append(f'  <rect x="{MARGIN_X}" y="176" width="16" height="16" fill="{SLICE_PALETTE[0]}" />')
    body.append(
        f'  <text x="{MARGIN_X + 26}" y="189" font-family="{FONT_MONO}" font-weight="bold" '
        f'font-size="16" letter-spacing="1.5" fill="{COLOR_INK}">01 // LANGUAGE DISTRIBUTION</text>'
    )
    body.append(
        f'  <text x="{RIGHT_X}" y="189" text-anchor="end" font-family="{FONT_MONO}" '
        f'font-size="11" letter-spacing="1.2" fill="{COLOR_TEXT_MUTED}">DOT-MATRIX SECTOR SCAN</text>'
    )

    block_top = 210
    legend_header_h = 26
    legend_rows_h = len(displayed_slices) * LEGEND_ROW_HEIGHT if displayed_slices else LEGEND_ROW_HEIGHT
    legend_total_h = legend_header_h + legend_rows_h
    main_block_height = max(LCD_HEIGHT, legend_total_h)

    # Authentic Handheld LCD Bezel around Pie Chart
    bezel_y = block_top + (main_block_height - LCD_HEIGHT) / 2.0
    screen_y = bezel_y + 16.0
    pie_cy = screen_y + LCD_SCREEN_SIZE / 2.0

    body.append(
        f'  <rect x="{MARGIN_X}" y="{bezel_y:.1f}" width="{LCD_WIDTH}" height="{LCD_HEIGHT}" '
        f'fill="{COLOR_BEZEL}" />'
    )
    body.append(
        f'  <rect x="{MARGIN_X + 4}" y="{bezel_y + 4:.1f}" width="{LCD_WIDTH - 8}" height="{LCD_HEIGHT - 8}" '
        f'fill="none" stroke="{COLOR_INK}" stroke-width="2" />'
    )
    body.append(
        f'  <circle cx="{MARGIN_X + 20}" cy="{bezel_y + 75:.1f}" r="4.5" fill="{COLOR_LED_RED}" />'
    )
    body.append(
        f'  <text x="{MARGIN_X + 12}" y="{bezel_y + 92:.1f}" font-family="{FONT_MONO}" '
        f'font-size="8.5" font-weight="bold" fill="#C5C9BC">BATT</text>'
    )
    body.append(
        f'  <rect x="{LCD_SCREEN_X}" y="{screen_y:.1f}" width="{LCD_SCREEN_SIZE}" height="{LCD_SCREEN_SIZE}" '
        f'fill="{COLOR_LCD_SCREEN}" stroke="{COLOR_INK}" stroke-width="2" />'
    )

    # Cardinal LCD screen ticks
    body.append(
        f'  <line x1="{PIE_CX:.1f}" y1="{screen_y:.1f}" x2="{PIE_CX:.1f}" y2="{screen_y + 10:.1f}" '
        f'stroke="{COLOR_LCD_TICK}" stroke-width="1.5" />'
    )
    body.append(
        f'  <line x1="{PIE_CX:.1f}" y1="{screen_y + LCD_SCREEN_SIZE - 10:.1f}" '
        f'x2="{PIE_CX:.1f}" y2="{screen_y + LCD_SCREEN_SIZE:.1f}" '
        f'stroke="{COLOR_LCD_TICK}" stroke-width="1.5" />'
    )
    body.append(
        f'  <line x1="{LCD_SCREEN_X}" y1="{pie_cy:.1f}" x2="{LCD_SCREEN_X + 10}" y2="{pie_cy:.1f}" '
        f'stroke="{COLOR_LCD_TICK}" stroke-width="1.5" />'
    )
    body.append(
        f'  <line x1="{LCD_SCREEN_X + LCD_SCREEN_SIZE - 10}" y1="{pie_cy:.1f}" '
        f'x2="{LCD_SCREEN_X + LCD_SCREEN_SIZE}" y2="{pie_cy:.1f}" '
        f'stroke="{COLOR_LCD_TICK}" stroke-width="1.5" />'
    )

    body.extend(build_pie_chart(pie_slices, PIE_CX, pie_cy, PIE_RADIUS))
    body.append(
        f'  <text x="{PIE_CX:.1f}" y="{bezel_y + 306:.1f}" text-anchor="middle" font-family="{FONT_MONO}" '
        f'font-weight="bold" font-size="10.5" letter-spacing="1.5" fill="{COLOR_BEZEL_TEXT}">'
        f'DOT MATRIX WITH SOLID DATA</text>'
    )

    # Right-side ROM Ledger
    if displayed_slices:
        legend_top = block_top + (main_block_height - legend_total_h) / 2.0
        header_y = legend_top + 16
        body.append(
            f'  <text x="{LEGEND_SLOT_X}" y="{header_y:.1f}" font-family="{FONT_MONO}" font-weight="bold" '
            f'font-size="11" letter-spacing="1.2" fill="{COLOR_TEXT_MUTED}">SLOT</text>'
        )
        body.append(
            f'  <text x="{LEGEND_SWATCH_X}" y="{header_y:.1f}" font-family="{FONT_MONO}" font-weight="bold" '
            f'font-size="11" letter-spacing="1.2" fill="{COLOR_TEXT_MUTED}">LANGUAGE</text>'
        )
        body.append(
            f'  <text x="{LEGEND_VOLUME_X}" y="{header_y:.1f}" text-anchor="end" font-family="{FONT_MONO}" '
            f'font-weight="bold" font-size="11" letter-spacing="1.2" fill="{COLOR_TEXT_MUTED}">ROM SIZE</text>'
        )
        body.append(
            f'  <text x="{RIGHT_X}" y="{header_y:.1f}" text-anchor="end" font-family="{FONT_MONO}" '
            f'font-weight="bold" font-size="11" letter-spacing="1.2" fill="{COLOR_TEXT_MUTED}">SHARE</text>'
        )
        header_rule_y = legend_top + legend_header_h
        body.append(
            f'  <line x1="{LEGEND_X}" y1="{header_rule_y:.1f}" x2="{RIGHT_X}" y2="{header_rule_y:.1f}" '
            f'stroke="{COLOR_INK}" stroke-width="2" />'
        )

        rows_top = header_rule_y
        for idx, sl in enumerate(displayed_slices):
            row_top = rows_top + idx * LEGEND_ROW_HEIGHT
            text_y = row_top + 27
            swatch_y = text_y - 11
            slot_str = f"{idx + 1:02d}"
            vol_str = format_bytes(sl.bytes_count)
            pct_str = format_percentage(sl.percentage, sl.bytes_count)

            body.append(
                f'  <text x="{LEGEND_SLOT_X}" y="{text_y:.1f}" font-family="{FONT_MONO}" '
                f'font-size="13.5" fill="{COLOR_TEXT_MUTED}">{slot_str}</text>'
            )
            body.append(
                f'  <rect x="{LEGEND_SWATCH_X}" y="{swatch_y:.1f}" width="12" height="12" '
                f'fill="{sl.color}" stroke="{COLOR_INK}" stroke-width="1" />'
            )
            body.append(
                f'  <text x="{LEGEND_NAME_X}" y="{text_y:.1f}" font-family="{FONT_SANS}" '
                f'font-weight="bold" font-size="15" fill="{COLOR_INK}">{escape_svg_text(sl.name)}</text>'
            )
            body.append(
                f'  <text x="{LEGEND_VOLUME_X}" y="{text_y:.1f}" text-anchor="end" font-family="{FONT_MONO}" '
                f'font-size="13.5" fill="{COLOR_TEXT_MUTED}">{escape_svg_text(vol_str)}</text>'
            )
            body.append(
                f'  <text x="{RIGHT_X}" y="{text_y:.1f}" text-anchor="end" font-family="{FONT_MONO}" '
                f'font-weight="bold" font-size="14" fill="{COLOR_INK}">{escape_svg_text(pct_str)}</text>'
            )
            if idx < len(displayed_slices) - 1:
                sep_y = row_top + LEGEND_ROW_HEIGHT
                body.append(
                    f'  <line x1="{LEGEND_X}" y1="{sep_y:.1f}" x2="{RIGHT_X}" y2="{sep_y:.1f}" '
                    f'stroke="{COLOR_RULE_SUBTLE}" stroke-width="1" />'
                )
    else:
        empty_y = block_top + main_block_height / 2.0 + 4
        body.append(
            f'  <text x="{LEGEND_X}" y="{empty_y:.1f}" font-family="{FONT_SANS}" '
            f'font-size="15" fill="{COLOR_TEXT_MUTED}">'
            f'No programming language byte statistics available.</text>'
        )

    cursor_y = block_top + main_block_height

    # Separate row for Other programming languages
    if other_slice is not None:
        cursor_y += 18
        body.append(
            f'  <line x1="{MARGIN_X}" y1="{cursor_y}" x2="{RIGHT_X}" y2="{cursor_y}" '
            f'stroke="{COLOR_RULE_DIVIDER}" stroke-width="1" />'
        )
        other_text_y = cursor_y + 25
        other_swatch_y = other_text_y - 11
        other_vol = format_bytes(other_slice.bytes_count)
        other_pct = format_percentage(other_slice.percentage, other_slice.bytes_count)

        body.append(
            f'  <rect x="{MARGIN_X}" y="{other_swatch_y}" width="12" height="12" '
            f'fill="{other_slice.color}" stroke="{COLOR_INK}" stroke-width="1" />'
        )
        body.append(
            f'  <text x="{MARGIN_X + 22}" y="{other_text_y}" font-family="{FONT_SANS}" '
            f'font-size="14.5" fill="{COLOR_TEXT_MUTED}">{escape_svg_text(other_slice.name)}</text>'
        )
        body.append(
            f'  <text x="{LEGEND_VOLUME_X}" y="{other_text_y}" text-anchor="end" font-family="{FONT_MONO}" '
            f'font-size="13" fill="{COLOR_TEXT_MUTED}">{escape_svg_text(other_vol)}</text>'
        )
        body.append(
            f'  <text x="{RIGHT_X}" y="{other_text_y}" text-anchor="end" font-family="{FONT_MONO}" '
            f'font-size="14" fill="{COLOR_TEXT_MUTED}">{escape_svg_text(other_pct)}</text>'
        )
        cursor_y += 38

    # Transparent notice if .nim files exist without GitHub language byte counts
    if show_nim_note:
        cursor_y += 12
        body.append(
            f'  <text x="{MARGIN_X}" y="{cursor_y + 12}" font-family="{FONT_MONO}" '
            f'font-size="11" fill="{COLOR_TEXT_MUTED}">'
            f'NOTE: .nim source files detected; Nim omitted from GitHub language byte statistics.</text>'
        )
        cursor_y += 22

    # Section 02: Equipped Hardware & Tools
    cursor_y += 24
    body.append(
        f'  <line x1="{MARGIN_X}" y1="{cursor_y}" x2="{RIGHT_X}" y2="{cursor_y}" '
        f'stroke="{COLOR_INK}" stroke-width="2" />'
    )
    cursor_y += 31
    body.append(f'  <rect x="{MARGIN_X}" y="{cursor_y - 13}" width="16" height="16" fill="{SLICE_PALETTE[1]}" />')
    body.append(
        f'  <text x="{MARGIN_X + 26}" y="{cursor_y}" font-family="{FONT_MONO}" font-weight="bold" '
        f'font-size="16" letter-spacing="1.5" fill="{COLOR_INK}">02 // EQUIPPED HARDWARE &amp; TOOLS</text>'
    )
    body.append(
        f'  <text x="{RIGHT_X}" y="{cursor_y}" text-anchor="end" font-family="{FONT_MONO}" '
        f'font-size="11" letter-spacing="1.2" fill="{COLOR_TEXT_MUTED}">DETECTED MODULES</text>'
    )
    cursor_y += 22

    if stats.categories:
        num_cols = _choose_module_columns(len(stats.categories))
        col_gap = 18.0
        box_width = (CONTENT_WIDTH - (num_cols - 1) * col_gap) / num_cols
        header_bar_h = 26.0
        item_row_h = 26.0
        box_bottom_pad = 8.0

        category_rows = [
            stats.categories[i : i + num_cols]
            for i in range(0, len(stats.categories), num_cols)
        ]

        for row_idx, cat_row in enumerate(category_rows):
            row_top = cursor_y
            max_items = max(len(cat.items) for cat in cat_row)
            row_box_h = header_bar_h + (max_items * item_row_h) + box_bottom_pad

            for col_idx, category in enumerate(cat_row):
                box_x = MARGIN_X + col_idx * (box_width + col_gap)
                box_right = box_x + box_width
                mod_label = f"{len(category.items)} ACTIVE"

                body.append(
                    f'  <rect x="{box_x:.1f}" y="{row_top}" width="{box_width:.1f}" height="{row_box_h:.1f}" '
                    f'fill="{COLOR_MODULE_BG}" stroke="{COLOR_INK}" stroke-width="1.5" />'
                )
                body.append(
                    f'  <rect x="{box_x:.1f}" y="{row_top}" width="{box_width:.1f}" height="{header_bar_h:.1f}" '
                    f'fill="{COLOR_INK}" />'
                )
                body.append(
                    f'  <text x="{box_x + 12:.1f}" y="{row_top + 17}" font-family="{FONT_MONO}" '
                    f'font-weight="bold" font-size="11" letter-spacing="1.1" fill="{COLOR_PAPER}">'
                    f'{escape_svg_text(category.name.upper())}</text>'
                )
                body.append(
                    f'  <text x="{box_right - 12:.1f}" y="{row_top + 17}" text-anchor="end" '
                    f'font-family="{FONT_MONO}" font-size="10" letter-spacing="0.8" fill="{COLOR_RULE_SUBTLE}">'
                    f'{escape_svg_text(mod_label)}</text>'
                )

                items_top = row_top + header_bar_h
                for item_idx, item in enumerate(category.items):
                    item_top = items_top + item_idx * item_row_h
                    baseline_y = item_top + 18
                    repo_word = "repo" if item.repo_count == 1 else "repos"
                    count_label = f"{item.repo_count} {repo_word}"

                    body.append(
                        f'  <text x="{box_x + 12:.1f}" y="{baseline_y}" font-family="{FONT_SANS}" '
                        f'font-size="13.5" fill="{COLOR_INK}">{escape_svg_text(item.name)}</text>'
                    )
                    body.append(
                        f'  <text x="{box_right - 12:.1f}" y="{baseline_y}" text-anchor="end" '
                        f'font-family="{FONT_MONO}" font-size="11" fill="{COLOR_TEXT_MUTED}">'
                        f'{escape_svg_text(count_label)}</text>'
                    )
                    if item_idx < len(category.items) - 1:
                        sep_y = item_top + item_row_h
                        body.append(
                            f'  <line x1="{box_x + 12:.1f}" y1="{sep_y}" x2="{box_right - 12:.1f}" y2="{sep_y}" '
                            f'stroke="{COLOR_RULE_SUBTLE}" stroke-width="1" />'
                        )

            cursor_y = row_top + row_box_h
            if row_idx < len(category_rows) - 1:
                cursor_y += 18
    else:
        body.append(
            f'  <text x="{MARGIN_X}" y="{cursor_y + 20}" font-family="{FONT_SANS}" '
            f'font-size="15" fill="{COLOR_TEXT_MUTED}">'
            f'No supported tools or frameworks detected across scanned repositories.</text>'
        )
        cursor_y += 36

    # Footer
    footer_y = cursor_y + 34
    repo_label = f"{stats.repositories_scanned} REPOSITORIES SCANNED"
    body.append(
        f'  <text x="{MARGIN_X}" y="{footer_y}" font-family="{FONT_MONO}" font-weight="bold" '
        f'font-size="11" letter-spacing="1.3" fill="{COLOR_TEXT_MUTED}">'
        f'{escape_svg_text(repo_label)}</text>'
    )
    body.append(
        f'  <text x="{RIGHT_X}" y="{footer_y}" text-anchor="end" font-family="{FONT_MONO}" font-weight="bold" '
        f'font-size="11" letter-spacing="1.3" fill="{COLOR_TEXT_MUTED}">'
        f'PRESS START · AUTOMATICALLY UPDATED</text>'
    )

    total_height = int(math.ceil(footer_y + 44))

    # Outer cartridge manual stepped frame (computed after total_height is finalized)
    frame_elements = [
        f'  <rect x="20" y="20" width="{SVG_WIDTH - 40}" height="{total_height - 40}" '
        f'fill="none" stroke="{COLOR_INK}" stroke-width="3" />',
        f'  <rect x="28" y="28" width="{SVG_WIDTH - 56}" height="{total_height - 56}" '
        f'fill="none" stroke="{COLOR_FRAME_INNER}" stroke-width="1" />',
        f'  <rect x="16" y="16" width="10" height="10" fill="{COLOR_INK}" />',
        f'  <rect x="{SVG_WIDTH - 26}" y="16" width="10" height="10" fill="{COLOR_INK}" />',
        f'  <rect x="16" y="{total_height - 26}" width="10" height="10" fill="{COLOR_INK}" />',
        f'  <rect x="{SVG_WIDTH - 26}" y="{total_height - 26}" width="10" height="10" fill="{COLOR_INK}" />',
    ]

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{SVG_WIDTH}" height="{total_height}" '
        f'viewBox="0 0 {SVG_WIDTH} {total_height}" role="img" aria-labelledby="svg-title svg-desc">',
        '  <title id="svg-title">System Inventory Report</title>',
        '  <desc id="svg-desc">Retro cartridge manual summary of programming language distribution and detected tools.</desc>',
        f'  <rect x="0" y="0" width="{SVG_WIDTH}" height="{total_height}" fill="{COLOR_PAPER}" />',
        *frame_elements,
        *body,
        "</svg>",
    ]
    return "\n".join(svg_lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate retro cartridge manual technology statistics SVG.")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Destination path for the generated SVG (default: assets/tech-stack.svg).",
    )
    parser.add_argument(
        "--username",
        default=os.environ.get("GITHUB_USERNAME", "").strip(),
        help="GitHub username (defaults to GITHUB_USERNAME env var).",
    )
    args = parser.parse_args(argv)

    token = os.environ.get("REPOSITORIES_TOKEN", "").strip()
    if not token:
        print("Error: REPOSITORIES_TOKEN environment variable is required.", file=sys.stderr)
        return 1
    if not args.username:
        print("Error: GITHUB_USERNAME environment variable (or --username) is required.", file=sys.stderr)
        return 1

    try:
        stats = collect_statistics(args.username, token)
        svg_output = generate_svg(stats)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(svg_output, encoding="utf-8")
    print(f"Successfully wrote {args.output} ({stats.repositories_scanned} repositories scanned).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
