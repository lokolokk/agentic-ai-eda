"""Reply schemas: what Qwen must answer in, and the code checks on each operation."""

import pytest
from pydantic import ValidationError

from eda_agent.schemas import InspectorReply, Operation, PlannerReply, is_lossless, strict_schema

ALLOWED_KEYWORDS = {
    "type",
    "properties",
    "required",
    "additionalProperties",
    "items",
    "enum",
    "description",
}


def walk(node: dict, path: str = "$"):
    yield path, node
    for name, child in node.get("properties", {}).items():
        yield from walk(child, f"{path}.{name}")
    if "items" in node:
        yield from walk(node["items"], f"{path}[]")


@pytest.mark.parametrize("reply", [InspectorReply, PlannerReply])
def test_reply_schema_uses_only_keywords_qwen_strict_mode_accepts(reply: type) -> None:
    for path, node in walk(strict_schema(reply)):
        assert set(node) <= ALLOWED_KEYWORDS, f"{path}: {set(node) - ALLOWED_KEYWORDS}"
        if node.get("type") == "object":
            assert node["additionalProperties"] is False, path
            assert sorted(node["required"]) == sorted(node["properties"]), path


@pytest.mark.parametrize("reply", [InspectorReply, PlannerReply])
def test_reply_models_refuse_extra_keys(reply: type) -> None:
    with pytest.raises(ValidationError):
        reply.model_validate({**_empty(reply), "surprise": 1})


def _empty(reply: type) -> dict:
    return {name: [] for name in strict_schema(reply)["properties"]}


def op(**fields: object) -> dict:
    base = {
        "issue_id": "I1",
        "op": "trim_whitespace",
        "column": "Description",
        "operator": "",
        "value": "",
        "method": "",
        "target_type": "",
        "mapping": [],
        "reason": "extra spaces",
    }
    return {**base, **fields}


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"op": "fill_missing", "column": "CustomerID"}, "fill_missing needs method"),
        ({"op": "fill_missing", "method": "fixed"}, "fill_missing with fixed needs value"),
        ({"op": "fill_missing", "method": "iqr"}, "fill_missing method must be one of"),
        ({"op": "parse_type"}, "parse_type needs target_type"),
        ({"op": "merge_categories"}, "merge_categories needs mapping"),
        ({"op": "cap_outliers", "column": "Quantity"}, "cap_outliers needs method"),
        ({"op": "drop_rows_where"}, "drop_rows_where needs operator"),
        ({"op": "drop_rows_where", "operator": "=="}, "drop_rows_where with == needs value"),
        ({"op": "drop_duplicates"}, "drop_duplicates works on the whole table"),
        ({"op": "trim_whitespace", "column": ""}, "trim_whitespace needs column"),
    ],
)
def test_an_operation_missing_a_parameter_says_which(fields: dict, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Operation.model_validate(op(**fields))


def test_parameters_an_operation_does_not_use_are_cleared() -> None:
    operation = Operation.model_validate(
        op(op="drop_rows_where", column="UnitPrice", operator="==", value="0", method="median")
    )

    assert (operation.operator, operation.value, operation.method) == ("==", "0", "")


def test_drop_rows_where_missing_needs_no_value() -> None:
    operation = Operation.model_validate(
        op(op="drop_rows_where", column="CustomerID", operator="is_missing")
    )

    assert (operation.operator, operation.value) == ("is_missing", "")


def test_merge_categories_takes_old_new_pairs() -> None:
    operation = Operation.model_validate(
        op(op="merge_categories", column="state", mapping=[{"old": "al", "new": "AL"}])
    )

    assert [(pair.old, pair.new) for pair in operation.mapping] == [("al", "AL")]


@pytest.mark.parametrize(
    ("fields", "all_convert", "lossless"),
    [
        ({"op": "trim_whitespace"}, False, True),
        ({"op": "parse_type", "target_type": "text"}, True, True),
        ({"op": "parse_type", "target_type": "integer"}, False, False),
        ({"op": "blank_to_missing"}, True, False),
        ({"op": "drop_duplicates", "column": ""}, True, False),
    ],
)
def test_only_trim_and_a_clean_type_parse_are_lossless(
    fields: dict, all_convert: bool, lossless: bool
) -> None:
    assert is_lossless(Operation.model_validate(op(**fields)), all_convert=all_convert) is lossless
