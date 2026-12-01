"""Conformance Supplement 0.6 manifests; fixtures remain specification-owned."""

from copy import deepcopy
import json
import re
import sqlite3
import struct
from pathlib import Path

import pandas as pd
import pyspssio
import pytest

import openstatspec
from conformance import compare_sav_semantics
from openstatspec.frontends.spss import compiler, spss_source_hash
from openstatspec.transform import (
    TransformationFrontendError, TypedValue, ValueLabel, VariableDefinition,
    VariableSchema, bind_transformation_plan, transformation_plan_from_dict,
)
from openstatspec.transform.schema import name_key
from test_transform_frontend import _frontend_conformance_manifest

V03 = compiler.SPSS_FRONTEND_V03_CONTRACT
# Python claims no Frontend 0.1 contract; its default frontend is Frontend 0.2,
# where COMPUTE is a valid command.
SKIPPED = {
    "spss-syntax-frontend-0.1-supplement-1.json": {
        "reject-frontend-0.2-command": "Python does not claim the Frontend 0.1 contract",
    },
}


def _manifest(name: str) -> dict:
    root = _frontend_conformance_manifest().parent
    return json.loads((root / name).read_text(encoding="utf-8"))


def _cases(name: str, key: str = "cases"):
    return [
        pytest.param(
            case, id=case["id"],
            marks=[pytest.mark.skip(reason=SKIPPED[name][case["id"]])]
            if case["id"] in SKIPPED.get(name, {}) else [],
        )
        for case in _manifest(name)[key]
    ]


def _assert_compilation(case: dict, compilation) -> None:
    expected = case.get("expected_plan", case.get("expected_plan_0_1"))
    assert compilation.plan.as_dict() == expected
    assert compilation.plan_hash == case["expected_plan_hash"]
    if "expected_plan_contract" in case:
        assert compilation.plan.contract == case["expected_plan_contract"]


def _compile_request(request: dict):
    """Run a request through the only JSON request boundary Python has (0.3)."""
    return compiler.compile_spss_request({**request, "contract": V03})


def _compile_typed(request: dict):
    schema = VariableSchema(tuple(
        VariableDefinition(
            variable["name"], variable["storage_kind"],
            variable_label=variable.get("variable_label"),
            value_labels=tuple(
                ValueLabel(TypedValue.from_dict(label["value"]), label["label"])
                for label in variable.get("value_labels", [])
            ),
        )
        for variable in request["input_schema"]["variables"]
    ))
    return openstatspec.compile_spss_syntax(
        request["source_text"], schema, input_alias=request["input_alias"],
    )


def _run_frontend_case(case: dict, compile_request) -> None:
    request = case["request"]
    assert spss_source_hash(request["source_text"]) == case["expected_source_hash"]
    # Request validation is owned by the JSON request boundary.
    if case["expected_error"] == "request_schema_invalid":
        compile_request = _compile_request
    if case["expected_error"]:
        with pytest.raises(TransformationFrontendError) as caught:
            compile_request(request)
        assert caught.value.code == case["expected_error"]
        return
    _assert_compilation(case, compile_request(request))


@pytest.mark.parametrize("case", _cases("spss-syntax-frontend-0.1-supplement-1.json"))
def test_frontend_v01_supplement(case):
    # Default frontend path, the one that runs the published 0.1 manifest.
    _run_frontend_case(case, _compile_typed)
    assert len(_manifest("spss-syntax-frontend-0.1-supplement-1.json")["cases"]) == 16


@pytest.mark.parametrize("case", _cases("spss-syntax-frontend-0.2-supplement-1.json"))
def test_frontend_v02_supplement(case):
    _run_frontend_case(case, _compile_typed)
    assert len(_manifest("spss-syntax-frontend-0.2-supplement-1.json")["cases"]) == 14


