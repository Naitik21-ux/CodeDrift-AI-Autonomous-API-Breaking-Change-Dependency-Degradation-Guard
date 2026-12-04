import os
import re
import shutil
import subprocess
import urllib.request
import zipfile

from pathlib import Path


# ==================================================
# CONFIGURATION
# ==================================================

MAVEN_CENTRAL_URL = "https://repo.maven.apache.org/maven2"

CACHE_DIRECTORY = (
    Path(__file__).resolve().parents[2]
    / ".cache"
    / "maven"
)

BATCH_SIZE = 20
JAVAP_TIMEOUT = 60


class ApiVerificationError(Exception):
    """Raised when API verification fails."""
    pass


# ==================================================
# DOWNLOAD MAVEN ARTIFACT
# ==================================================

def download_maven_artifact(group_id, artifact_id, version):
    """
    Download a Maven JAR from Maven Central.
    Reuse cached JAR files whenever possible.
    """

    if not all([group_id, artifact_id, version]):
        raise ApiVerificationError(
            "Group ID, Artifact ID and version are required."
        )

    # Validate Maven coordinates
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", group_id):
        raise ApiVerificationError("Invalid Maven group ID.")

    if not re.fullmatch(r"[A-Za-z0-9_.-]+", artifact_id):
        raise ApiVerificationError("Invalid Maven artifact ID.")

    if not re.fullmatch(r"[A-Za-z0-9_.+-]+", version):
        raise ApiVerificationError("Invalid Maven version.")

    CACHE_DIRECTORY.mkdir(
        parents=True,
        exist_ok=True
    )

    jar_name = f"{artifact_id}-{version}.jar"

    jar_path = (
        CACHE_DIRECTORY
        / group_id.replace(".", os.sep)
        / artifact_id
        / version
        / jar_name
    )

    # Reuse cached artifact
    if jar_path.is_file() and zipfile.is_zipfile(jar_path):
        return jar_path

    jar_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    download_url = (
        f"{MAVEN_CENTRAL_URL}/"
        f"{group_id.replace('.', '/')}/"
        f"{artifact_id}/"
        f"{version}/"
        f"{jar_name}"
    )

    temporary_path = jar_path.with_suffix(".jar.tmp")

    try:

        request = urllib.request.Request(
            download_url,
            headers={
                "User-Agent": "CodeDrift-AI/0.2"
            }
        )

        with urllib.request.urlopen(
            request,
            timeout=30
        ) as response:

            with open(temporary_path, "wb") as file:

                shutil.copyfileobj(
                    response,
                    file
                )

        if not zipfile.is_zipfile(temporary_path):
            raise ApiVerificationError(
                "Downloaded artifact is not a valid JAR."
            )

        temporary_path.replace(jar_path)

        return jar_path

    except Exception as error:

        temporary_path.unlink(missing_ok=True)

        raise ApiVerificationError(
            f"Could not download {artifact_id}:{version}: {error}"
        ) from error


# ==================================================
# EXTRACT CLASS NAMES FROM JAR
# ==================================================

def get_jar_classes(jar_path):
    """
    Extract class names from a JAR file.
    """

    classes = []

    try:

        with zipfile.ZipFile(jar_path, "r") as jar:

            for filename in jar.namelist():

                if not filename.endswith(".class"):
                    continue

                if filename.startswith("META-INF/"):
                    continue

                class_name = filename[:-6].replace("/", ".")

                if class_name.endswith(
                    ("module-info", "package-info")
                ):
                    continue

                classes.append(class_name)

    except (OSError, zipfile.BadZipFile) as error:

        raise ApiVerificationError(
            f"Could not inspect JAR: {error}"
        ) from error

    return classes


# ==================================================
# JAVAP PARSING HELPERS
# ==================================================

CLASS_DECLARATION_PATTERN = re.compile(
    r"^(?P<modifiers>(?:(?:public|protected|private|abstract|static|final|strictfp|sealed|non-sealed)\s+)*)"
    r"(?P<kind>@?interface|class|enum|record)\s+"
    r"(?P<name>[\w.$]+)"
)

METHOD_NAME_PATTERN = re.compile(
    r"([A-Za-z_$][\w$]*)\s*\("
)

METHOD_MODIFIERS = {
    "public",
    "protected",
    "private",
    "abstract",
    "static",
    "final",
    "synchronized",
    "native",
    "strictfp",
    "default"
}


def parse_method_signature(signature):
    """
    Separate method modifiers, declaration and throws clause.
    """

    signature = signature.strip().rstrip(";").strip()

    tokens = signature.split()

    modifiers = []

    while tokens and tokens[0] in METHOD_MODIFIERS:

        modifiers.append(tokens.pop(0))

    remaining = " ".join(tokens)

    throws_clause = ""

    throws_match = re.search(
        r"\s+throws\s+(.+)$",
        remaining
    )

    if throws_match:

        throws_clause = throws_match.group(1).strip()

        remaining = remaining[:throws_match.start()].strip()

    return {
        "modifiers": tuple(sorted(modifiers)),
        "declaration": remaining,
        "throws": throws_clause
    }


