from tree_sitter import Language, Parser
import tree_sitter_javascript


_JAVASCRIPT = Language(tree_sitter_javascript.language())
_MODULE_NODE_TYPES = {"import_statement", "export_statement"}


def _walk(node):
    yield node
    for child in node.children:
        yield from _walk(child)


def hero_source_error(source: str) -> str:
    """Return a public-safe validation error for custom React/JSX source."""

    if not source.strip():
        return "Add React source before publishing."

    source_bytes = source.encode("utf-8")
    tree = Parser(_JAVASCRIPT).parse(source_bytes)
    nodes = list(_walk(tree.root_node))
    syntax_error = next(
        (node for node in nodes if node.type == "ERROR" or node.is_missing),
        None,
    )
    if syntax_error is not None or tree.root_node.has_error:
        point = (syntax_error or tree.root_node).start_point
        return (
            "React source has a syntax error near "
            f"line {point.row + 1}, column {point.column + 1}."
        )

    if any(node.type in _MODULE_NODE_TYPES for node in nodes):
        return (
            "React source cannot use import or export statements. "
            "Load approved packages through bilzing.libraries.import()."
        )

    calls_render = any(
        node.type == "call_expression"
        and (function := node.child_by_field_name("function")) is not None
        and function.type == "identifier"
        and source_bytes[function.start_byte:function.end_byte] == b"render"
        for node in nodes
    )
    if not calls_render:
        return "React source must call render(...) before it can be published."

    return ""
