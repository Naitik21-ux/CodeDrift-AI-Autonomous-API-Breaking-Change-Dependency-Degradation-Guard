import pytest

from app.services.api_verifier import (
    parse_javap_output,
    compare_public_apis,
)


# ==================================================
# TEST 1: PUBLIC METHOD EXTRACTION
# ==================================================

def test_extract_public_method():

    output = """
public class Example {
  public void getName();
    descriptor: ()V
}
"""

    result = parse_javap_output(output)

    assert "Example" in result
    assert len(result["Example"]) == 1
    assert result["Example"][0]["name"] == "getName"


# ==================================================
# TEST 2: CONSTRUCTOR EXCLUSION
# ==================================================

def test_constructor_is_not_treated_as_method():

    output = """
public class Example {
  public Example();
    descriptor: ()V
  public void getName();
    descriptor: ()V
}
"""

    result = parse_javap_output(output)

    assert len(result["Example"]) == 1
    assert result["Example"][0]["name"] == "getName"


# ==================================================
# TEST 3: PACKAGE PRIVATE CLASS EXCLUSION
# ==================================================

def test_package_private_class_is_excluded():

    output = """
public class PublicApi {
  public void visible();
    descriptor: ()V
}

class Internal {
  public void hidden();
    descriptor: ()V
}

public class AnotherApi {
  public void anotherMethod();
    descriptor: ()V
}
"""

    result = parse_javap_output(output)

    assert "PublicApi" in result
    assert "AnotherApi" in result
    assert "Internal" not in result

    assert len(result["PublicApi"]) == 1
    assert len(result["AnotherApi"]) == 1


# ==================================================
# TEST 4: METHOD REMOVAL
# ==================================================

def test_detect_removed_method():

    old_api = {
        "Example": [
            {
                "name": "getName",
                "signature": "public void getName();",
                "descriptor": "()V"
            }
        ]
    }

    new_api = {
        "Example": []
    }

    changes = compare_public_apis(old_api, new_api)

    assert len(changes) == 1
    assert changes[0]["change_type"] == "removed"
    assert changes[0]["method"] == "getName"


# ==================================================
# TEST 5: METHOD ADDITION
# ==================================================

def test_detect_added_method():

    old_api = {
        "Example": []
    }

    new_api = {
        "Example": [
            {
                "name": "getName",
                "signature": "public void getName();",
                "descriptor": "()V"
            }
        ]
    }

    changes = compare_public_apis(old_api, new_api)

    assert len(changes) == 1
    assert changes[0]["change_type"] == "method_added"


# ==================================================
# TEST 6: MODIFIER CHANGE
# ==================================================

def test_detect_modifier_change():

    old_api = {
        "Example": [
            {
                "name": "getName",
                "signature": "public abstract void getName();",
                "descriptor": "()V"
            }
        ]
    }

    new_api = {
        "Example": [
            {
                "name": "getName",
                "signature": "public void getName();",
                "descriptor": "()V"
            }
        ]
    }

    changes = compare_public_apis(old_api, new_api)

    assert len(changes) == 1
    assert changes[0]["change_type"] == "modifier_changed"


# ==================================================
# TEST 7: GENERIC SIGNATURE CHANGE
# ==================================================

def test_detect_generic_signature_change():

    old_api = {
        "Example": [
            {
                "name": "getData",
                "signature": "public java.util.List getData();",
                "descriptor": "()Ljava/util/List;"
            }
        ]
    }

    new_api = {
        "Example": [
            {
                "name": "getData",
                "signature": "public java.util.List<java.lang.String> getData();",
                "descriptor": "()Ljava/util/List;"
            }
        ]
    }

    changes = compare_public_apis(old_api, new_api)

    assert len(changes) == 1
    assert changes[0]["change_type"] == "generic_signature_changed"


# ==================================================
# TEST 8: REMOVED CLASS
# ==================================================

def test_detect_removed_class():

    old_api = {
        "OldClass": [
            {
                "name": "getName",
                "signature": "public void getName();",
                "descriptor": "()V"
            }
        ]
    }

    new_api = {}

    changes = compare_public_apis(old_api, new_api)

    assert len(changes) == 1
    assert changes[0]["change_type"] == "class_removed"


# ==================================================
# TEST 9: DUPLICATE METHOD FILTERING
# ==================================================

def test_duplicate_methods_are_filtered():

    output = """
public class Example {
  public void getName();
    descriptor: ()V
  public void getName();
    descriptor: ()V
}
"""

    result = parse_javap_output(output)

    assert len(result["Example"]) == 1


# ==================================================
# TEST 10: PROTECTED METHOD EXTRACTION
# ==================================================

def test_protected_method_is_extracted():

    output = """
public class Example {
  protected void process();
    descriptor: ()V
}
"""

    result = parse_javap_output(output)

    assert len(result["Example"]) == 1
    assert result["Example"][0]["name"] == "process"