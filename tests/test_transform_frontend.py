from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
import openstatspec.transform as transform_module
from openstatspec.frontends.spss import (
    bind_spss_syntax,
    compile_spss_syntax,
    normalize_spss_source,
    parse_spss_syntax,
    spss_source_hash,
)
from openstatspec.transform import (
    AssignOperation,
    CreateVariableOperation,
    ExecuteOperation,
    Operand,
    DeleteVariableOperation,
    RecodeMatch,
    RecodeOperation,
    RecodeResult,
    RecodeRule,
    SetVariableLabelOperation,
    TransformationPlan,
    TransformationFrontendError,
    TypedValue,
    ValueLabel,
    VariableDefinition,
    VariableSchema,
    bind_transformation_plan,
    canonical_plan_hash,
    canonical_plan_json,
    transformation_plan_from_dict,
)


def test_transform_star_exports_keep_public_plan_nodes() -> None:
    assert {
        "ExecuteOperation",
        "Operand",
        "TRANSFORMATION_PLAN_SCHEMA_CHANGE_CONTRACT",
    }.issubset(transform_module.__all__)


def _schema(*variables: VariableDefinition) -> VariableSchema:
    return VariableSchema(tuple(variables))


def _compile(source: str, schema: VariableSchema):
    return bind_spss_syntax(parse_spss_syntax(source), schema)


def _error(source: str, schema: VariableSchema) -> TransformationFrontendError:
    with pytest.raises(TransformationFrontendError) as caught:
        _compile(source, schema)
    return caught.value


def _frontend_conformance_manifest() -> Path:
    configured = os.environ.get("OPENSTATSPEC_SPECIFICATION_DIR")
    candidates = [
        (
            Path(configured) / "conformance/spss-syntax-frontend-0.1.json"
            if configured
            else None
        ),
        Path(__file__).resolve().parents[1]
        / "openstatspec-specification/conformance/spss-syntax-frontend-0.1.json",
        Path(__file__).resolve().parents[2]
        / "specification/conformance/spss-syntax-frontend-0.1.json",
    ]
    for candidate in candidates:
        if candidate and candidate.is_file():
            return candidate
    raise RuntimeError(
        "The SPSS frontend conformance fixture is required; "
        "set OPENSTATSPEC_SPECIFICATION_DIR."
    )


def test_official_spss_frontend_conformance_manifest() -> None:
    manifest_path = _frontend_conformance_manifest()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    plan_manifest = json.loads(
        (manifest_path.parent / "transformation-plan-0.1.json").read_text(
            encoding="utf-8"
        )
    )
    plan_cases = {case["id"]: case for case in plan_manifest["cases"]}

    for case in manifest["cases"]:
        request = case["request"]
        schema = VariableSchema(tuple(
            VariableDefinition(
                variable["name"],
                variable["storage_kind"],
                variable_label=variable.get("variable_label"),
                value_labels=tuple(
                    ValueLabel(
                        TypedValue.from_dict(label["value"]),
                        label["label"],
                    )
                    for label in variable.get("value_labels", [])
                ),
            )
            for variable in request["input_schema"]["variables"]
        ))
        assert spss_source_hash(request["source_text"]) == case["expected_source_hash"]
        if case["expected_error"] is not None:
            with pytest.raises(TransformationFrontendError) as caught:
                compile_spss_syntax(
                    request["source_text"],
                    schema,
                    input_alias=request["input_alias"],
                )
            assert caught.value.code == case["expected_error"], case["id"]
            continue

        compilation = compile_spss_syntax(
            request["source_text"],
            schema,
            input_alias=request["input_alias"],
        )
        if "expected_plan_case" in case:
            expected_plan = plan_cases[case["expected_plan_case"]]["plan"]
            expected_hash = plan_cases[case["expected_plan_case"]][
                "expected_plan_hash"
            ]
        else:
            expected_plan = case["expected_plan"]
            expected_hash = case["expected_plan_hash"]
        assert compilation.plan.as_dict() == expected_plan, case["id"]
        assert compilation.plan_hash == expected_hash, case["id"]
        if "expected_output_metadata" in case:
            actual_metadata = {
                variable.name: {
                    "variable_label": variable.variable_label,
                    "value_labels": [
                        label.as_dict() for label in variable.value_labels
                    ],
                }
                for variable in compilation.bound.output_schema.variables
            }
            assert actual_metadata == case["expected_output_metadata"], case["id"]



