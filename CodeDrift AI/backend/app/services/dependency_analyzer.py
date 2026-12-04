import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET


PROPERTY_PATTERN = re.compile(r"\$\{([^}]+)\}")


def analyze_dependencies(repo_path, project_type):

    if project_type == "Python":
        return analyze_python_dependencies(repo_path)

    if project_type == "Java / Maven":
        return analyze_maven_dependencies(repo_path)

    return []


# --------------------------------------------------
# Generate Maven Effective POM
# --------------------------------------------------

def generate_effective_pom(repo_path):

    repo_path = os.path.abspath(repo_path)

    pom_path = os.path.join(repo_path, "pom.xml")

    if not os.path.isfile(pom_path):
        return None

    temp_directory = tempfile.mkdtemp(prefix="codedrift_")

    effective_pom_path = os.path.join(
        temp_directory,
        "effective-pom.xml"
    )

    try:

        if os.name == "nt":

            wrapper = os.path.join(repo_path, "mvnw.cmd")

            if os.path.isfile(wrapper):
                command = [
                    "cmd", "/c", wrapper
                ]
            elif shutil.which("mvn"):
                command = ["cmd", "/c", "mvn"]
            else:
                print("Maven executable was not found.")
                return None

        else:

            wrapper = os.path.join(repo_path, "mvnw")

            if os.path.isfile(wrapper):
                command = [wrapper]
            elif shutil.which("mvn"):
                command = ["mvn"]
            else:
                print("Maven executable was not found.")
                return None

        command.extend([
            "-f",
            pom_path,
            "help:effective-pom",
            f"-Doutput={effective_pom_path}"
        ])

        result = subprocess.run(
            command,
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=120
        )

        if result.returncode != 0:

            print("Maven effective POM generation failed:")
            print(result.stderr)

            return None

        if os.path.isfile(effective_pom_path):
            return effective_pom_path

    except subprocess.TimeoutExpired:

        print("Maven effective POM generation timed out.")

    except (OSError, subprocess.SubprocessError) as error:

        print(f"Maven execution failed: {error}")

    return None


# --------------------------------------------------
# Python Dependency Analyzer
# --------------------------------------------------

def analyze_python_dependencies(repo_path):

    file_path = os.path.join(
        repo_path,
        "requirements.txt"
    )

    if not os.path.isfile(file_path):
        return []

    dependencies = []

    pattern = re.compile(
        r"^([A-Za-z0-9_.-]+)"
        r"(?:\[[^\]]+\])?"
        r"\s*"
        r"(?:(==|===|~=|>=|<=|!=|>|<)\s*([^;\s]+))?"
    )

    try:

        with open(
            file_path,
            "r",
            encoding="utf-8"
        ) as file:

            for line in file:

                line = line.strip()

                if not line or line.startswith("#"):
                    continue

                # Ignore pip options and editable installs
                if line.startswith(("-", "--")):
                    continue

                # Remove inline comments
                line = re.split(r"\s+#", line, maxsplit=1)[0].strip()

                match = pattern.match(line)

                if not match:
                    continue

                dependencies.append({
                    "name": match.group(1),
                    "version": match.group(3),
                    "version_operator": match.group(2)
                })

    except (OSError, UnicodeDecodeError) as error:

        print(f"Could not read requirements.txt: {error}")

    return dependencies


# --------------------------------------------------
# Maven XML Helpers
# --------------------------------------------------

def get_namespace(root):

    if root.tag.startswith("{"):
        return root.tag.split("}")[0].lstrip("{")

    return ""


def get_tag(namespace_uri, name):

    if namespace_uri:
        return f"{{{namespace_uri}}}{name}"

    return name


def get_child_text(element, name, namespace_uri):

    child = element.find(
        get_tag(namespace_uri, name)
    )

    if child is None or child.text is None:
        return None

    return child.text.strip()


# --------------------------------------------------
# Resolve Maven Properties
# --------------------------------------------------

def resolve_maven_properties(value, properties):

    if value is None:
        return None

    resolved = value

    for _ in range(10):

        matches = list(
            PROPERTY_PATTERN.finditer(resolved)
        )

        if not matches:
            break

        previous = resolved

        for match in matches:

            property_name = match.group(1)

            if property_name in properties:

                resolved = resolved.replace(
                    match.group(0),
                    properties[property_name]
                )

        if previous == resolved:
            break

    return resolved


# --------------------------------------------------
# Original Maven POM Analyzer
# --------------------------------------------------