def parse_javap_output(output):
    """
    Parse javap -protected -s output.

    Only public/protected classes and their public/protected
    methods are considered part of the accessible API.

    Package-private classes reset the current parser state.
    """

    public_api = {}

    current_class = None
    methods = {}

    pending_method = None

    def save_current_class():

        if current_class is not None:

            public_api[current_class] = list(
                methods.values()
            )

    for raw_line in output.splitlines():

        line = raw_line.strip()

        if not line:
            continue

        # ------------------------------------------
        # DETECT EVERY CLASS DECLARATION
        # ------------------------------------------

        class_match = CLASS_DECLARATION_PATTERN.match(line)

        if class_match:

            save_current_class()

            modifiers = set(
                class_match.group("modifiers").split()
            )

            class_name = class_match.group("name")

            pending_method = None

            # IMPORTANT:
            # Reset state even for package-private classes.
            # This prevents methods from being assigned
            # to the previous public class.

            if "public" in modifiers or "protected" in modifiers:

                current_class = class_name
                methods = {}

            else:

                current_class = None
                methods = {}

            continue

        if current_class is None:
            continue

        # ------------------------------------------
        # DETECT METHOD DECLARATIONS
        # ------------------------------------------

        if (
            line.endswith(";")
            and "(" in line
            and ")" in line
        ):

            match = METHOD_NAME_PATTERN.search(line)

            if not match:
                pending_method = None
                continue

            method_name = match.group(1)

            # Ignore constructors
            binary_class_name = current_class.split(".")[-1]

            simple_class_name = binary_class_name.split("$")[-1]

            if method_name in (binary_class_name, simple_class_name):

                pending_method = None
                continue

            parsed_signature = parse_method_signature(line)

            # Only public and protected methods
            # are part of the accessible API.

            method_modifiers = set(
                parsed_signature["modifiers"]
            )

            if not (
                "public" in method_modifiers
                or "protected" in method_modifiers
            ):

                pending_method = None
                continue

            pending_method = {
                "name": method_name,
                "signature": line,
                "descriptor": None
            }

            continue

        # ------------------------------------------
        # DETECT JVM DESCRIPTOR
        # ------------------------------------------

        if line.startswith("descriptor:") and pending_method:

            descriptor = line.split(
                "descriptor:",
                1
            )[1].strip()

            pending_method["descriptor"] = descriptor

            method_key = (
                pending_method["name"],
                descriptor
            )

            # Deduplicate identical methods
            methods[method_key] = pending_method

            pending_method = None

    save_current_class()

    return public_api


# ==================================================
# EXTRACT PUBLIC API
# ==================================================

def extract_public_api(jar_path):
    """
    Extract public/protected methods from accessible classes.

    Uses:
        javap -protected -s

    -protected: Shows public and protected members.
    -s: Shows JVM descriptors.
    """

    javap_path = shutil.which("javap")

    if not javap_path:

        raise ApiVerificationError(
            "javap was not found. Install a JDK and add it to PATH."
        )

    classes = get_jar_classes(jar_path)

    if not classes:
        raise ApiVerificationError(
            "No Java classes found in the JAR."
        )

    public_api = {}

    def execute_javap(class_names):

        return subprocess.run(
            [
                javap_path,
                "-protected",
                "-s",
                "-classpath",
                str(jar_path),
                *class_names
            ],
            capture_output=True,
            text=True,
            timeout=JAVAP_TIMEOUT
        )

    # Process classes in batches
    for start in range(0, len(classes), BATCH_SIZE):

        batch = classes[start:start + BATCH_SIZE]

        try:

            result = execute_javap(batch)

            if result.returncode == 0:

                parsed = parse_javap_output(result.stdout)

                public_api.update(parsed)

            else:

                # If a batch fails, retry individual classes.
                print(
                    f"Warning: javap batch failed at {start}. "
                    "Retrying classes individually."
                )

                for class_name in batch:

                    try:

                        individual_result = execute_javap(
                            [class_name]
                        )

                        if individual_result.returncode == 0:

                            parsed = parse_javap_output(
                                individual_result.stdout
                            )

                            public_api.update(parsed)

                    except subprocess.TimeoutExpired:

                        print(
                            f"Warning: javap timed out for {class_name}"
                        )

        except subprocess.TimeoutExpired:

            print(
                f"Warning: javap timed out for batch starting at {start}"
            )

            # Retry individually after batch timeout
            for class_name in batch:

                try:

                    individual_result = execute_javap(
                        [class_name]
                    )

                    if individual_result.returncode == 0:

                        parsed = parse_javap_output(
                            individual_result.stdout
                        )

                        public_api.update(parsed)

                except subprocess.TimeoutExpired:

                    print(
                        f"Warning: javap timed out for {class_name}"
                    )

        except OSError as error:

            raise ApiVerificationError(
                f"Could not execute javap: {error}"
            ) from error

    if not public_api:

        raise ApiVerificationError(
            "Could not extract public API from the JAR."
        )

    return public_api