def _frontend_conformance_manifest_v02() -> Path:
    configured = os.environ.get("OPENSTATSPEC_SPECIFICATION_DIR")
    candidates = [
        (
            Path(configured) / "conformance/spss-syntax-frontend-0.2.json"
            if configured
            else None
        ),
        Path(__file__).resolve().parents[1]
        / "openstatspec-specification/conformance/spss-syntax-frontend-0.2.json",
        Path(__file__).resolve().parents[2]
        / "specification/conformance/spss-syntax-frontend-0.2.json",
    ]
    for candidate in candidates:
        if candidate and candidate.is_file():
            return candidate
    raise RuntimeError(
        "The SPSS frontend v0.2 conformance fixture is required; "
        "set OPENSTATSPEC_SPECIFICATION_DIR."
    )


def test_official_spss_frontend_v02_conformance_manifest() -> None:
    manifest_path = _frontend_conformance_manifest_v02()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    plan_manifest = json.loads(
        (manifest_path.parent / "transformation-plan-0.2.json").read_text(
            encoding="utf-8"
        )
    )
    plan_cases = {case["id"]: case for case in plan_manifest["cases"]}
    for case in manifest["cases"]:
        request = case["request"]
        schema = VariableSchema(tuple(
            VariableDefinition(
                variable["name"],
                variable["storage_kind"],
                variable_label=variable.get("variable_label"),
                format_family=variable.get("format_family"),
                format_width=variable.get("format_width"),
                format_decimals=variable.get("format_decimals"),
                measurement_level=variable.get("measurement_level"),
            )
            for variable in request["input_schema"]["variables"]
        ))
        assert spss_source_hash(request["source_text"]) == case["expected_source_hash"]
        if case["expected_error"] is not None:
            with pytest.raises(TransformationFrontendError) as caught:
                compile_spss_syntax(
                    request["source_text"], schema,
                    input_alias=request["input_alias"],
                )
            assert caught.value.code == case["expected_error"], case["id"]
            continue
        compilation = compile_spss_syntax(
            request["source_text"], schema,
            input_alias=request["input_alias"],
        )
        assert compilation.plan_hash == case["expected_plan_hash"], case["id"]
        if "expected_plan_case" in case:
            expected = plan_cases[case["expected_plan_case"]]
            assert compilation.plan.as_dict() == expected["plan"], case["id"]
            assert compilation.plan_hash == expected["expected_plan_hash"], case["id"]
        else:
            assert compilation.plan.contract == case["expected_plan_contract"], case["id"]