def analyze_maven_dependencies_original(repo_path):

    pom_path = os.path.join(
        repo_path,
        "pom.xml"
    )

    if not os.path.isfile(pom_path):
        return []

    try:

        tree = ET.parse(pom_path)
        root = tree.getroot()

    except (ET.ParseError, OSError) as error:

        print(f"Could not parse Maven pom.xml: {error}")
        return []

    namespace_uri = get_namespace(root)

    properties = {}

    properties_element = root.find(
        get_tag(namespace_uri, "properties")
    )

    if properties_element is not None:

        for property_element in properties_element:

            property_name = property_element.tag.split("}")[-1]

            if property_element.text:

                properties[property_name] = (
                    property_element.text.strip()
                )

    # Read dependencyManagement versions

    managed_versions = {}

    dependency_management = root.find(
        get_tag(namespace_uri, "dependencyManagement")
    )

    if dependency_management is not None:

        managed_dependencies = dependency_management.find(
            get_tag(namespace_uri, "dependencies")
        )

        if managed_dependencies is not None:

            for dependency in managed_dependencies.findall(
                get_tag(namespace_uri, "dependency")
            ):

                group_id = resolve_maven_properties(
                    get_child_text(
                        dependency,
                        "groupId",
                        namespace_uri
                    ),
                    properties
                )

                artifact_id = resolve_maven_properties(
                    get_child_text(
                        dependency,
                        "artifactId",
                        namespace_uri
                    ),
                    properties
                )

                version = resolve_maven_properties(
                    get_child_text(
                        dependency,
                        "version",
                        namespace_uri
                    ),
                    properties
                )

                if group_id and artifact_id and version:

                    managed_versions[
                        (group_id, artifact_id)
                    ] = version

    dependencies_element = root.find(
        get_tag(namespace_uri, "dependencies")
    )

    if dependencies_element is None:
        return []

    dependencies = []

    for dependency in dependencies_element.findall(
        get_tag(namespace_uri, "dependency")
    ):

        group_id = resolve_maven_properties(
            get_child_text(
                dependency,
                "groupId",
                namespace_uri
            ),
            properties
        )

        artifact_id = resolve_maven_properties(
            get_child_text(
                dependency,
                "artifactId",
                namespace_uri
            ),
            properties
        )

        raw_version = get_child_text(
            dependency,
            "version",
            namespace_uri
        )

        version = resolve_maven_properties(
            raw_version,
            properties
        )

        if not version and group_id and artifact_id:

            version = managed_versions.get(
                (group_id, artifact_id)
            )

        if not group_id or not artifact_id:
            continue

        dependencies.append({

            "group_id": group_id,

            "artifact_id": artifact_id,

            "version": version,

            "version_source": (
                "direct"
                if raw_version is not None
                else (
                    "dependency_management"
                    if version is not None
                    else "unresolved"
                )
            )

        })

    return dependencies


# --------------------------------------------------
# Parse Maven Effective POM
# --------------------------------------------------

def parse_effective_pom(effective_pom_path):

    try:

        tree = ET.parse(effective_pom_path)
        root = tree.getroot()

    except (ET.ParseError, OSError) as error:

        print(f"Could not parse effective POM: {error}")
        return []

    namespace_uri = get_namespace(root)

    dependencies_element = root.find(
        get_tag(namespace_uri, "dependencies")
    )

    if dependencies_element is None:
        return []

    dependencies = []
    seen = set()

    for dependency in dependencies_element.findall(
        get_tag(namespace_uri, "dependency")
    ):

        group_id = get_child_text(
            dependency,
            "groupId",
            namespace_uri
        )

        artifact_id = get_child_text(
            dependency,
            "artifactId",
            namespace_uri
        )

        version = get_child_text(
            dependency,
            "version",
            namespace_uri
        )

        if not group_id or not artifact_id:
            continue

        key = (group_id, artifact_id)

        if key in seen:
            continue

        seen.add(key)

        dependencies.append({

            "group_id": group_id,

            "artifact_id": artifact_id,

            "version": version,

            "version_source": "effective_pom"

        })

    return dependencies


# --------------------------------------------------
# Maven Dependency Analyzer
# --------------------------------------------------

def analyze_maven_dependencies(repo_path):

    pom_path = os.path.join(
        repo_path,
        "pom.xml"
    )

    if not os.path.isfile(pom_path):
        return []

    effective_pom_path = generate_effective_pom(
        repo_path
    )

    if effective_pom_path:

        try:

            dependencies = parse_effective_pom(
                effective_pom_path
            )

            if dependencies:
                return dependencies

        finally:

            # Remove temporary generated files
            shutil.rmtree(
                os.path.dirname(effective_pom_path),
                ignore_errors=True
            )

    print("Falling back to original pom.xml")

    return analyze_maven_dependencies_original(
        repo_path
    )