import pandas as pd
import pytest
import yaml

import ontoweaver
from ontoweaver import exceptions, transformer


def test_map_synonyms_in_subject_target_and_property():
    config = yaml.safe_load("""
    row:
      map:
        columns: [customer_id, client_id]
        columns_as_synonyms: true
        to_subject: customer
    transformers:
      - map:
          columns: [branch_id, office_id]
          columns_as_synonyms: true
          to_object: branch
          via_relation: visits
      - map:
          columns: [city, town]
          columns_as_synonyms: true
          to_property: location
          for_object: customer
    """)
    table = pd.DataFrame(
        {
            "client_id": ["C1"],
            "office_id": ["B2"],
            "branch_id": ["B1"],
            "town": ["London"],
            "city": ["Paris"],
        }
    )

    nodes, edges = ontoweaver.extract_table(table, config, affix="none")
    assert [node.as_tuple() for node in nodes] == [
        ("C1", "customer", {"location": "Paris"}),
        ("B1", "branch", {}),
    ]
    assert [(edge.id_source, edge.id_target) for edge in edges] == [("C1", "B1")]

    schema = ontoweaver.make_autoschema([config])
    assert schema["customer"]["input_label"] == "customer"
    assert schema["customer"]["properties"] == {"location": "str"}
    assert schema["branch"]["input_label"] == "branch"


def test_map_synonyms_resolve_per_row_without_spurious_warnings():
    mapping = transformer.map({}, columns=["id", "code"], columns_as_synonyms=True)
    assert [value for value, *_ in mapping({"code": "A"}, 0)] == ["A"]
    assert [value for value, *_ in mapping({"id": "B", "code": "C"}, 1)] == ["B"]
    assert not mapping.value_maker.delayed_warnings


def test_map_synonyms_warn_once_if_all_names_are_missing():
    mapping = transformer.map({}, columns=["id", "code"], columns_as_synonyms=True)
    assert list(mapping({"other": "A"}, 0)) == []
    (warning,) = mapping.value_maker.delayed_warnings
    assert "id" in warning and "code" in warning


@pytest.mark.parametrize("value", [None, "", 0, False])
def test_map_synonyms_select_by_name_even_if_value_is_falsy(value):
    mapping = transformer.map({}, columns=["id", "code"], columns_as_synonyms=True)
    row = {"id": value, "code": "B"}
    assert list(mapping.value_maker(mapping.columns, row, 0)) == [value]


def test_map_columns_still_yield_all_values_by_default():
    mapping = transformer.map({}, columns=["id", "missing", "code"])
    assert [value for value, *_ in mapping({"id": "A", "code": "B"}, 0)] == ["A", "B"]
    assert len(mapping.value_maker.delayed_warnings) == 1


def test_map_synonyms_reject_string_flag():
    with pytest.raises(exceptions.TransformerConfigError, match="columns_as_synonyms"):
        transformer.map({}, columns=["id", "code"], columns_as_synonyms="false")