def test_official_transformation_plan_v02_conformance_manifest() -> None:
    manifest_path = (
        _frontend_conformance_manifest_v02().parent
        / "transformation-plan-0.2.json"
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for case in manifest["cases"]:
        if case["expected_error"] is not None:
            with pytest.raises(TransformationFrontendError) as caught:
                transformation_plan_from_dict(case["plan"])
            assert caught.value.code == case["expected_error"], case["id"]
            continue
        plan = transformation_plan_from_dict(case["plan"])
        assert plan.sha256() == case["expected_plan_hash"], case["id"]


def test_recode_and_labels_lower_to_exact_canonical_plan() -> None:
    source = (
        "RECODE q1 (1,2 = 0) (3 THRU 5 = 1) (ELSE = SYSMIS) "
        "INTO q1_binary.\n"
        "VARIABLE LABELS q1_binary 'Positive response'.\n"
        "VALUE LABELS q1_binary 0 'No' 1 'Yes'."
    )
    bound = _compile(source, _schema(VariableDefinition("q1", "numeric")))

    manifest_path = (
        Path(__file__).parents[2]
        / "worktree-spec-transform-plan"
        / "conformance"
        / "transformation-plan-0.1.json"
    )
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected = next(
            case["plan"]
            for case in manifest["cases"]
            if case["id"] == "numeric-recode-and-declared-labels"
        )
        assert bound.plan.as_dict() == expected

    assert canonical_plan_json(bound.plan) == canonical_plan_json(
        bound.plan.as_dict()
    )
    assert canonical_plan_hash(bound.plan) == bound.plan.sha256()
    assert bound.output_schema.variables[-1].variable_label == "Positive response"
    assert [label.label for label in bound.output_schema.variables[-1].value_labels] == [
        "No",
        "Yes",
    ]


def test_recode_varlists_lower_positionally_from_precommand_state() -> None:
    bound = _compile(
        "RECODE first second (1 = 9) INTO first_new second_new.",
        _schema(
            VariableDefinition("first", "numeric"),
            VariableDefinition("second", "numeric"),
        ),
    )
    assert [
        (operation.source, operation.target)
        for operation in bound.plan.operations
    ] == [("first", "first_new"), ("second", "second_new")]
    assert [variable.name for variable in bound.output_schema.variables] == [
        "first",
        "second",
        "first_new",
        "second_new",
    ]


def test_recode_varlist_target_count_and_collisions_are_rejected() -> None:
    schema = _schema(
        VariableDefinition("first", "numeric"),
        VariableDefinition("second", "numeric"),
    )
    assert _error(
        "RECODE first second (1 = 9) INTO only_one.", schema
    ).code == "spss_syntax_error"
    assert _error(
        "RECODE first second (1 = 9) INTO new NEW.", schema
    ).code == "target_already_exists"
    assert _error(
        "RECODE first (1 = 9) INTO second.", schema
    ).code == "target_already_exists"


def test_value_label_varlists_and_slash_groups_preserve_source_order() -> None:
    bound = _compile(
        "VALUE LABELS a b 0 'No' 1 'Yes' / color 'R' 'Red'.",
        _schema(
            VariableDefinition("a", "numeric"),
            VariableDefinition("b", "numeric"),
            VariableDefinition("color", "string"),
        ),
    )
    assert [operation.variable for operation in bound.plan.operations] == [
        "a",
        "b",
        "color",
    ]
    assert [
        label.label
        for label in bound.output_schema.variables[0].value_labels
    ] == ["No", "Yes"]
    assert bound.output_schema.variables[2].value_labels[0].value == TypedValue.string(
        "R"
    )


def test_in_place_recode_preserves_all_existing_metadata() -> None:
    labels = (
        ValueLabel(TypedValue.binary64(1), "One"),
        ValueLabel(TypedValue.binary64(2), "Two"),
    )
    original = VariableDefinition(
        "score", "numeric", variable_label="Score", value_labels=labels
    )
    bound = _compile("RECODE score (1 = 2).", _schema(original))
    assert bound.output_schema.variables == (original,)

    changed = _compile(
        "RECODE score (1 = 2). "
        "VARIABLE LABELS score 'Changed'. "
        "VALUE LABELS score 2 'Two only'.",
        _schema(original),
    )
    output = changed.output_schema.variables[0]
    assert output.variable_label == "Changed"
    assert [label.label for label in output.value_labels] == ["Two only"]


def test_strings_quotes_case_and_exact_catalog_spelling() -> None:
    bound = _compile(
        "variable labels NAME 'O''Brien – nimi'. "
        "value labels Name 'x' 'Täpselt'.",
        _schema(VariableDefinition("Name", "string")),
    )
    assert [operation.variable for operation in bound.plan.operations] == [
        "Name",
        "Name",
    ]
    assert bound.output_schema.variables[0].variable_label == "O'Brien – nimi"


def test_source_normalization_hash_and_positions_are_stable() -> None:
    lf = "VARIABLE LABELS q1 'One'.\nVALUE LABELS q1 1 'Yes'."
    crlf = lf.replace("\n", "\r\n")
    assert normalize_spss_source(crlf) == lf
    assert spss_source_hash(crlf) == spss_source_hash(lf)
    program = parse_spss_syntax(crlf)
    assert program.commands[1].span.start.line == 2
    compilation = compile_spss_syntax(
        crlf, _schema(VariableDefinition("q1", "numeric"))
    )
    assert compilation.source_text_lf == lf
    assert compilation.source_hash == spss_source_hash(lf)
    assert compilation.plan_hash == compilation.plan.sha256()
    assert compilation.frontend_contract == "openstatspec-spss-syntax-frontend-v0.2"


def test_schema_commands_use_python_extension_contracts() -> None:
    compilation = compile_spss_syntax(
        "STRING note (A4).",
        _schema(VariableDefinition("q1", "numeric")),
    )

    assert compilation.plan.contract == "openstatspec-python-schema-change-plan-v0.1"
    assert compilation.frontend_contract == "openstatspec-python-schema-change-spss-v0.1"
    assert transform_module.TRANSFORMATION_PLAN_SCHEMA_CHANGE_CONTRACT == compilation.plan.contract
    assert transform_module.SPSS_FRONTEND_SCHEMA_CHANGE_CONTRACT == compilation.frontend_contract

def test_string_comparison_fails_closed_until_exact_collation_is_supported() -> None:
    error = _error(
        "COMPUTE flag = 0. IF (Name = 'alice') flag = 1.",
        _schema(VariableDefinition("Name", "string")),
    )
    assert error.code == "expression_type_unsupported"


def test_string_assignment_fails_closed_until_width_semantics_are_supported() -> None:
    error = _error(
        "COMPUTE Copy = Name.",
        _schema(VariableDefinition("Name", "string")),
    )
    assert error.code == "expression_type_unsupported"


def test_v02_frontend_stable_diagnostics_match_the_normative_profile() -> None:
    schema = _schema(VariableDefinition("q1", "numeric"))
    assert _error(
        "COMPUTE flag = 0. IF q1 = 1 flag = 1.", schema,
    ).code == "spss_syntax_error"
    assert _error(
        "IF (q1 = 1) flag = 1.", schema,
    ).code == "conditional_target_missing"
    assert _error(
        "FORMATS q1 (F2.1).", schema,
    ).code == "invalid_format"
    assert _error(
        "FORMATS q1 (F8.17).", schema,
    ).code == "invalid_format"
    assert _error(
        "FORMATS q1 (A8).", schema,
    ).code == "invalid_format"


def test_v01_plan_loader_preserves_official_contract_and_hash() -> None:
    plan = _compile("RECODE score (1 = 2).", _schema(VariableDefinition("score", "numeric"))).plan
    assert plan.contract == "openstatspec-transformation-plan-v0.1"
    assert transformation_plan_from_dict(plan.as_dict()).sha256() == plan.sha256()



@pytest.mark.parametrize(
    ("source", "code"),
    [
        ("FREQUENCIES q1.", "unsupported_spss_command"),
        ("COMMENT ignored.", "unsupported_spss_command"),
        ("* ignored.", "unsupported_spss_command"),
        ("RECODE q1 (1 = 0) /* ignored */.", "spss_syntax_error"),
        ("RECODE q1 (ELSE = 0) (1 = 1).", "else_not_last"),
        ("RECODE q1 (1 = 0) (ELSE = 1) (ELSE = 2).", "duplicate_else"),
        ("RECODE q1 (5 THRU 3 = 1).", "invalid_numeric_range"),
        ("VARIABLE LABELS missing 'No'.", "unknown_variable"),
    ],
)
def test_stable_failures(source: str, code: str) -> None:
    assert _error(
        source, _schema(VariableDefinition("q1", "numeric"))
    ).code == code


def test_arbitrary_sql_and_python_sources_fail_closed() -> None:
    schema = _schema(VariableDefinition("q1", "numeric"))
    assert _error(
        "SELECT * FROM q1.", schema,
    ).code == "unsupported_spss_command"
    assert _error(
        "PYTHON PROGRAM.", schema,
    ).code == "unsupported_spss_command"


def test_string_create_requires_declaration_before_mixed_type_diagnostic() -> None:
    error = _error(
        "RECODE color ('R' = 'red') INTO normalized.",
        _schema(VariableDefinition("color", "string")),
    )
    assert error.code == "string_target_requires_declaration"


def test_negative_zero_canonicalizes_and_collides_with_positive_zero() -> None:
    error = _error(
        "VALUE LABELS q1 -0 'Minus' 0 'Plus'.",
        _schema(VariableDefinition("q1", "numeric")),
    )
    assert error.code == "duplicate_value_label"
    assert TypedValue.binary64(-0.0).bits == "0000000000000000"


def test_strict_plan_loader_rejects_runtime_type_confusion() -> None:
    raw = {
        "contract": "openstatspec-transformation-plan-v0.1",
        "input_alias": "parent",
        "operations": [
            {
                "op": "set_variable_label",
                "variable": 7,
                "label": "bad",
            }
        ],
    }
    with pytest.raises(TransformationFrontendError) as caught:
        transformation_plan_from_dict(raw)
    assert caught.value.code == "invalid_transformation_plan"


def test_strict_plan_loader_rejects_unhashable_enum_values() -> None:
    typed_value = TypedValue.binary64(1).as_dict()
    literal = {"kind": "literal", "value": typed_value}
    variable = {"kind": "variable", "variable": "q1"}
    comparison = {
        "expression": "comparison",
        "left": variable,
        "operator": "=",
        "right": literal,
    }
    invalid_operations = [
        {
            "op": "conditional_assign",
            "condition": {**comparison, "operator": []},
            "target": "q1",
            "value": literal,
        },
        {
            "op": "conditional_assign",
            "condition": {
                "expression": "boolean",
                "operator": {},
                "operands": [comparison, comparison],
            },
            "target": "q1",
            "value": literal,
        },
        {
            "op": "assign",
            "target": "q2",
            "target_mode": [],
            "value": literal,
        },
        {
            "op": "set_measurement_level",
            "variable": "q1",
            "level": {},
        },
        {
            "op": "recode",
            "source": "q1",
            "target": "q2",
            "target_mode": [],
            "rules": [{
                "match": {"kind": "values", "values": [typed_value]},
                "result": {"kind": "literal", "value": typed_value},
            }],
            "unmatched": {"kind": "copy"},
        },
    ]

    raw_plans = [
        {
            "contract": "openstatspec-transformation-plan-v0.2",
            "input_alias": "parent",
            "operations": [operation],
        }
        for operation in invalid_operations
    ]
    raw_plans.append({
        "contract": [],
        "input_alias": "parent",
        "operations": [{"op": "execute"}],
    })

    for raw in raw_plans:
        with pytest.raises(TransformationFrontendError) as caught:
            transformation_plan_from_dict(raw)
        assert caught.value.code == "invalid_transformation_plan"


def test_v02_plan_and_schema_reject_decimal_format_that_cannot_fit() -> None:
    raw = {
        "contract": "openstatspec-transformation-plan-v0.2",
        "input_alias": "parent",
        "operations": [
            {
                "op": "set_format",
                "variable": "target",
                "family": "F",
                "width": 2,
                "decimals": 2,
            }
        ],
    }
    with pytest.raises(TransformationFrontendError) as caught:
        transformation_plan_from_dict(raw)
    assert caught.value.code == "invalid_format"
    with pytest.raises(ValueError, match="fit the width"):
        VariableDefinition(
            "target", "numeric", format_family="F",
            format_width=2, format_decimals=2,
        )


@pytest.mark.parametrize("contract", [
    "openstatspec-transformation-plan-v0.1",
    "openstatspec-transformation-plan-v0.2",
])
@pytest.mark.parametrize("operation", [
    CreateVariableOperation("note", "string", 8), DeleteVariableOperation("note"),
])
def test_official_plan_contracts_reject_schema_operations(contract, operation) -> None:
    with pytest.raises(TransformationFrontendError) as caught:
        transformation_plan_from_dict({
            "contract": contract, "input_alias": "parent",
            "operations": [operation.as_dict()],
        })
    assert caught.value.code == "invalid_transformation_plan"


def test_legacy_schema_plan_roundtrip_preserves_exact_hash() -> None:
    serialized = (
        '{"contract":"openstatspec-transformation-plan-v0.3","input_alias":"parent",'
        '"operations":[{"declared_string_width":4,"op":"create_variable",'
        '"storage_kind":"string","variable":"note"}]}'
    )
    raw = json.loads(serialized)
    legacy = transformation_plan_from_dict(raw)
    assert canonical_plan_json(raw) == legacy.canonical_json() == serialized
    assert canonical_plan_hash(raw) == legacy.sha256() == (
        "3c1933c6df1ea664d506d3b7879af5141f912181884129d2861bf19e44f4e131"
    )
    new = transformation_plan_from_dict({
        **raw, "contract": "openstatspec-python-schema-change-plan-v0.1",
    })
    assert new.operations == legacy.operations
    assert new.sha256() != legacy.sha256()


def test_spss_schema_commands_emit_python_extension_contract() -> None:
    schema = _schema(VariableDefinition("q1", "numeric"))
    assert bind_spss_syntax(
        parse_spss_syntax("STRING note (A8)."), schema,
    ).plan.contract == "openstatspec-python-schema-change-plan-v0.1"
    assert bind_spss_syntax(
        parse_spss_syntax("COMPUTE other = q1. DELETE VARIABLES q1."), schema,
    ).plan.contract == "openstatspec-python-schema-change-plan-v0.1"


def test_custom_nonempty_input_alias_is_canonical() -> None:
    plan = bind_spss_syntax(
        parse_spss_syntax("VARIABLE LABELS q1 'One'."),
        _schema(VariableDefinition("q1", "numeric")),
        input_alias="survey",
    ).plan
    assert plan.input_alias == "survey"


@pytest.mark.parametrize(
    ("source", "schema"),
    [
        (
            "STRING first TO last (A8).",
            _schema(
                VariableDefinition("first", "numeric"),
                VariableDefinition("last", "numeric"),
            ),
        ),
        (
            "DELETE VARIABLES first TO last.",
            _schema(
                VariableDefinition("first", "numeric"),
                VariableDefinition("last", "numeric"),
            ),
        ),
    ],
)
def test_string_and_delete_variables_reject_unsupported_to_ranges(
    source: str, schema: VariableSchema,
) -> None:
    assert _error(source, schema).code == "unsupported_spss_feature"


def test_delete_final_variable_requires_a_later_explicit_create() -> None:
    schema = _schema(VariableDefinition("only", "numeric"))

    assert _error("DELETE VARIABLES only.", schema).code == "cannot_delete_last_variable"

    bound = _compile("DELETE VARIABLES only. STRING replacement (A3).", schema)
    assert bound.plan.operations == (
        DeleteVariableOperation("only"),
        CreateVariableOperation("replacement", "string", 3),
    )
    assert bound.output_schema.variables == (
        VariableDefinition("replacement", "string", declared_string_width=3),
    )


def test_delete_final_variable_allows_a_later_compute_create() -> None:
    schema = _schema(VariableDefinition("only", "numeric"))

    bound = _compile("DELETE VARIABLES only. COMPUTE replacement = 1.", schema)

    assert bound.output_schema.variables == (
        VariableDefinition("replacement", "numeric"),
    )


def test_recode_string_literals_respect_declared_width() -> None:
    schema = _schema(VariableDefinition(
        "note", "string", declared_string_width=3,
    ))

    assert _error("RECODE note ('a' = 'abcd').", schema).code == "string_width_exceeded"
    assert _compile("RECODE note ('a' = '\u00e4b').", schema).plan.operations


def test_recode_copy_preserves_source_declared_width() -> None:
    schema = _schema(VariableDefinition(
        "note", "string", declared_string_width=3,
    ))

    bound = _compile("RECODE note ('yes' = COPY).", schema)
    assert bound.output_schema == schema


@pytest.mark.parametrize("workload", ["execute", "labels"])
def test_generic_binding_10k_has_linear_bookkeeping(workload) -> None:
    size = 10_000
    budget = 10 * (size + size)
    probes = 0

    class Name(str):
        def casefold(self):
            nonlocal probes
            probes += 1
            assert probes <= budget, f"variable-name casefold probes: {probes} > {budget}"
            return super().casefold()

    class Operations(tuple):
        def __getitem__(self, key):
            nonlocal probes
            if isinstance(key, slice):
                probes += len(range(*key.indices(len(self))))
                assert probes <= budget, f"operation suffix entries: {probes} > {budget}"
            return super().__getitem__(key)

    schema = _schema(*(VariableDefinition(Name(f"V{i}"), "numeric") for i in range(size)))
    operations = (
        Operations((ExecuteOperation(),) * size) if workload == "execute"
        else tuple(SetVariableLabelOperation(f"v{i}", "L") for i in range(size))
    )
    plan = TransformationPlan(operations)
    probes = 0  # Count only the public bind, not input construction.
    bound = bind_transformation_plan(plan, schema)
    assert bound.plan == plan
    assert bound.output_schema == _schema(*(
        VariableDefinition(f"V{i}", "numeric", variable_label="L" if workload == "labels" else None)
        for i in range(size)
    ))


@pytest.mark.parametrize("create", [
    CreateVariableOperation("replacement", "numeric"),
    AssignOperation("replacement", "create", Operand("literal", value=TypedValue.binary64(1))),
], ids=["explicit", "assign"])
def test_generic_distant_create_preserves_first_error_and_empty_schema_exception(create) -> None:
    schema = _schema(VariableDefinition("Only", "numeric"))
    prefix = (DeleteVariableOperation("oNLY"),) + (ExecuteOperation(),) * 100
    plan = TransformationPlan(prefix + (create,), contract="openstatspec-transformation-plan-v0.3")
    assert bind_transformation_plan(plan, schema).output_schema == _schema(
        VariableDefinition("replacement", "numeric"),
    )
    plan = TransformationPlan(
        prefix + (create, SetVariableLabelOperation("missing", "L"), create),
        contract=plan.contract,
    )
    with pytest.raises(TransformationFrontendError) as caught:
        bind_transformation_plan(plan, schema)
    assert caught.value.as_dict() == {
        "code": "unknown_variable",
        "detail": "Variable 'missing' is not present in the current schema.",
        "details": {"variable": "missing"},
    }


@pytest.mark.parametrize("later", [(), (RecodeOperation(
    source="missing", target="replacement", target_mode="create",
    rules=(RecodeRule(RecodeMatch("values", (TypedValue.binary64(1),)),
                      RecodeResult("literal", TypedValue.binary64(0))),),
    unmatched=RecodeResult("copy"),
),)], ids=["no-create", "recode-create"])
def test_generic_last_delete_precedes_later_lookup_error(later) -> None:
    plan = TransformationPlan(
        (DeleteVariableOperation("oNLY"), SetVariableLabelOperation("missing", "L"))
        + (ExecuteOperation(),) * 100 + later,
        contract="openstatspec-transformation-plan-v0.3",
    )
    with pytest.raises(TransformationFrontendError) as caught:
        bind_transformation_plan(plan, _schema(VariableDefinition("Only", "numeric")))
    assert caught.value.as_dict() == {
        "code": "cannot_delete_last_variable",
        "detail": "A dataset must retain at least one variable.",
        "details": {"variable": "Only"},
    }


def test_generic_delete_recreate_appends_with_new_spelling_and_metadata() -> None:
    plan = TransformationPlan((
        DeleteVariableOperation("oNLY"),
        CreateVariableOperation("ONLY", "string", 3),
        SetVariableLabelOperation("only", "New"),
    ), contract="openstatspec-transformation-plan-v0.3")
    bound = bind_transformation_plan(plan, _schema(
        VariableDefinition("Only", "numeric", variable_label="Old"),
        VariableDefinition("Keep", "numeric"),
    ))
    assert bound.output_schema == _schema(
        VariableDefinition("Keep", "numeric"),
        VariableDefinition("ONLY", "string", variable_label="New", declared_string_width=3),
    )


def test_literal_unicode_canonical_plan_vector() -> None:
    plan = TransformationPlan((SetVariableLabelOperation("Only", "Täpselt"),), input_alias="survey")
    assert plan.canonical_bytes() == (
        '{"contract":"openstatspec-transformation-plan-v0.2","input_alias":"survey",'
        '"operations":[{"label":"Täpselt","op":"set_variable_label","variable":"Only"}]}'
    ).encode("utf-8")
    assert plan.sha256() == "2ab3bf3c6dd2c21ce0fed076d43c49d93b6cc38e3e38529a18b7563286af9e03"


def test_generic_plan_binding_validates_sequential_schema_state() -> None:
    plan = TransformationPlan((
        RecodeOperation(
            source="q1",
            target="q1_binary",
            target_mode="create",
            rules=(
                RecodeRule(
                    RecodeMatch("values", (TypedValue.binary64(1),)),
                    RecodeResult("literal", TypedValue.binary64(1)),
                ),
            ),
            unmatched=RecodeResult("literal", TypedValue.binary64(0)),
        ),
        SetVariableLabelOperation("q1_binary", "Binary response"),
    ))

    bound = bind_transformation_plan(
        plan, _schema(VariableDefinition("q1", "numeric"))
    )

    assert [variable.name for variable in bound.output_schema.variables] == [
        "q1",
        "q1_binary",
    ]
    assert bound.output_schema.variables[-1].variable_label == "Binary response"