@pytest.mark.parametrize("case", _cases("spss-syntax-frontend-0.3-supplement-1.json"))
def test_frontend_v03_supplement(case):
    assert case["request"]["contract"] == V03
    _run_frontend_case(case, compiler.compile_spss_request)
    assert len(_manifest("spss-syntax-frontend-0.3-supplement-1.json")["cases"]) == 14


@pytest.mark.parametrize("official", [False, True])
@pytest.mark.parametrize("source,code", [
    ("RECODE q1 (1 = 0). FOO q1", "spss_syntax_error"),
    ("RECODE q1 (1 = 0). EXECUTE", "spss_syntax_error"),
    ("IF (q1 = 1) target = q1 + 1.", "expression_type_unsupported"),
    ("IF (q1 / 2 = 1) target = 1.", "expression_type_unsupported"),
    ("IF (q1 = 1 ** 2) target = 1.", "expression_type_unsupported"),
    ("COMPUTE and = 1.", "spss_syntax_error"),
    ("IF (q1 = 1) all = 1.", "spss_syntax_error"),
    ("VARIABLE LABELS By 'x'.", "spss_syntax_error"),
    ("RECODE q1 (1 = 0) INTO GE.", "spss_syntax_error"),
    ("COMPUTE target = infinity.", "spss_syntax_error"),
    ("IF (q1 = NaN) target = 1.", "spss_syntax_error"),
])
def test_supplement_frontend_rules_beyond_the_manifests(source, code, official):
    schema = VariableSchema((
        VariableDefinition("q1", "numeric"), VariableDefinition("target", "numeric"),
    ))
    with pytest.raises(TransformationFrontendError) as caught:
        openstatspec.compile_spss_syntax(
            source, schema, frontend_contract=V03 if official else None,
        )
    assert caught.value.code == code


def test_name_matching_uses_per_code_point_lowercase():
    assert name_key("\u0391\u03a3") == "\u03b1\u03c3"  # no final-sigma context mapping
    assert name_key("\u0130") == "i\u0307"  # unconditional SpecialCasing mapping
    schema = VariableSchema((VariableDefinition("\u03b1\u03c2", "numeric"),))
    with pytest.raises(TransformationFrontendError) as caught:
        openstatspec.compile_spss_syntax("VARIABLE LABELS \u0391\u03a3 'x'.", schema)
    assert caught.value.code == "unknown_variable"


@pytest.mark.parametrize("name", [
    "transformation-plan-0.1-supplement-1.json",
    "transformation-plan-0.2-supplement-1.json",
])
def test_plan_supplements(name):
    for case in _manifest(name)["cases"]:
        if case["expected_error"]:
            with pytest.raises(TransformationFrontendError) as caught:
                transformation_plan_from_dict(case["plan"])
            assert caught.value.code == case["expected_error"], case["id"]
            continue
        assert transformation_plan_from_dict(case["plan"]).sha256() == case["expected_plan_hash"]


def test_plan_binding_refuses_string_variable_compared_with_number():
    plan = transformation_plan_from_dict({
        "contract": "openstatspec-transformation-plan-v0.2", "input_alias": "parent",
        "operations": [{
            "op": "conditional_assign", "target": "target",
            "condition": {
                "expression": "comparison", "operator": "=",
                "left": {"kind": "variable", "variable": "color"},
                "right": {"kind": "literal", "value": {"type": "binary64", "bits": "3ff0000000000000"}},
            },
            "value": {"kind": "literal", "value": {"type": "binary64", "bits": "3ff0000000000000"}},
        }],
    })
    schema = VariableSchema((
        VariableDefinition("color", "string"), VariableDefinition("target", "numeric"),
    ))
    with pytest.raises(TransformationFrontendError) as caught:
        bind_transformation_plan(plan, schema)
    assert caught.value.code == "expression_type_unsupported"


