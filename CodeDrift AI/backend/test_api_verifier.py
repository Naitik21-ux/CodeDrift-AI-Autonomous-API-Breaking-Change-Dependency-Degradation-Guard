
from app.services.api_verifier import (
    parse_javap_output,
    compare_public_apis
)


# ==================================================
# TEST 1: EXTRACT PUBLIC METHOD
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
# TEST 2: CONSTRUCTOR SHOULD NOT BE EXTRACTED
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
# TEST 3: PACKAGE PRIVATE CLASS SHOULD BE EXCLUDED
# ==================================================

def test_package_private_class_is_excluded():

    output = """
class Hidden {
  public void secret();
    descriptor: ()V
}
"""

    result = parse_javap_output(output)

    assert "Hidden" not in result


# ==================================================
# TEST 4: DETECT REMOVED METHOD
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
# TEST 5: ADDED METHOD IS NOT A BREAKING CHANGE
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

    # Adding a method is generally backward-compatible.
    assert len(changes) == 0


# ==================================================
# TEST 6: DETECT MODIFIER CHANGE
# ==================================================

def test_detect_modifier_change():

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
        "Example": [
            {
                "name": "getName",
                "signature": "protected void getName();",
                "descriptor": "()V"
            }
        ]
    }

    changes = compare_public_apis(old_api, new_api)

    assert len(changes) == 1
    assert changes[0]["change_type"] == "modifier_changed"


# ==================================================
# TEST 7: DETECT GENERIC SIGNATURE CHANGE
# ==================================================

def test_detect_generic_signature_change():

    old_api = {
        "Example": [
            {
                "name": "getData",
                "signature": "public java.util.List<String> getData();",
                "descriptor": "()Ljava/util/List;"
            }
        ]
    }

    new_api = {
        "Example": [
            {
                "name": "getData",
                "signature": "public java.util.List<Integer> getData();",
                "descriptor": "()Ljava/util/List;"
            }
        ]
    }

    changes = compare_public_apis(old_api, new_api)

    assert len(changes) == 1
    assert changes[0]["change_type"] == "generic_signature_changed"


# ==================================================
# TEST 8: DETECT REMOVED CLASS
# ==================================================

def test_detect_removed_class():

    old_api = {
        "Example": [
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
# TEST 9: DUPLICATE METHODS SHOULD BE FILTERED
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
# TEST 10: EXTRACT PROTECTED METHOD
# ==================================================

def test_protected_method_is_extracted():

    output = """
public class Example {
  protected void getName();
    descriptor: ()V
}
"""

    result = parse_javap_output(output)

    assert "Example" in result
    assert len(result["Example"]) == 1
    assert result["Example"][0]["name"] == "getName"
    
    
# ==================================================
# TEST 11: DETECT RETURN TYPE CHANGE
# ==================================================

def test_detect_return_type_change():

    old_api = {
        "Example": [{
            "name": "getData",
            "signature": "public java.lang.String getData();",
            "descriptor": "()Ljava/lang/String;"
        }]
    }

    new_api = {
        "Example": [{
            "name": "getData",
            "signature": "public java.lang.Integer getData();",
            "descriptor": "()Ljava/lang/Integer;"
        }]
    }

    changes = compare_public_apis(old_api, new_api)

    assert len(changes) == 1
    assert changes[0]["change_category"] == "method_removed"


# ==================================================
# TEST 12: DETECT PARAMETER TYPE CHANGE
# ==================================================

def test_detect_parameter_type_change():

    old_api = {
        "Example": [{
            "name": "getData",
            "signature": "public void getData(java.lang.String);",
            "descriptor": "(Ljava/lang/String;)V"
        }]
    }

    new_api = {
        "Example": [{
            "name": "getData",
            "signature": "public void getData(java.lang.Integer);",
            "descriptor": "(Ljava/lang/Integer;)V"
        }]
    }

    changes = compare_public_apis(old_api, new_api)

    assert len(changes) == 1
    assert changes[0]["change_category"] == "method_removed"


# ==================================================
# TEST 13: DETECT THROWS CLAUSE CHANGE
# ==================================================

def test_detect_throws_clause_change():

    old_api = {
        "Example": [{
            "name": "getData",
            "signature": "public void getData() throws java.io.IOException;",
            "descriptor": "()V"
        }]
    }

    new_api = {
        "Example": [{
            "name": "getData",
            "signature": "public void getData() throws java.sql.SQLException;",
            "descriptor": "()V"
        }]
    }

    changes = compare_public_apis(old_api, new_api)

    assert len(changes) == 1
    assert changes[0]["change_type"] == "throws_changed"


# ==================================================
# TEST 14: NEW OVERLOADED METHOD IS NOT BREAKING
# ==================================================

def test_added_overloaded_method_is_not_breaking():

    old_api = {
        "Example": [{
            "name": "getData",
            "signature": "public void getData();",
            "descriptor": "()V"
        }]
    }

    new_api = {
        "Example": [
            {
                "name": "getData",
                "signature": "public void getData();",
                "descriptor": "()V"
            },
            {
                "name": "getData",
                "signature": "public void getData(java.lang.String);",
                "descriptor": "(Ljava/lang/String;)V"
            }
        ]
    }

    changes = compare_public_apis(old_api, new_api)

    assert len(changes) == 0
