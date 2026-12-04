import json
import os
import re

from app.services.api_verifier import verify_api_change


from app.services.risk_analyzer import analyze_risks


DATA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "data",
    "breaking_changes.json"
)


IGNORED_DIRECTORIES = {
    ".git",
    "target",
    "build",
    "out",
    ".venv",
    "venv",
    "node_modules"
}


# --------------------------------------------------
# Load Breaking Change Rules
# --------------------------------------------------

def load_breaking_changes():

    with open(
        DATA_PATH,
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)["changes"]


# --------------------------------------------------
# Remove Comments And Strings
# --------------------------------------------------

def mask_java_non_code(source):

    result = list(source)

    i = 0
    length = len(source)

    state = "code"

    while i < length:

        current = source[i]

        next_char = (
            source[i + 1]
            if i + 1 < length
            else ""
        )

        if state == "code":

            if current == "/" and next_char == "/":

                result[i] = " "
                result[i + 1] = " "

                state = "line_comment"
                i += 2
                continue

            if current == "/" and next_char == "*":

                result[i] = " "
                result[i + 1] = " "

                state = "block_comment"
                i += 2
                continue

            if source[i:i + 3] == '"""':

                result[i:i + 3] = [" ", " ", " "]

                state = "text_block"
                i += 3
                continue

            if current == '"':
                result[i] = " "
                state = "string"

            elif current == "'":
                result[i] = " "
                state = "character"

        elif state == "line_comment":

            if current == "\n":
                state = "code"
            else:
                result[i] = " "

        elif state == "block_comment":

            if current == "*" and next_char == "/":

                result[i] = " "
                result[i + 1] = " "

                state = "code"
                i += 2
                continue

            if current != "\n":
                result[i] = " "

        elif state == "string":

            if current == "\\":

                result[i] = " "

                if i + 1 < length:
                    result[i + 1] = " "

                i += 2
                continue

            if current == '"':
                state = "code"

            result[i] = " "

        elif state == "character":

            if current == "\\":

                result[i] = " "

                if i + 1 < length:
                    result[i + 1] = " "

                i += 2
                continue

            if current == "'":
                state = "code"

            result[i] = " "

        elif state == "text_block":

            if source[i:i + 3] == '"""':

                result[i:i + 3] = [" ", " ", " "]

                state = "code"
                i += 3
                continue

            if current != "\n":
                result[i] = " "

        i += 1

    return "".join(result)


# --------------------------------------------------
# Find Java Method Calls
# --------------------------------------------------

def find_method_calls(source, method):

    code = mask_java_non_code(source)

    # Supports:
    # user.getName()
    # this.getName()
    # getUser().getName()
    # array[0].getName()

    pattern = re.compile(
        rf"(?<![\w$])"
        rf"(?:[\w$]+|\)|\])"
        rf"\s*\.\s*"
        rf"{re.escape(method)}"
        rf"\s*\("
    )

    return list(
        re.finditer(pattern, code)
    )


# --------------------------------------------------
# Detect Breaking Changes
# --------------------------------------------------

def detect_breaking_changes(
    repo_path,
    library,
    old_version,
    new_version
):

    changes = load_breaking_changes()

    matching_changes = [

        change for change in changes

        if change["library"] == library

        and change["old_version"] == old_version

        and change["new_version"] == new_version

    ]

    findings = []

    seen_findings = set()

    for root, directories, filenames in os.walk(repo_path):

        directories[:] = [

            directory for directory in directories

            if directory not in IGNORED_DIRECTORIES

        ]

        for filename in filenames:

            if not filename.endswith(".java"):
                continue

            file_path = os.path.join(
                root,
                filename
            )

            try:

                with open(
                    file_path,
                    "r",
                    encoding="utf-8"
                ) as file:

                    source = file.read()

            except (OSError, UnicodeDecodeError):

                continue

            relative_path = os.path.relpath(
                file_path,
                repo_path
            )

            for change in matching_changes:

                method = change["method"]

                matches = find_method_calls(
                    source,
                    method
                )

                for match in matches:

                    line_number = (
                        source.count("\n", 0, match.start()) + 1
                    )

                    finding_key = (

                        relative_path,

                        line_number,

                        method,

                        change["change_type"],

                        change["replacement"]

                    )

                    if finding_key in seen_findings:
                        continue

                    seen_findings.add(finding_key)

                    findings.append({

                        "file": relative_path,

                        "line": line_number,

                        "method": method,

                        "replacement": change["replacement"],

                        "change_type": change["change_type"],

                        "description": change["description"],

                        "source_type": change.get(
                            "source_type",
                            "mock_rule"
                        ),

                        "verified": change.get(
                            "verified",
                            False
                        )

                    })
                    


    return analyze_risks(findings)