# ==================================================
# CLASSIFY SIGNATURE CHANGES
# ==================================================

def classify_signature_change(old_signature, new_signature):
    """
    Identify whether a signature difference is caused by:

    1. Modifier changes
    2. Throws clause changes
    3. Generic/type signature changes
    """

    old_parts = parse_method_signature(old_signature)
    new_parts = parse_method_signature(new_signature)

    # Modifier difference
    if old_parts["modifiers"] != new_parts["modifiers"]:

        return "modifier_changed"

    # Checked exception declaration difference
    if old_parts["throws"] != new_parts["throws"]:

        return "throws_changed"

    # Generic/type declaration difference
    if old_parts["declaration"] != new_parts["declaration"]:

        return "generic_signature_changed"

    return None


# ==================================================
# COMPARE TWO PUBLIC APIS
# ==================================================

def compare_public_apis(old_api, new_api):
    """
    Compare old and new public APIs using JVM descriptors.

    Detects:

    1. Removed classes
    2. Removed methods
    3. Added methods
    4. Modifier changes
    5. Throws clause changes
    6. Generic signature changes

    JVM descriptors are used to avoid treating generic-only
    changes as removed methods.
    """

    breaking_changes = []

    # ----------------------------------------------
    # CHECK REMOVED CLASSES
    # ----------------------------------------------

    for class_name, old_methods in old_api.items():

        if class_name not in new_api:

            breaking_changes.append({

                "class": class_name,

                "change_type": "class_removed",

                "source_type": "api_comparison",

                "verified": True

            })

            # No need to report every method separately
            continue

        new_methods = new_api[class_name]

        # ------------------------------------------
        # CREATE METHOD MAP
        # ------------------------------------------

        new_method_map = {

            (
                method["name"],
                method["descriptor"]
            ): method

            for method in new_methods

            if method.get("descriptor")

        }

        old_method_keys = set()

        # ------------------------------------------
        # COMPARE OLD METHODS
        # ------------------------------------------

        for old_method in old_methods:

            old_name = old_method["name"]

            old_descriptor = old_method.get("descriptor")

            if not old_descriptor:
                continue

            key = (
                old_name,
                old_descriptor
            )

            old_method_keys.add(key)

            new_method = new_method_map.get(key)

            # --------------------------------------
            # CASE 1: METHOD REMOVED
            # --------------------------------------

            if new_method is None:

                breaking_changes.append({

                    "class": class_name,

                    "method": old_name,

                    "old_signature": old_method["signature"],

                    "old_descriptor": old_descriptor,

                    "change_type": "removed",

                    "change_category": "method_removed",

                    "source_type": "api_comparison",

                    "verified": True

                })

                continue

            # --------------------------------------
            # CASE 2: SIGNATURE CHANGED
            # --------------------------------------

            change_type = classify_signature_change(
                old_method["signature"],
                new_method["signature"]
            )

            if change_type:

                finding = {

                    "class": class_name,

                    "method": old_name,

                    "old_signature": old_method["signature"],

                    "new_signature": new_method["signature"],

                    "old_descriptor": old_descriptor,

                    "new_descriptor": new_method["descriptor"],

                    "change_type": change_type,

                    "source_type": "api_comparison",

                    "verified": True

                }

                if change_type == "generic_signature_changed":

                    finding["binary_compatible_for_method"] = True

                breaking_changes.append(finding)

        # ------------------------------------------
        # CASE 3: NEW METHODS
        # ------------------------------------------

        for key, new_method in new_method_map.items():

            if key not in old_method_keys:

                breaking_changes.append({

                    "class": class_name,

                    "method": new_method["name"],

                    "new_signature": new_method["signature"],

                    "new_descriptor": new_method["descriptor"],

                    "change_type": "method_added",

                    "source_type": "api_comparison",

                    "verified": True

                })

    return breaking_changes


# ==================================================
# VERIFY API BETWEEN TWO VERSIONS
# ==================================================

def verify_api_change(
    group_id,
    artifact_id,
    old_version,
    new_version
):
    """
    Download two Maven versions and compare their public APIs.

    Returns a list of detected API changes.
    """

    try:

        # Download old version
        old_jar = download_maven_artifact(
            group_id,
            artifact_id,
            old_version
        )

        # Download new version
        new_jar = download_maven_artifact(
            group_id,
            artifact_id,
            new_version
        )

        # Extract public APIs
        old_api = extract_public_api(old_jar)

        new_api = extract_public_api(new_jar)

        # Compare APIs
        changes = compare_public_apis(
            old_api,
            new_api
        )

        return changes

    except ApiVerificationError:

        raise

    except Exception as error:

        raise ApiVerificationError(
            f"API verification failed: {error}"
        ) from error