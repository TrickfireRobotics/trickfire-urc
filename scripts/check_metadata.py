#!/usr/bin/env python3
"""check or fix standardized metadata in each node's package.xml and setup.py"""

import argparse
import re
import sys
import tomllib
from pathlib import Path

# ---------------------------------------------------------------------------- #
#                                    Config                                    #
# ---------------------------------------------------------------------------- #

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIRS = ["src-autonomy", "src-platform"]

SKIP_NODES = {
    "zed-ros2-wrapper",
}

with (REPO_ROOT / "ros-package.toml").open("rb") as _config_file:
    _config = tomllib.load(_config_file)

MAINTAINER_NAME = _config["maintainer_name"]
MAINTAINER_EMAIL = _config["maintainer_email"]
LICENSE = _config["license"]

Violations = list[str]


# ---------------------------------------------------------------------------- #
#                                Node discovery                                #
# ---------------------------------------------------------------------------- #


def find_node_dirs() -> list[Path]:
    """Every directory under the source dirs that has a package.xml, minus SKIP_NODES"""
    node_dirs = []
    for source_dir in SOURCE_DIRS:
        for package_xml in sorted((REPO_ROOT / source_dir).glob("*/package.xml")):
            node_dir = package_xml.parent
            if node_dir.name not in SKIP_NODES:
                node_dirs.append(node_dir)
    return node_dirs


# ---------------------------------------------------------------------------- #
#                              package.xml checks                              #
# ---------------------------------------------------------------------------- #


def check_package_xml(path: Path, fix: bool) -> Violations:
    original = path.read_text()
    text = original
    violations: Violations = []

    description_match = re.search(r"<description>(.*?)</description>", text, re.DOTALL)
    if description_match is None:
        violations.append("missing <description>")
    elif "todo" in description_match.group(1).lower():
        violations.append(f"description contains TODO: {description_match.group(1).strip()!r}")

    license_match = re.search(r"<license>(.*?)</license>", text, re.DOTALL)
    current_license = license_match.group(1).strip() if license_match else None
    if current_license != LICENSE:
        if fix and license_match is not None:
            text = text[: license_match.start(1)] + LICENSE + text[license_match.end(1) :]
        else:
            violations.append(f"license is {current_license!r}, expected {LICENSE!r}")

    maintainer_match = re.search(r'<maintainer email="([^"]*)">([^<]*)</maintainer>', text)
    current_email = maintainer_match.group(1) if maintainer_match else None
    current_name = maintainer_match.group(2).strip() if maintainer_match else None
    if current_email != MAINTAINER_EMAIL or current_name != MAINTAINER_NAME:
        if fix and maintainer_match is not None:
            replacement = f'<maintainer email="{MAINTAINER_EMAIL}">{MAINTAINER_NAME}</maintainer>'
            text = text[: maintainer_match.start()] + replacement + text[maintainer_match.end() :]
        else:
            violations.append(
                f"maintainer is {current_name!r} <{current_email}>, "
                f"expected {MAINTAINER_NAME!r} <{MAINTAINER_EMAIL}>"
            )

    if fix and text != original:
        path.write_text(text)

    return [f"{path.relative_to(REPO_ROOT)}: {violation}" for violation in violations]


def check_copyright_test(node_dir: Path, fix: bool) -> Violations:
    """Nodes shouldn't ship the default ament_copyright boilerplate test"""
    violations: Violations = []

    copyright_test = node_dir / "test" / "test_copyright.py"
    if copyright_test.exists():
        if fix:
            copyright_test.unlink()
        else:
            path_str = copyright_test.relative_to(REPO_ROOT)
            violations.append(f"{path_str}: default copyright test should be removed")

    package_xml = node_dir / "package.xml"
    text = package_xml.read_text()
    test_depend_match = re.search(
        r"[ \t]*<test_depend>\s*ament_copyright\s*</test_depend>\n?", text
    )
    if test_depend_match is not None:
        if fix:
            fixed_text = text[: test_depend_match.start()] + text[test_depend_match.end() :]
            package_xml.write_text(fixed_text)
        else:
            path_str = package_xml.relative_to(REPO_ROOT)
            violations.append(f"{path_str}: remove ament_copyright test_depend")

    return violations


# ---------------------------------------------------------------------------- #
#                                setup.py checks                               #
# ---------------------------------------------------------------------------- #


def find_setup_field(text: str, name: str) -> re.Match[str] | None:
    return re.search(rf'{name}\s*=\s*(["\'])(.*?)\1', text, re.DOTALL)


def check_setup_py(path: Path, fix: bool) -> Violations:
    original = path.read_text()
    text = original
    violations: Violations = []

    if not text.strip():
        return [f"{path.relative_to(REPO_ROOT)}: setup.py is empty"]

    description_match = find_setup_field(text, "description")
    if description_match is None:
        violations.append("missing description=")
    elif "todo" in description_match.group(2).lower():
        violations.append(f"description contains TODO: {description_match.group(2)!r}")

    for field_name, expected in (
        ("license", LICENSE),
        ("maintainer", MAINTAINER_NAME),
        ("maintainer_email", MAINTAINER_EMAIL),
    ):
        field_match = find_setup_field(text, field_name)
        current = field_match.group(2) if field_match else None
        if current != expected:
            if fix and field_match is not None:
                text = text[: field_match.start(2)] + expected + text[field_match.end(2) :]
            else:
                violations.append(f"{field_name} is {current!r}, expected {expected!r}")

    if fix and text != original:
        path.write_text(text)

    return [f"{path.relative_to(REPO_ROOT)}: {violation}" for violation in violations]


# ---------------------------------------------------------------------------- #
#                                  Entry point                                 #
# ---------------------------------------------------------------------------- #


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fix",
        action="store_true",
        help="auto-fix license/maintainer fields in place (TODO descriptions need a human)",
    )
    args = parser.parse_args()

    violations: Violations = []
    for node_dir in find_node_dirs():
        violations += check_package_xml(node_dir / "package.xml", args.fix)
        violations += check_copyright_test(node_dir, args.fix)

        setup_py = node_dir / "setup.py"
        if setup_py.exists():
            violations += check_setup_py(setup_py, args.fix)

    if violations:
        for violation in violations:
            print(violation, file=sys.stderr)
        print(f"\n{len(violations)} metadata issue(s) found.", file=sys.stderr)
        sys.exit(1)

    print("All package.xml and setup.py metadata is standardized.")


if __name__ == "__main__":
    main()