@pytest.mark.parametrize("case", _cases("in-place-transformation-0.1-supplement-1.json"))
def test_in_place_v01_supplement_on_sqlite(case, tmp_path):
    assert case["database_profile"] == "sqlite"
    path = tmp_path / "supplement.sqlite"
    url = f"sqlite:///{path}"
    source = tmp_path / "survey.sav"
    pyspssio.write_sav(str(source), pd.DataFrame({"q1": [1.0, 2.0, None]}))
    openstatspec.initialize_catalog(database_url=url)
    openstatspec.import_sav(source, database_url=url, dataset_id="survey")
    openstatspec.install_in_place_transformation_schema(database_url=url)
    connection = sqlite3.connect(path)

    def state():
        dataset_id, schema, table = connection.execute(
            "SELECT dataset_id, physical_table_schema, physical_table_name FROM dataset"
        ).fetchone()
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
        )]
        return {
            "dataset_id": dataset_id, "physical_table_schema": schema,
            "physical_table_name": table,
            "dataset_count": connection.execute("SELECT COUNT(*) FROM dataset").fetchone()[0],
            "persistent_data_table_count": sum(name.startswith("data_") for name in tables),
        }, set(tables)

    before, tables_before = state()
    assert before["physical_table_schema"] == case["before"]["physical_table_schema"]
    assert before["dataset_count"] == case["before"]["dataset_count"]
    assert before["persistent_data_table_count"] == case["before"]["persistent_data_table_count"]
    openstatspec.apply_spss_in_place(
        database_url=url, dataset_id=before["dataset_id"], actor="supplement",
        source_text=case["source_text"],
    )
    after, tables_after = state()
    expected = case["after"]
    assert after == {**before, **{
        key: expected[key] for key in (
            "physical_table_schema", "dataset_count", "persistent_data_table_count",
        )
    }}
    assert tables_after == tables_before
    target = expected["created_target"]
    assert connection.execute(
        "SELECT storage_kind FROM variable WHERE source_name = ?", (target,)
    ).fetchone() == (expected["created_target_storage_kind"],)
    physical = connection.execute(
        "SELECT physical_name FROM variable WHERE source_name = ?", (target,)
    ).fetchone()[0]
    values = connection.execute(
        f'SELECT "{physical}" FROM "{after["physical_table_name"]}"'
    ).fetchall()
    assert expected["created_target_all_system_missing"] is True
    assert values and all(value is None for (value,) in values)
    audit = dict(zip(
        case["required_audit_fields"],
        connection.execute(
            f"SELECT {', '.join(case['required_audit_fields'])} FROM transformation_apply"
        ).fetchone(),
    ))
    assert audit["physical_table_schema"] == expected["audit_physical_table_schema"]
    assert audit["dataset_id"] == after["dataset_id"]
    assert audit["status"] == "succeeded"


def _bits(value) -> str | None:
    return None if value is None else struct.pack(">d", value).hex()


def _generated_fixture(path: Path, bits: list[str]) -> Path:
    """Write a runner-generated supplement fixture as fixtures/README.md states."""
    values = [struct.unpack(">d", bytes.fromhex(item))[0] for item in bits]
    pyspssio.write_sav(
        str(path), pd.DataFrame({"value": values}),
        metadata={"var_formats": {"value": "F8.2"}},
    )
    frame, _ = pyspssio.read_sav(str(path))
    assert [_bits(value) for value in frame["value"]] == bits
    return path


GENERATED = {
    "fixtures/negative-zero.sav": ["0000000000000000", "8000000000000000", "3ff0000000000000"],
    "fixtures/nan.sav": ["3ff0000000000000", "7ff8000000000000", "4000000000000000"],
}


def _attribute_names(attributes: dict) -> list[str]:
    names = [re.sub(r"\[[0-9]+\]$", "", name) for name in attributes]
    return list(dict.fromkeys(names))


