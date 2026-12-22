"""Generates the C++ header and Python module for the rover config from a TOML file.

Every top level table in the TOML file becomes a class:

* A table holding only values (``[robot]``) becomes a singleton class whose fields are
  constants (``RobotConfig::Robot::wheel_diameter`` / ``robot_config.Robot.wheel_diameter``).
* A table holding only sub tables (``[motor.front_left]``, ...) becomes a class group: a
  struct/dataclass describing one instance, an enum naming every instance, and the list of
  every instance (``RobotConfig::MotorList`` / ``robot_config.MotorConfigs``).

If a field starts with the name of its class followed by an underscore (``motor_type`` in
``[motor]``), the field's string values are turned into an enum named after the field
(``MotorType``) and the field takes that enum type in both languages.

Usage: toml.py CONFIG.toml [--cpp OUT.hpp] [--python OUT.py]
"""

import argparse
import keyword
import math
import os
import re
import sys
import tomllib
from typing import Any, cast, override

SPACES_PER_TAB = 4
TAB = " " * SPACES_PER_TAB

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# Words that can't be used as C++ identifiers
_CPP_KEYWORDS = frozenset(
    "alignas alignof and and_eq asm auto bitand bitor bool break case catch char char8_t \
    char16_t char32_t class compl concept const consteval constexpr constinit const_cast \
    continue co_await co_return co_yield decltype default delete do double dynamic_cast else \
    enum explicit export extern false float for friend goto if inline int long mutable \
    namespace new noexcept not not_eq nullptr operator or or_eq private protected public \
    register reinterpret_cast requires return short signed sizeof static static_assert \
    static_cast struct switch template this thread_local throw true try typedef typeid \
    typename union unsigned using virtual void volatile wchar_t while xor xor_eq".split()
)


class ConfigError(Exception):
    """The TOML file can't be turned into a config."""


def _snake_to_pascal(msg: str) -> str:
    return "".join(item.capitalize() for item in msg.split("_"))


