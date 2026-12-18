"""MCP Server for reading, inspecting, editing, creating, and converting DXF/DWG CAD files."""

from __future__ import annotations

import json
from typing import Any

from mcp.server.fastmcp import FastMCP

import cad_ops
import dwg_converter

mcp = FastMCP("dxf-dwg-mcp")


def _dump(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


@mcp.tool()
def get_converter_status() -> str:
    """Check whether DWG <-> DXF converters (ODA File Converter / LibreDWG) are installed."""
    return _dump(dwg_converter.get_converter_status())


@mcp.tool()
def inspect_drawing(file_path: str) -> str:
    """Inspect a DXF or DWG file and return metadata, units, layers, blocks, layouts, entity counts, and extents."""
    return _dump(cad_ops.inspect_drawing(file_path))


@mcp.tool()
def list_layers(file_path: str) -> str:
    """List all layers and their color, linetype, lineweight, on/off, locked, and frozen states."""
    return _dump(cad_ops.list_layers(file_path))


@mcp.tool()
def query_entities(
    file_path: str,
    entity_type: str | None = None,
    layer: str | None = None,
    layout: str = "Model",
    limit: int = 100,
    offset: int = 0,
) -> str:
    """Query CAD entities with optional type (LINE, CIRCLE, ARC, LWPOLYLINE, TEXT, MTEXT, INSERT...) and layer filters."""
    return _dump(
        cad_ops.query_entities(
            file_path=file_path,
            entity_type=entity_type,
            layer=layer,
            layout=layout,
            limit=limit,
            offset=offset,
        )
    )


@mcp.tool()
def search_text(
    file_path: str,
    query: str,
    case_sensitive: bool = False,
    layout: str = "Model",
    limit: int = 100,
) -> str:
    """Search TEXT, MTEXT, and block INSERT attributes in a DXF/DWG file."""
    return _dump(
        cad_ops.search_text(
            file_path=file_path,
            query=query,
            case_sensitive=case_sensitive,
            layout=layout,
            limit=limit,
        )
    )


@mcp.tool()
def create_drawing(output_path: str, dxf_version: str = "R2018", units: str = "mm") -> str:
    """Create a new blank DXF (or DWG if converter is installed) drawing."""
    return _dump(cad_ops.create_drawing(output_path=output_path, dxf_version=dxf_version, units=units))


@mcp.tool()
def manage_layer(
    file_path: str,
    layer_name: str,
    color: int = 7,
    linetype: str = "Continuous",
    lineweight: int | None = None,
    is_on: bool = True,
    is_locked: bool = False,
    is_frozen: bool = False,
    output_path: str | None = None,
) -> str:
    """Create or update a layer in a DXF/DWG file. Omit output_path to modify in place."""
    return _dump(
        cad_ops.manage_layer(
            file_path=file_path,
            layer_name=layer_name,
            color=color,
            linetype=linetype,
            lineweight=lineweight,
            is_on=is_on,
            is_locked=is_locked,
            is_frozen=is_frozen,
            output_path=output_path,
        )
    )


@mcp.tool()
def add_entities(
    file_path: str,
    entities: list[dict[str, Any]],
    output_path: str | None = None,
    layout: str = "Model",
) -> str:
    """Batch-add entities (LINE, CIRCLE, ARC, POINT, LWPOLYLINE, TEXT, MTEXT, INSERT) to a DXF/DWG file."""
    return _dump(
        cad_ops.add_entities(
            file_path=file_path,
            entities=entities,
            output_path=output_path,
            layout=layout,
        )
    )


@mcp.tool()
def update_entity(
    file_path: str,
    handle: str,
    properties: dict[str, Any],
    output_path: str | None = None,
) -> str:
    """Update an entity's properties (layer, color, linetype, text, coordinates, radius, etc.) by its DXF handle."""
    return _dump(
        cad_ops.update_entity(
            file_path=file_path,
            handle=handle,
            properties=properties,
            output_path=output_path,
        )
    )


@mcp.tool()
def delete_entities(
    file_path: str,
    handles: list[str],
    output_path: str | None = None,
) -> str:
    """Delete one or more entities by their DXF handles."""
    return _dump(cad_ops.delete_entities(file_path=file_path, handles=handles, output_path=output_path))


@mcp.tool()
def convert_file(input_path: str, output_path: str, target_version: str | None = None) -> str:
    """Convert between DXF and DWG formats, or convert a DXF file to another DXF version (R12..R2018)."""
    return _dump(cad_ops.convert_file(input_path=input_path, output_path=output_path, target_version=target_version))


@mcp.tool()
def export_to_svg(file_path: str, output_svg_path: str, layout: str = "Model") -> str:
    """Render a DXF/DWG layout to an SVG file (requires optional matplotlib dependency)."""
    return _dump(cad_ops.export_to_svg(file_path=file_path, output_svg_path=output_svg_path, layout=layout))


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