# --------------------------------------------------
# REAL API BREAKING CHANGE DETECTION
# --------------------------------------------------

def detect_verified_api_changes(
    repo_path,
    group_id,
    artifact_id,
    old_version,
    new_version
):
    """
    Compare actual Maven APIs and verify whether
    the scanned repository uses affected APIs.
    """

    # 1. Compare actual Maven library versions
    api_changes = verify_api_change(
        group_id,
        artifact_id,
        old_version,
        new_version
    )

    verified_findings = []

    # 2. Collect Java repository files
    java_files = []

    for root, directories, filenames in os.walk(repo_path):

        directories[:] = [
            directory
            for directory in directories
            if directory not in IGNORED_DIRECTORIES
        ]

        for filename in filenames:

            if filename.endswith(".java"):

                java_files.append(
                    os.path.join(root, filename)
                )

    # 3. Check each detected API change
    for change in api_changes:

        finding = dict(change)

        method = change.get("method")
        class_name = change.get("class", "")

        usage_evidence = []

        # ------------------------------------------
        # METHOD USAGE VERIFICATION
        # ------------------------------------------

        if method:

            for file_path in java_files:

                try:

                    with open(
                        file_path,
                        "r",
                        encoding="utf-8"
                    ) as file:

                        source = file.read()

                except (OSError, UnicodeDecodeError):

                    continue

                matches = find_method_calls(
                    source,
                    method
                )

                relative_path = os.path.relpath(
                    file_path,
                    repo_path
                )

                for match in matches:

                    line_number = (
                        source.count(
                            "\n",
                            0,
                            match.start()
                        ) + 1
                    )

                    usage_evidence.append({

                        "file": relative_path,

                        "line": line_number,

                        "method": method

                    })

        # ------------------------------------------
        # CLASS USAGE VERIFICATION
        # ------------------------------------------

        elif change.get("change_type") == "class_removed":

            simple_class_name = class_name.split(".")[-1]

            class_pattern = re.compile(
                rf"\b{re.escape(simple_class_name)}\b"
            )

            for file_path in java_files:

                try:

                    with open(
                        file_path,
                        "r",
                        encoding="utf-8"
                    ) as file:

                        source = file.read()

                except (OSError, UnicodeDecodeError):

                    continue

                code = mask_java_non_code(source)

                matches = class_pattern.finditer(code)

                relative_path = os.path.relpath(
                    file_path,
                    repo_path
                )

                for match in matches:

                    line_number = (
                        source.count(
                            "\n",
                            0,
                            match.start()
                        ) + 1
                    )

                    usage_evidence.append({

                        "file": relative_path,

                        "line": line_number,

                        "class": simple_class_name

                    })

        # ------------------------------------------
        # BUILD FINAL FINDING
        # ------------------------------------------

        finding.update({

            "library": artifact_id,

            "group_id": group_id,

            "artifact_id": artifact_id,

            "old_version": old_version,

            "new_version": new_version,

            "api_verified": True,

            "usage_verified": len(usage_evidence) > 0,

            "usage_evidence": usage_evidence,

            "source_type": "api_comparison",

            "verified": True

        })

        verified_findings.append(finding)

    return verified_findings