def _wrap_in_quotes(msg: str) -> str:
    escaped = (
        msg.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return '"' + escaped + '"'


class Logger:
    """Prints generator messages to stderr, keeping stdout free for the generated header."""

    @staticmethod
    def warning(msg: str) -> None:
        """Print a warning."""
        print(f"[robot_config] warning: {msg}", file=sys.stderr)

    @staticmethod
    def error(msg: str) -> None:
        """Print an error."""
        print(f"[robot_config] error: {msg}", file=sys.stderr)

    @staticmethod
    def info(msg: str) -> None:
        """Print an informational message."""
        print(f"[robot_config] {msg}", file=sys.stderr)


def parse_file(filename: str) -> dict[str, Any] | None:
    """Load a TOML file, returning None (and logging why) if it is missing or invalid."""
    if not os.path.exists(filename):
        Logger.error(f"Toml file {filename} doesn't exist, process failed")
        return None
    try:
        with open(filename, "rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        Logger.error(f"Failed to decode toml config, please check: {e}")
    return None


def _subdict_count(obj: Any) -> int:
    if isinstance(obj, dict) and obj:
        table = cast("dict[str, Any]", obj)
        return 1 + _subdict_count(table[next(iter(table))])
    else:
        return 0


def _is_group(tml: dict[str, Any]) -> bool:
    """Return True if this class table holds instances (sub tables) instead of values."""
    return _subdict_count(tml) >= 2


def _is_enum_field(class_name: str, field: str) -> bool:
    return field.startswith(class_name + "_")


def _check_identifier(name: str, where: str) -> None:
    if not _IDENTIFIER.match(name) or keyword.iskeyword(name) or name in _CPP_KEYWORDS:
        raise ConfigError(
            f"{where}: '{name}' can't be used as a name in C++ and Python, "
            + "use letters, digits and underscores and avoid language keywords"
        )


def _value_type(value: Any, where: str) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ConfigError(f"{where}: inf and nan aren't supported")
        return "float"
    if isinstance(value, str):
        return "str"
    raise ConfigError(
        f"{where}: values of type '{type(value).__name__}' aren't supported, "
        + "use a bool, integer, float or string"
    )


def _merge_types(old: str, new: str, where: str) -> str:
    if old == new:
        return old
    # A field written as 9 in one instance and 9.0 in another is still a float
    if {old, new} == {"int", "float"}:
        return "float"
    raise ConfigError(f"{where}: field has type '{old}' in one instance and '{new}' in another")


def _get_field_types(tml: dict[str, Any]) -> dict[str, str]:
    item_objects: dict[str, str] = {}
    if _is_group(tml):
        for instance in tml:
            for field in tml[instance]:
                where = f"{instance}.{field}"
                t = _value_type(tml[instance][field], where)
                item_objects[field] = _merge_types(item_objects.get(field, t), t, where)
    else:
        for field in tml:
            item_objects[field] = _value_type(tml[field], field)
    return item_objects


def _get_optional_fields(tml: dict[str, Any]) -> set[str]:
    """Fields of a class group that are missing from at least one instance."""
    if not _is_group(tml):
        return set()
    fields = _get_field_types(tml)
    return {field for field in fields if any(field not in tml[i] for i in tml)}


def _get_enums(tml: dict[str, Any], class_name: str) -> dict[str, list[str]]:
    """Map each enum field of a class to its values, in the order they first appear."""
    instances = list(tml.values()) if _is_group(tml) else [tml]
    enums: dict[str, list[str]] = {}
    for instance in instances:
        for field, value in instance.items():
            if not _is_enum_field(class_name, field):
                continue
            if not isinstance(value, str):
                raise ConfigError(
                    f"{class_name}.{field}: fields starting with '{class_name}_' become enums, "
                    + "so their values must be strings"
                )
            _check_identifier(value, f"{class_name}.{field} enum value")
            values = enums.setdefault(field, [])
            if value not in values:
                values.append(value)
    return enums


class _NameRegistry:
    """Tracks every top level name the generators will write, to catch two things sharing one.

    Different parts of the TOML file can turn into the same generated name, for example:

        [motor_type]                  -> class MotorType
        [motor.front_left]
        motor_type = "ak_series"      -> enum MotorType

    Both would compile into two definitions of MotorType. Every name is claimed before it
    is generated, and claiming one that is already taken raises a ConfigError naming both
    owners, so the user gets a clear message instead of a compiler error in generated code.
    """

    def __init__(self) -> None:
        # Generated name -> the part of the TOML file that generates it (used in errors)
        self.__owners: dict[str, str] = {}

    def claim(self, name: str, owner: str) -> None:
        if name in self.__owners:
            raise ConfigError(
                f"{owner} generates the name '{name}', "
                + f"which is already generated by {self.__owners[name]}"
            )
        self.__owners[name] = owner


def _validate_class_shape(class_name: str, table: Any) -> None:
    """Check that a class is a non empty table holding only values or only sub tables."""
    if not isinstance(table, dict):
        raise ConfigError(
            f"'{class_name}' is a top level value, every value must be inside a [table]"
        )
    table = cast("dict[str, Any]", table)
    if not table:
        raise ConfigError(f"[{class_name}] is empty")

    sub_table_count = sum(isinstance(value, dict) for value in table.values())
    if 0 < sub_table_count < len(table):
        raise ConfigError(
            f"[{class_name}] mixes values and sub tables, "
            + "use either only values or only sub tables"
        )

    # Checked here because _is_group() can't recognise a group whose first instance is empty
    for instance, value in table.items():
        if isinstance(value, dict) and not value:
            raise ConfigError(f"[{class_name}.{instance}] is empty")


def _validate_class_names(class_name: str, table: dict[str, Any]) -> None:
    """Every class, instance and field name must be usable in C++ and Python."""
    _check_identifier(class_name, "class")

    if not _is_group(table):
        # Singleton: [robot] -> the keys are fields
        for field in table:
            _check_identifier(field, f"[{class_name}] field")
        return

    # Group: [motor.front_left] -> the keys are instances, and their keys are fields
    for instance, fields in table.items():
        _check_identifier(instance, f"[{class_name}] instance")
        for field, value in fields.items():
            if isinstance(value, dict):
                raise ConfigError(
                    f"[{class_name}.{instance}.{field}] is nested too deep, "
                    + "only [class] and [class.instance] tables are supported"
                )
            _check_identifier(field, f"[{class_name}.{instance}] field")


def _claim_class_names(names: _NameRegistry, class_name: str, table: dict[str, Any]) -> None:
    """Claim every name the generators write for this class (see _NameRegistry)."""
    owner = f"[{class_name}]"
    c_name = _snake_to_pascal(class_name)

    # The struct/dataclass itself: Motor / Robot
    names.claim(c_name, owner)
    if _is_group(table):
        names.claim(f"{c_name}Enum", owner)  # C++ enum naming each instance
        names.claim(f"{c_name}List", owner)  # C++ array of every instance
        names.claim(f"{c_name}Configs", owner)  # Python class holding every instance

    # One enum per enum field: motor_type -> MotorType
    for field in _get_enums(table, class_name):
        names.claim(_snake_to_pascal(field), f"enum field {class_name}.{field}")


def _validate(tml: dict[str, Any]) -> None:
    """Raise a ConfigError if the TOML file doesn't have the shape the generators expect.

    Running every check up front means the generators can assume the file is well formed.
    """
    names = _NameRegistry()
    for class_name, table in tml.items():
        _validate_class_shape(class_name, table)
        _validate_class_names(class_name, table)
        # Raises if a field's type is unsupported or differs between instances
        _get_field_types(table)
        _claim_class_names(names, class_name, table)


class CppFile:
    """The generated C++ header, read with str()."""

    def __init__(self, tml: dict[str, Any]) -> None:
        """Validate the parsed TOML and generate the header from it."""
        _validate(tml)
        self.__build_file = self.__generate_build(tml)

    def __py_to_cpp(self, msg: str) -> str:
        d: dict[str, str] = {
            "bool": "bool",
            "int": "int",
            "float": "double",
            "str": "std::string_view",
        }
        # Anything without a mapping (an enum name) is already a C++ type
        return d.get(msg, msg)

    def __enum_base(self, count: int) -> str:
        # Smallest type that holds every value, instead of the default int
        if count <= 2**8:
            return "std::uint8_t"
        if count <= 2**16:
            return "std::uint16_t"
        return "std::uint32_t"

    def __int_type(self, values: list[Any]) -> str:
        if all(-(2**31) <= v < 2**31 for v in values):
            return "int"
        return "std::int64_t"

    def __field_type(
        self, tml: dict[str, Any], class_name: str, field: str, field_type: str
    ) -> str:
        if _is_enum_field(class_name, field):
            return _snake_to_pascal(field)
        if field_type == "int":
            if _is_group(tml):
                values = [tml[i][field] for i in tml if field in tml[i]]
            else:
                values = [tml[field]]
            return self.__int_type(values)
        return self.__py_to_cpp(field_type)

    def __generate_fields(self, value: Any, class_name: str, field: str) -> str:
        if _is_enum_field(class_name, field):
            return f"{_snake_to_pascal(field)}::{value}"
        if isinstance(value, bool):
            return str(value).lower()
        elif isinstance(value, str):
            return _wrap_in_quotes(value)
        elif isinstance(value, float):
            return repr(value)
        else:
            return str(value)

    def __generate_enum(self, tml: dict[str, Any], class_name: str) -> list[str]:
        lines: list[str] = []
        for field, values in _get_enums(tml, class_name).items():
            e_name = _snake_to_pascal(field)
            lines.append(f"enum class {e_name} : {self.__enum_base(len(values))} {{")
            for i, value in enumerate(values):
                lines.append(f"{TAB}{value}" + (" = 0," if i == 0 else ","))
            lines.append("};")

            lines.append(f"constexpr std::string_view to_string({e_name} value) {{")
            names = ", ".join(_wrap_in_quotes(value) for value in values)
            lines.append(
                f"{TAB}constexpr std::array<std::string_view, {len(values)}> names{{{{{names}}}}};"
            )
            lines.append(f"{TAB}const auto index = static_cast<std::size_t>(value);")
            # Out of range only if someone casts an int to the enum, return "" rather than UB
            lines.append(
                f"{TAB}return index < names.size() ? names.at(index) : std::string_view{{}};"
            )
            lines.append("}")
            lines.append("")
        return lines

    def __generate_class_group(self, tml: dict[str, Any], class_name: str) -> list[str]:
        c_name = _snake_to_pascal(class_name)
        lines: list[str] = []
        fields: dict[str, str] = _get_field_types(tml)
        optional = _get_optional_fields(tml)

        lines.append(f"struct {c_name} {{")
        for field, value in fields.items():
            cpp_type = self.__field_type(tml, class_name, field, value)
            if field in optional:
                # An optional is already empty by default, so it gets no {} initializer
                lines.append(f"{TAB}std::optional<{cpp_type}> {field};")
            else:
                lines.append(f"{TAB}{cpp_type} {field}{{}};")
        lines.append("};")
        lines.append("")

        lines.append(f"enum class {c_name}Enum : {self.__enum_base(len(tml))} {{")
        for i, instance in enumerate(tml.keys()):
            lines.append(f"{TAB}{instance}" + (" = 0," if i == 0 else ","))
        lines.append("};")
        lines.append("")

        # Next the array, indexed by the enum above. Positional init keeps this valid C++17.
        lines.append(f"inline constexpr std::array<{c_name}, {len(tml)}> {c_name}List{{{{")
        for instance in tml:
            values: list[str] = []
            for field in fields:
                if field in tml[instance]:
                    values.append(self.__generate_fields(tml[instance][field], class_name, field))
                else:
                    values.append("std::nullopt")
            lines.append(f"{TAB}{c_name}{{{', '.join(values)}}},  // {instance}")
        lines.append("}};")
        lines.append("")

        lines.append(f"constexpr const {c_name}& get({c_name}Enum id) {{")
        # .at(): an out of range id fails to compile in constexpr code and throws at runtime
        lines.append(f"{TAB}return {c_name}List.at(static_cast<std::size_t>(id));")
        lines.append("}")
        lines.append("")
        return lines

    def __generate_singleton_class(self, tml: dict[str, Any], class_name: str) -> list[str]:
        c_name = _snake_to_pascal(class_name)
        lines: list[str] = []
        fields: dict[str, str] = _get_field_types(tml)
        lines.append(f"class {c_name} final {{")
        lines.append("public:")
        lines.append(f"{TAB}{c_name}() = delete;")
        for item, item_type in fields.items():
            lines.append(
                (
                    f"{TAB}static constexpr "
                    + f"{self.__field_type(tml, class_name, item, item_type)} {item}"
                    + f"{{{self.__generate_fields(tml[item], class_name, item)}}};"
                )
            )

        lines.append("};")
        lines.append("")
        return lines

    def __generate_class(self, tml: dict[str, Any], class_name: str) -> list[str]:
        lines = self.__generate_enum(tml[class_name], class_name)
        if _is_group(tml[class_name]):
            lines.extend(self.__generate_class_group(tml[class_name], class_name))
        else:
            lines.extend(self.__generate_singleton_class(tml[class_name], class_name))
        return lines

    def __generate_build(self, tml: dict[str, Any]) -> str:
        lines: list[str] = []
        lines.append("// Generated by robot_config from robot.toml, do not edit.")
        # No double underscore: C++ reserves any name containing one for the compiler
        lines.append("#ifndef ROBOT_CONFIG_HPP_")
        lines.append("#define ROBOT_CONFIG_HPP_")
        lines.append("")
        for header in ("array", "cstddef", "cstdint", "optional", "string_view"):
            lines.append(f"#include <{header}>")
        lines.append("")
        lines.append("namespace RobotConfig {")
        lines.append("")
        for c in tml.keys():
            lines.extend(self.__generate_class(tml, c))

        lines.append("}  // namespace RobotConfig")
        lines.append("")
        lines.append("#endif  // ROBOT_CONFIG_HPP_")
        return "\n".join(lines) + "\n"

    @override
    def __str__(self) -> str:
        """Return the generated header."""
        return self.__build_file


class PythonFile:
    """The generated Python module, read with str()."""

    def __init__(self, tml: dict[str, Any]) -> None:
        """Validate the parsed TOML and generate the module from it."""
        _validate(tml)
        self.__file_str = self._generate_build(tml)

    def __field_type(self, class_name: str, field: str, field_type: str) -> str:
        if _is_enum_field(class_name, field):
            return _snake_to_pascal(field)
        return field_type

    def __generate_value(self, value: Any, class_name: str, field: str) -> str:
        if _is_enum_field(class_name, field):
            return f"{_snake_to_pascal(field)}.{str(value).upper()}"
        if isinstance(value, str):
            return _wrap_in_quotes(value)
        return repr(value)

    def __generate_enum(self, tml: dict[str, Any], class_name: str) -> list[str]:
        lines: list[str] = []
        for field, values in _get_enums(tml, class_name).items():
            lines.append(f"class {_snake_to_pascal(field)}(Enum):")
            for value in values:
                lines.append(f"{TAB}{value.upper()} = {_wrap_in_quotes(value)}")
            lines.append("")
            lines.append("")
        return lines

    def __generate_singleton_class(
        self, tml: dict[str, Any], class_name: str, fields: dict[str, str]
    ) -> list[str]:
        lines: list[str] = []
        lines.append(f"class {_snake_to_pascal(class_name)}:")
        for field, field_type in fields.items():
            lines.append(
                f"{TAB}{field}: Final[{self.__field_type(class_name, field, field_type)}] = "
                + f"{self.__generate_value(tml[field], class_name, field)}"
            )
        return lines

    def __generate_class_group(
        self, tml: dict[str, Any], class_name: str, fields: dict[str, str]
    ) -> list[str]:
        lines: list[str] = []
        c_name = _snake_to_pascal(class_name)
        optional = _get_optional_fields(tml)

        lines.append("@dataclass(frozen=True)")
        lines.append(f"class {c_name}:")
        # Dataclass fields with defaults must come after the ones without
        for field, field_type in fields.items():
            if field not in optional:
                lines.append(f"{TAB}{field}: {self.__field_type(class_name, field, field_type)}")
        for field, field_type in fields.items():
            if field in optional:
                py_type = self.__field_type(class_name, field, field_type)
                lines.append(f"{TAB}{field}: {py_type} | None = None")
        lines.append("")
        lines.append("")

        # Next generate the 'class_name' configs class and then fill it with completed configs
        lines.append(f"class {c_name}Configs:")
        for instance in tml:
            args = ", ".join(
                f"{field}={self.__generate_value(value, class_name, field)}"
                for field, value in tml[instance].items()
            )
            lines.append(f"{TAB}{str(instance).upper()}: Final[{c_name}] = {c_name}({args})")
        return lines

    def _generate_class_def(self, tml: dict[str, Any], class_name: str) -> list[str]:
        fields = _get_field_types(tml[class_name])
        lines: list[str] = self.__generate_enum(tml[class_name], class_name)
        if _is_group(tml[class_name]):
            lines.extend(self.__generate_class_group(tml[class_name], class_name, fields))
        else:
            lines.extend(self.__generate_singleton_class(tml[class_name], class_name, fields))
        lines.append("")
        lines.append("")
        return lines

    def _generate_build(self, tml: dict[str, Any]) -> str:
        lines: list[str] = []
        lines.append('"""Generated by robot_config from robot.toml, do not edit."""')
        lines.append("")
        lines.append("from dataclasses import dataclass")
        lines.append("from enum import Enum")
        lines.append("from typing import Final")
        lines.append("")
        lines.append("")
        for class_name in tml.keys():
            lines.extend(self._generate_class_def(tml, class_name))

        return "\n".join(lines).rstrip() + "\n"

    @override
    def __str__(self) -> str:
        """Return the generated module."""
        return self.__file_str


def _write_if_changed(path: str, contents: str) -> None:
    # Leaving an unchanged file alone keeps its timestamp, so dependents don't rebuild
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            if f.read() == contents:
                return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(contents)


def main() -> None:
    """Command line entry point, run by CMake at configure time."""
    parser = argparse.ArgumentParser(
        description="Generate the robot config C++ header and Python module from a toml file"
    )
    parser.add_argument("toml_file", help="robot config toml file")
    parser.add_argument("--cpp", metavar="OUT.hpp", help="where to write the C++ header")
    parser.add_argument("--python", metavar="OUT.py", help="where to write the Python module")
    args = parser.parse_args()

    d = parse_file(args.toml_file)
    if d is None:
        raise RuntimeError(
            f"Toml parser failed to parse the provided file {args.toml_file}. "
            + "Please make sure that file exists"
        )

    try:
        cpp = str(CppFile(d))
        python = str(PythonFile(d))
    except ConfigError as e:
        Logger.error(f"{args.toml_file}: {e}")
        sys.exit(1)

    if args.cpp is None and args.python is None:
        print(cpp, end="")
    if args.cpp is not None:
        _write_if_changed(args.cpp, cpp)
    if args.python is not None:
        _write_if_changed(args.python, python)


if __name__ == "__main__":
    main()