@pytest.mark.parametrize("fixture", _cases("spss-sav-zsav-1.0-supplement-1.json", "fixtures"))
def test_sav_supplement_on_sqlite(fixture, tmp_path):
    root = _frontend_conformance_manifest().parent
    path = tmp_path / "catalog.sqlite"
    url = f"sqlite:///{path}"
    openstatspec.initialize_catalog(database_url=url)
    source = (
        _generated_fixture(tmp_path / Path(fixture["source"]).name, GENERATED[fixture["source"]])
        if fixture["source"] in GENERATED else root / fixture["source"]
    )
    expects = set(fixture["expects"])
    expected = fixture.get("expected_catalog", {})

    if expects == {"negative_zero_preserved_refused_or_reported"}:
        # Python refuses negative zero before mutation on every SQL profile.
        assert openstatspec.capability_matrix()["sql_profiles"]["sqlite"][
            "numeric_value_policy"]["negative_zero"] == "reject_before_mutation"
        with pytest.raises(Exception, match="negative zero"):
            openstatspec.import_sav(source, database_url=url, dataset_id="special")
        connection = sqlite3.connect(path)
        assert connection.execute("SELECT COUNT(*) FROM dataset").fetchone() == (0,)
        assert connection.execute(
            "SELECT event_code FROM fidelity_event WHERE source_item = ?", (source.name,)
        ).fetchall() == [("target_capability_exceeded",)]
        return

    openstatspec.import_sav(source, database_url=url, dataset_id="supplement")
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    dataset = dict(connection.execute("SELECT * FROM dataset").fetchone())
    if "dataset_spec_version" in expects:
        assert dataset["spec_version"] == expected["dataset"]["spec_version"]
    if "catalog_schema_version" in expects:
        identity = dict(connection.execute(
            "SELECT contract_id, schema_version FROM catalog_identity"
        ).fetchone())
        assert identity == expected["catalog_identity"]
    if "physical_table_schema_rule" in expects:
        assert dataset["physical_table_schema"] is None
    if "variables" in expected:
        for item in expected["variables"]:
            row = dict(connection.execute(
                "SELECT * FROM variable WHERE source_name = ?", (item["variable"],)
            ).fetchone())
            assert {key: row[key] for key in item if key != "variable"} == {
                key: value for key, value in item.items() if key != "variable"
            }
    if "multiple_response_sets" in expected:
        for item in expected["multiple_response_sets"]:
            row = dict(connection.execute(
                "SELECT * FROM multiple_response_set WHERE set_name = ?", (item["name"],)
            ).fetchone())
            assert {key: row[key] for key in item if key != "name"} == {
                key: value for key, value in item.items() if key != "name"
            }
    if "missing_rules" in expected:
        for item in expected["missing_rules"]:
            row = dict(connection.execute(
                "SELECT m.* FROM missing_rule m JOIN variable v USING (variable_id) "
                "WHERE v.source_name = ? AND m.ordinal = ?",
                (item["variable"], item["ordinal"]),
            ).fetchone())
            assert {key: row[key] for key in item if key != "variable"} == {
                key: value for key, value in item.items() if key != "variable"
            }
    if expects == {"nan_preserved_refused_or_declared_null"}:
        assert openstatspec.capability_matrix()["sql_profiles"]["sqlite"][
            "numeric_value_policy"]["spss_nan"] == "canonicalize_to_sql_null_during_spss_decode"
        values = connection.execute(
            f'SELECT value FROM "{dataset["physical_table_name"]}" ORDER BY __case_ordinal'
        ).fetchall()
        assert [_bits(row[0]) for row in values] == ["3ff0000000000000", None, "4000000000000000"]

    if "semantic_round_trip" in fixture["directions"] or "export" in fixture["directions"]:
        destination = tmp_path / f"exported{source.suffix}"
        openstatspec.export_sav(
            database_url=url, dataset_id="supplement", destination=destination,
            allow_loss=["compatible-variable-names-not-preserved"],
        )
        assert compare_sav_semantics(source, destination)["equivalent"] is True
        if "attribute_export_order" in expects:
            _, metadata = pyspssio.read_sav(str(destination))
            assert _attribute_names(metadata["file_attributes"]) == expected[
                "dataset_attribute_export_order"]
            for item in expected["variable_attribute_export_order"]:
                assert _attribute_names(metadata["var_attributes"][item["variable"]]) == item["names"]
