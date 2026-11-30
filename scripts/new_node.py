#!/usr/bin/env python3
"""interactively scaffold a new empty ament_python ROS node"""

import json
import re
import tomllib
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

# ---------------------------------------------------------------------------- #
#                                    Config                                    #
# ---------------------------------------------------------------------------- #

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIRS = ["src-autonomy", "src-platform"]

with (REPO_ROOT / "ros-package.toml").open("rb") as _config_file:
    _config = tomllib.load(_config_file)

MAINTAINER_NAME = _config["maintainer_name"]
MAINTAINER_EMAIL = _config["maintainer_email"]
LICENSE = _config["license"]

NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")


# ---------------------------------------------------------------------------- #
#                                    Prompts                                   #
# ---------------------------------------------------------------------------- #


def prompt_name(existing_names: set[str]) -> str:
    while True:
        name = input("Package name (snake_case): ").strip()
        if not NAME_PATTERN.fullmatch(name):
            print("Name must be snake_case, starting with a letter (e.g. object_detection).")
        elif name in existing_names:
            print(f"A package named {name!r} already exists.")
        else:
            return name


def prompt_description() -> str:
    while True:
        description = input("Description: ").strip()
        if not description:
            print("Description can't be empty.")
        elif "todo" in description.lower():
            print("Write a real description, not a TODO placeholder.")
        else:
            return description


def prompt_source_dir() -> Path:
    options = dict(enumerate(SOURCE_DIRS, start=1))
    menu = "\n".join(f"  {number}) {source_dir}" for number, source_dir in options.items())
    while True:
        choice = input(f"Source directory:\n{menu}\n> ").strip()
        if choice.isdigit() and int(choice) in options:
            return REPO_ROOT / options[int(choice)]
        print(f"Enter one of: {', '.join(str(number) for number in options)}")


# ---------------------------------------------------------------------------- #
#                                   Templates                                  #
# ---------------------------------------------------------------------------- #


def package_xml_template(name: str, description: str) -> str:
    return f"""<?xml version="1.0"?>
<?xml-model href="http://download.ros.org/schema/package_format3.xsd" schematypens="http://www.w3.org/2001/XMLSchema"?>
<package format="3">
    <name>{name}</name>
    <version>0.0.0</version>
    <description>{xml_escape(description)}</description>
    <maintainer email="{MAINTAINER_EMAIL}">{MAINTAINER_NAME}</maintainer>
    <license>{LICENSE}</license>

    <depend>rclpy</depend>

    <test_depend>python3-pytest</test_depend>

    <export>
        <build_type>ament_python</build_type>
    </export>
</package>
"""


def setup_py_template(name: str, description: str) -> str:
    return f"""from setuptools import find_packages, setup

package_name = "{name}"

setup(
    name=package_name,
    version="0.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="{MAINTAINER_NAME}",
    maintainer_email="{MAINTAINER_EMAIL}",
    description={json.dumps(description)},
    license="{LICENSE}",
    extras_require={{
        "test": [
            "pytest",
        ],
    }},
    entry_points={{
        "console_scripts": [
            "{name} = {name}.{name}:main",
        ],
    }},
)
"""


def setup_cfg_template(name: str) -> str:
    return f"""[develop]
script_dir=$base/lib/{name}
[install]
install_scripts=$base/lib/{name}
"""


def node_py_template(name: str) -> str:
    class_name = "".join(word.capitalize() for word in name.split("_"))
    return f'''import rclpy
from rclpy.node import Node


class {class_name}(Node):
    def __init__(self) -> None:
        super().__init__("{name}")


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = {class_name}()
    rclpy.spin(node)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
'''


# ---------------------------------------------------------------------------- #
#                                  Scaffolding                                 #
# ---------------------------------------------------------------------------- #


def scaffold_package(source_dir: Path, name: str, description: str) -> Path:
    node_dir = source_dir / name
    (node_dir / "resource").mkdir(parents=True)
    (node_dir / name).mkdir()

    (node_dir / "package.xml").write_text(package_xml_template(name, description))
    (node_dir / "setup.py").write_text(setup_py_template(name, description))
    (node_dir / "setup.cfg").write_text(setup_cfg_template(name))
    (node_dir / "resource" / name).write_text("")
    (node_dir / name / "__init__.py").write_text("")
    (node_dir / name / f"{name}.py").write_text(node_py_template(name))

    return node_dir


# ---------------------------------------------------------------------------- #
#                                  Entry point                                 #
# ---------------------------------------------------------------------------- #


def main() -> None:
    existing_names = {
        path.name
        for source_dir in SOURCE_DIRS
        for path in (REPO_ROOT / source_dir).iterdir()
        if path.is_dir()
    }

    name = prompt_name(existing_names)
    description = prompt_description()
    source_dir = prompt_source_dir()

    node_dir = scaffold_package(source_dir, name, description)

    print(f"\nScaffolded {name!r} at {node_dir.relative_to(REPO_ROOT)}")
    print(f"  - implement the node in {node_dir.name}/{name}/{name}.py")
    print("  - add any real dependencies to package.xml")


if __name__ == "__main__":
    main()
