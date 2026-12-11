import os
import sys
import tomllib
from typing import Any, override


SPACES_PER_TAB = 4


def _snake_to_camel(msg: str) -> str:
    return msg.split("_")[0] + "".join(item.capitalize() for item in msg.split("_")[1:])


def _snake_to_pascal(msg: str) -> str:
    return "".join(item.capitalize() for item in msg.split("_"))


def _wrap_in_quotes(msg: str) -> str:
    return '"' + msg + '"'


class Logger:
    @staticmethod
    def warning(msg: str) -> None:
        pass

    @staticmethod
    def error(msg: str) -> None:
        pass

    @staticmethod
    def info(msg: str) -> None:
        pass


def parse_file(filename: str) -> dict[str, Any] | None:
    if not os.path.exists(filename):
        Logger.error(f"Toml file doesn't exist, process failed")
    try:
        with open(filename, "rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError:
        Logger.error("Failed to decode toml config, please check")
    return None


def _subdict_count(obj: dict[str, Any] | Any) -> int:
    if isinstance(obj, dict):
        return 1 + _subdict_count(obj[next(iter(obj))])
    else:
        return 0


def _get_field_types(tml: dict[str, Any], class_name: str) -> dict[str, str]:

    item_objects: dict[str, str] = {}
    if _subdict_count(tml[class_name]) >= 2:
        for instance in tml[class_name]:
            for field in tml[class_name][instance]:
                item_objects[field] = type(tml[class_name][instance][field]).__name__
    else:
        for field in tml[class_name]:
            item_objects[field] = type(tml[class_name][field]).__name__
    return item_objects


class CppFile:
    def __init__(self, tml: dict[str, Any]) -> None:
        self.__build_file = self.__generate_build(tml)

    def __py_to_cpp(self, msg: str) -> str:
        d: dict[str, str] = {
            "int": "int",
            "float": "double",
            "str": "std::string",
            "list": "std::vector",
            "dict": "std::map",
            "tuple": "std::tuple",
            "set": "std::set",
            "NoneType": "void",
            "bytes": "std::vector<uint8_t>",
            "datetime": "std::chrono::system_clock::time_point",
        }
        try:
            return d[msg]
        except KeyError as _:
            return msg

    def __generate_fields(self, value: Any) -> str:
        # Only strings and bools really need to be touched
        if isinstance(value, bool):
            return str(value).lower()
        elif isinstance(value, str):
            return f'"{value!s}"'
        else:
            return str(value)

    def __generate_class_group(self, tml: dict[str, Any], class_name: str):
        c_name = _snake_to_pascal(class_name)
        lines: list[str] = []
        item_objects: dict[str, str] = _get_field_types(tml, class_name)

        # Implement struct defs here
        lines.append(f"struct {c_name} {{")
        for field, value in item_objects.items():
            lines.append(f"{self.__py_to_cpp(value)} {field}{{}};")
        lines.append("};")

        # Next implement the enum
        lines.append(f"enum class {c_name}Enum {{")
        line = ""
        for i, instance in enumerate(tml[class_name].keys()):
            if i == 0:
                line += f"{instance} = 0"
            else:
                line += f",{instance}"
        line += "};"
        lines.append(line)

        # Next the array
        lines.append(f"const {c_name} {c_name}List[{len(tml[class_name])}] {{")
        for instance in tml[class_name]:
            line = f"{c_name}{{"
            for field in item_objects.keys():
                try:
                    line += (
                        f".{field} = {self.__generate_fields(tml[class_name][instance][field])},"
                    )
                except Exception as _:
                    pass
            line = line[:-1]
            line += "},"
        line = line[:-1]
        line += "};"
        lines.append(line)
        return lines

    def __generate_singleton_class(self, tml: dict[str, Any], class_name: str) -> list[str]:
        c_name = _snake_to_pascal(class_name)
        lines: list[str] = []
        lines.append(f"class {c_name} final {{\npublic:")
        for item in tml[class_name]:
            lines.append(
                (
                    f"static inline const "
                    f"{self.__py_to_cpp(type(tml[class_name][item]).__name__)} {item}"
                    f"{{{self.__generate_fields(tml[class_name][item])}}};"
                )
            )

        lines.append("};")
        return lines

    def __generate_class(self, tml: dict[str, Any], class_name: str) -> list[str]:
        # Atleast 2 subdictionaries means there are multiple objects in a subobject which means
        # Multiple objects, so a list needs to be generated
        c_name = _snake_to_pascal(class_name)
        if _subdict_count(tml[class_name]) >= 2:
            lines = self.__generate_class_group(tml, class_name)
        else:
            lines = self.__generate_singleton_class(tml, class_name)
        return lines

    def __generate_build(self, tml: dict[str, Any]) -> str:
        lines: list[str] = []
        lines.append(
            f"#ifndef _ROBOT_CONFIG\n#define _ROBOT_CONFIG\n#include <string>\nnamespace RobotConfig {{"
        )
        for c in tml.keys():
            lines.extend(self.__generate_class(tml, c))

        lines.append(f"}};\n#endif")
        return "\n".join(lines)

    @override
    def __str__(self) -> str:
        return self.__build_file


class PythonFile:
    def __init__(self, tml: dict[str, str | int | float | bool | dict[str, Any]]) -> None:
        self.__file_str = self._generate_build(tml)

    def __generate_singleton_class(
        self, tml: dict[str, Any], class_name: str, fields: dict[str, str]
    ) -> list[str]:
        lines: list[str] = []
        for field, field_type in fields.items():
            lines.append(
                f"    {field}: {field_type} = {
                    (
                        _wrap_in_quotes(tml[class_name][field])
                        if isinstance(tml[class_name][field], str)
                        else tml[class_name][field]
                    )
                }"
            )
        return lines

    def __generate_class_group(
        self, tml: dict[str, Any], class_name: str, fields: dict[str, str]
    ) -> list[str]:
        lines: list[str] = []
        c_name = _snake_to_pascal(class_name)
        for field, field_type in fields.items():
            lines.append(f"    {field}: {field_type} | None = None")
        # Next generate the 'class_name' configs class and then fill it with completed configs
        lines.append(f"class {c_name}Configs:")
        for instance in tml[class_name]:
            line = f"    {str(instance).upper()}: {c_name} = {c_name}("
            for field in tml[class_name][instance]:
                if isinstance(tml[class_name][instance][field], str):
                    line += f"{field}={_wrap_in_quotes(tml[class_name][instance][field])},"
                else:
                    line += f"{field}={tml[class_name][instance][field]},"

            line = line[:-1]
            line += ")"
            lines.append(line)
        return lines

    def _generate_class_def(self, tml: dict[str, Any], class_name: str) -> list[str]:
        fields = _get_field_types(tml, class_name)
        c_name = _snake_to_pascal(class_name)
        lines: list[str] = []
        lines.append("@dataclass(frozen=True)")
        lines.append(f"class {c_name}:")
        if _subdict_count(tml[class_name]) < 2:
            lines.extend(self.__generate_singleton_class(tml, class_name, fields))
        else:
            lines.extend(self.__generate_class_group(tml, class_name, fields))

        return lines

    def _generate_build(self, tml: dict[str, Any]) -> str:
        lines: list[str] = []

        lines.append(f"from dataclasses import dataclass")
        class_defs: list[str] = []
        for class_name in tml.keys():
            class_defs.extend(self._generate_class_def(tml, class_name))

        return "\n".join(class_defs)

    @override
    def __str__(self) -> str:
        return self.__file_str


def main() -> None:
    toml_file = sys.argv[1]
    d = parse_file(toml_file)
    if d is None:
        raise RuntimeError(
            f"Toml parser failed to parse the provided file {toml_file}. Please make sure that file exists"
        )
    cpp_file = CppFile(d)
    print(str(cpp_file))
    print()
    print()
    print()
    print()
    python_file = PythonFile(tml=d)
    print(str(python_file))


if __name__ == "__main__":
    main()
