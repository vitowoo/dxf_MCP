"""Core DXF/DWG read, inspect, edit, create, and render operations built on ezdxf."""

from __future__ import annotations

import tempfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import ezdxf
from ezdxf import bbox, units as ezdxf_units
from ezdxf.document import Drawing
from ezdxf.entities import DXFEntity

from dwg_converter import dwg_to_dxf, dxf_to_dwg

# ezdxf 1.3+ no longer exposes UNITLESS; unitless drawing units are 0.
UNITLESS = getattr(ezdxf_units, "UNITLESS", 0)

UNIT_MAP = {
    "unitless": UNITLESS,
    "in": ezdxf_units.IN,
    "ft": ezdxf_units.FT,
    "mi": ezdxf_units.MI,
    "mm": ezdxf_units.MM,
    "cm": ezdxf_units.CM,
    "m": ezdxf_units.M,
    "km": ezdxf_units.KM,
}

UNIT_LABELS = {
    UNITLESS: "unitless",
    ezdxf_units.IN: "in",
    ezdxf_units.FT: "ft",
    ezdxf_units.MI: "mi",
    ezdxf_units.MM: "mm",
    ezdxf_units.CM: "cm",
    ezdxf_units.M: "m",
    ezdxf_units.KM: "km",
}

SUPPORTED_DXF_VERSIONS = {"R12", "R2000", "R2004", "R2007", "R2010", "R2013", "R2018"}


def _point_to_list(pt: Any) -> list[float]:
    return [round(float(pt[0]), 6), round(float(pt[1]), 6), round(float(pt[2]), 6) if len(pt) > 2 else 0.0]


def _normalize_point(pt: list[float] | tuple[float, ...]) -> tuple[float, ...]:
    if len(pt) == 2:
        return (float(pt[0]), float(pt[1]))
    if len(pt) >= 3:
        return (float(pt[0]), float(pt[1]), float(pt[2]))
    raise ValueError(f"Point must have 2 or 3 coordinates, got {pt!r}")


@contextmanager
def open_drawing(file_path: str | Path) -> Iterator[Drawing]:
    """Load a DXF or DWG drawing transparently into an ezdxf Drawing."""
    path = Path(file_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"CAD file not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".dxf":
        yield ezdxf.readfile(str(path))
    elif suffix == ".dwg":
        with tempfile.TemporaryDirectory(prefix="dwg_read_") as tmp_dir:
            tmp_dxf = Path(tmp_dir) / f"{path.stem}.dxf"
            dwg_to_dxf(path, tmp_dxf)
            yield ezdxf.readfile(str(tmp_dxf))
    else:
        raise ValueError(f"Unsupported file extension {suffix!r}. Expected .dxf or .dwg.")


def save_drawing(doc: Drawing, output_path: str | Path, dxf_version: str | None = None) -> Path:
    """Save an ezdxf Drawing to DXF or DWG."""
    dst = Path(output_path).expanduser().resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    target_ver = (dxf_version or doc.dxfversion or "R2018").upper()
    if target_ver.startswith("AC"):
        target_ver = {
            "AC1009": "R12",
            "AC1015": "R2000",
            "AC1018": "R2004",
            "AC1021": "R2007",
            "AC1024": "R2010",
            "AC1027": "R2013",
            "AC1032": "R2018",
        }.get(target_ver, "R2018")

    suffix = dst.suffix.lower()
    if suffix == ".dxf":
        doc.saveas(str(dst))
        return dst
    if suffix == ".dwg":
        with tempfile.TemporaryDirectory(prefix="dwg_write_") as tmp_dir:
            tmp_dxf = Path(tmp_dir) / f"{dst.stem}.dxf"
            doc.saveas(str(tmp_dxf))
            dxf_to_dwg(tmp_dxf, dst, target_version=target_ver)
        return dst
    raise ValueError(f"Unsupported output extension {suffix!r}. Expected .dxf or .dwg.")


def _get_layout(doc: Drawing, layout_name: str = "Model"):
    if layout_name.lower() in {"model", "modelspace"}:
        return doc.modelspace()
    if layout_name in doc.layouts:
        return doc.layouts.get(layout_name)
    raise ValueError(f"Layout {layout_name!r} not found. Available layouts: {list(doc.layouts.names())}")


def serialize_entity(entity: DXFEntity) -> dict[str, Any]:
    """Convert an ezdxf entity into a compact JSON-serializable dict."""
    dxftype = entity.dxftype()
    dxf = entity.dxf
    data: dict[str, Any] = {
        "handle": dxf.get("handle"),
        "type": dxftype,
        "layer": dxf.get("layer", "0"),
        "color": dxf.get("color", 256),  # 256 = BYLAYER
    }
    if dxf.hasattr("linetype"):
        data["linetype"] = dxf.get("linetype")

    if dxftype == "LINE":
        data["start"] = _point_to_list(dxf.start)
        data["end"] = _point_to_list(dxf.end)
    elif dxftype == "CIRCLE":
        data["center"] = _point_to_list(dxf.center)
        data["radius"] = round(float(dxf.radius), 6)
    elif dxftype == "ARC":
        data["center"] = _point_to_list(dxf.center)
        data["radius"] = round(float(dxf.radius), 6)
        data["start_angle"] = round(float(dxf.start_angle), 4)
        data["end_angle"] = round(float(dxf.end_angle), 4)
    elif dxftype == "POINT":
        data["location"] = _point_to_list(dxf.location)
    elif dxftype == "LWPOLYLINE":
        data["points"] = [[round(float(p[0]), 6), round(float(p[1]), 6)] for p in entity.get_points("xy")]
        data["closed"] = bool(entity.closed)
    elif dxftype == "POLYLINE":
        data["points"] = [_point_to_list(v.dxf.location) for v in entity.vertices]
        data["closed"] = bool(entity.is_closed)
    elif dxftype == "TEXT":
        data["text"] = dxf.get("text", "")
        data["insert"] = _point_to_list(dxf.insert)
        data["height"] = round(float(dxf.get("height", 2.5)), 4)
        data["rotation"] = round(float(dxf.get("rotation", 0.0)), 4)
    elif dxftype == "MTEXT":
        data["text"] = entity.plain_text() if hasattr(entity, "plain_text") else entity.text
        data["raw_text"] = entity.text
        data["insert"] = _point_to_list(dxf.insert)
        data["char_height"] = round(float(dxf.get("char_height", 2.5)), 4)
        data["rotation"] = round(float(dxf.get("rotation", 0.0)), 4)
    elif dxftype == "INSERT":
        data["block_name"] = dxf.name
        data["insert"] = _point_to_list(dxf.insert)
        data["scale"] = [
            round(float(dxf.get("xscale", 1.0)), 4),
            round(float(dxf.get("yscale", 1.0)), 4),
            round(float(dxf.get("zscale", 1.0)), 4),
        ]
        data["rotation"] = round(float(dxf.get("rotation", 0.0)), 4)
        attribs = {a.dxf.tag: a.dxf.text for a in entity.attribs}
        if attribs:
            data["attributes"] = attribs
    elif dxftype == "DIMENSION":
        data["dimtype"] = dxf.get("dimtype")
        if dxf.hasattr("text"):
            data["text"] = dxf.get("text")
        if hasattr(entity, "get_measurement"):
            try:
                meas = entity.get_measurement()
                data["measurement"] = round(float(meas), 6) if isinstance(meas, (int, float)) else str(meas)
            except Exception:
                pass
    elif dxftype == "SPLINE":
        data["degree"] = dxf.get("degree")
        data["closed"] = bool(entity.closed)
        data["control_point_count"] = len(entity.control_points)

    return data


def inspect_drawing(file_path: str) -> dict[str, Any]:
    """Return high-level metadata, entity counts, layers, blocks, layouts, and extents."""
    path = Path(file_path).expanduser().resolve()
    with open_drawing(path) as doc:
        msp = doc.modelspace()
        counts = Counter(e.dxftype() for e in msp)

        ext_info = None
        try:
            ext = bbox.extents(msp)
            if ext.has_data:
                ext_info = {
                    "min": _point_to_list(ext.extmin),
                    "max": _point_to_list(ext.extmax),
                    "size": [
                        round(float(ext.size.x), 6),
                        round(float(ext.size.y), 6),
                        round(float(ext.size.z), 6),
                    ],
                }
        except Exception:
            ext_info = None

        insunits = doc.header.get("$INSUNITS", 0)
        blocks = [b.name for b in doc.blocks if not b.name.startswith("*")]

        return {
            "file": str(path),
            "format": path.suffix.lower().lstrip("."),
            "dxf_version": doc.dxfversion,
            "units": UNIT_LABELS.get(insunits, f"code:{insunits}"),
            "layouts": list(doc.layouts.names()),
            "layer_count": len(doc.layers),
            "layers": [layer.dxf.name for layer in doc.layers],
            "block_count": len(blocks),
            "blocks": blocks[:100],
            "modelspace_entity_count": sum(counts.values()),
            "entity_counts_by_type": dict(counts.most_common()),
            "modelspace_extents": ext_info,
        }


def list_layers(file_path: str) -> list[dict[str, Any]]:
    """Return detailed properties for every layer in the drawing."""
    with open_drawing(file_path) as doc:
        result: list[dict[str, Any]] = []
        for layer in doc.layers:
            result.append({
                "name": layer.dxf.name,
                "color": int(layer.dxf.get("color", 7)),
                "linetype": str(layer.dxf.get("linetype", "Continuous")),
                "lineweight": int(layer.dxf.get("lineweight", -3)),
                "is_on": bool(layer.is_on()),
                "is_locked": bool(layer.is_locked()),
                "is_frozen": bool(layer.is_frozen()),
            })
        return result


def query_entities(
    file_path: str,
    entity_type: str | None = None,
    layer: str | None = None,
    layout: str = "Model",
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    """Query entities in a layout with optional type/layer filters and pagination."""
    type_filter = entity_type.upper() if entity_type else None
    with open_drawing(file_path) as doc:
        space = _get_layout(doc, layout)
        matches: list[DXFEntity] = []
        for entity in space:
            if type_filter and entity.dxftype() != type_filter:
                continue
            if layer and entity.dxf.get("layer", "0") != layer:
                continue
            matches.append(entity)

        total = len(matches)
        safe_offset = max(0, offset)
        safe_limit = max(1, min(limit, 500))
        page = matches[safe_offset : safe_offset + safe_limit]

        return {
            "layout": layout,
            "total_matches": total,
            "offset": safe_offset,
            "limit": safe_limit,
            "returned": len(page),
            "entities": [serialize_entity(e) for e in page],
        }


def search_text(
    file_path: str,
    query: str,
    case_sensitive: bool = False,
    layout: str = "Model",
    limit: int = 100,
) -> dict[str, Any]:
    """Search TEXT, MTEXT, and block INSERT attribute values."""
    needle = query if case_sensitive else query.lower()
    hits: list[dict[str, Any]] = []

    def _match(text: str) -> bool:
        return (needle in text) if case_sensitive else (needle in text.lower())

    with open_drawing(file_path) as doc:
        space = _get_layout(doc, layout)
        for entity in space:
            if len(hits) >= limit:
                break
            dxftype = entity.dxftype()
            if dxftype == "TEXT":
                content = str(entity.dxf.get("text", ""))
                if _match(content):
                    hits.append(serialize_entity(entity))
            elif dxftype == "MTEXT":
                content = entity.plain_text() if hasattr(entity, "plain_text") else str(entity.text)
                if _match(content):
                    hits.append(serialize_entity(entity))
            elif dxftype == "INSERT":
                matched_attribs = {
                    a.dxf.tag: a.dxf.text for a in entity.attribs if _match(str(a.dxf.text)) or _match(str(a.dxf.tag))
                }
                if matched_attribs:
                    item = serialize_entity(entity)
                    item["matched_attributes"] = matched_attribs
                    hits.append(item)

    return {"query": query, "layout": layout, "match_count": len(hits), "matches": hits}


def create_drawing(output_path: str, dxf_version: str = "R2018", units: str = "mm") -> dict[str, Any]:
    """Create a new blank DXF (or DWG) file."""
    ver = dxf_version.upper()
    if ver not in SUPPORTED_DXF_VERSIONS:
        raise ValueError(f"Unsupported DXF version {ver!r}. Choose from {sorted(SUPPORTED_DXF_VERSIONS)}.")

    doc = ezdxf.new(dxfversion=ver, setup=True)
    unit_code = UNIT_MAP.get(units.lower(), ezdxf_units.MM)
    doc.units = unit_code
    saved = save_drawing(doc, output_path, dxf_version=ver)
    return {
        "created": str(saved),
        "dxf_version": ver,
        "units": UNIT_LABELS.get(unit_code, units),
    }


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
) -> dict[str, Any]:
    """Create a new layer or update properties of an existing layer."""
    dst = output_path or file_path
    with open_drawing(file_path) as doc:
        existed = layer_name in doc.layers
        if existed:
            layer = doc.layers.get(layer_name)
        else:
            layer = doc.layers.add(layer_name)

        layer.dxf.color = int(color)
        if linetype in doc.linetypes:
            layer.dxf.linetype = linetype
        if lineweight is not None:
            layer.dxf.lineweight = int(lineweight)

        layer.on() if is_on else layer.off()
        layer.lock() if is_locked else layer.unlock()
        layer.freeze() if is_frozen else layer.thaw()

        saved = save_drawing(doc, dst)
        return {
            "action": "updated" if existed else "created",
            "layer": layer_name,
            "file": str(saved),
        }


def _add_single_entity(doc: Drawing, space: Any, spec: dict[str, Any]) -> DXFEntity:
    etype = str(spec.get("type", "")).upper()
    if not etype:
        raise ValueError("Each entity spec must include a 'type' field.")

    dxfattribs: dict[str, Any] = {}
    if "layer" in spec:
        layer_name = str(spec["layer"])
        if layer_name not in doc.layers:
            doc.layers.add(layer_name)
        dxfattribs["layer"] = layer_name
    if "color" in spec:
        dxfattribs["color"] = int(spec["color"])
    if "linetype" in spec and str(spec["linetype"]) in doc.linetypes:
        dxfattribs["linetype"] = str(spec["linetype"])

    if etype == "LINE":
        return space.add_line(
            _normalize_point(spec["start"]),
            _normalize_point(spec["end"]),
            dxfattribs=dxfattribs,
        )
    if etype == "CIRCLE":
        return space.add_circle(
            _normalize_point(spec["center"]),
            float(spec["radius"]),
            dxfattribs=dxfattribs,
        )
    if etype == "ARC":
        return space.add_arc(
            _normalize_point(spec["center"]),
            float(spec["radius"]),
            float(spec["start_angle"]),
            float(spec["end_angle"]),
            dxfattribs=dxfattribs,
        )
    if etype == "POINT":
        return space.add_point(_normalize_point(spec["location"]), dxfattribs=dxfattribs)
    if etype == "LWPOLYLINE":
        pts = [(float(p[0]), float(p[1])) for p in spec["points"]]
        closed = bool(spec.get("closed", False))
        return space.add_lwpolyline(pts, close=closed, dxfattribs=dxfattribs)
    if etype == "TEXT":
        dxfattribs["height"] = float(spec.get("height", 2.5))
        if "rotation" in spec:
            dxfattribs["rotation"] = float(spec["rotation"])
        entity = space.add_text(str(spec["text"]), dxfattribs=dxfattribs)
        entity.set_placement(_normalize_point(spec["insert"]))
        return entity
    if etype == "MTEXT":
        dxfattribs["char_height"] = float(spec.get("char_height", spec.get("height", 2.5)))
        if "rotation" in spec:
            dxfattribs["rotation"] = float(spec["rotation"])
        if "width" in spec:
            dxfattribs["width"] = float(spec["width"])
        entity = space.add_mtext(str(spec["text"]), dxfattribs=dxfattribs)
        entity.set_location(_normalize_point(spec["insert"]))
        return entity
    if etype == "INSERT":
        block_name = str(spec["block_name"])
        if block_name not in doc.blocks:
            raise ValueError(f"Block {block_name!r} does not exist in the drawing.")
        scale = spec.get("scale", [1.0, 1.0, 1.0])
        if isinstance(scale, (int, float)):
            dxfattribs["xscale"] = dxfattribs["yscale"] = dxfattribs["zscale"] = float(scale)
        else:
            dxfattribs["xscale"] = float(scale[0])
            dxfattribs["yscale"] = float(scale[1]) if len(scale) > 1 else float(scale[0])
            dxfattribs["zscale"] = float(scale[2]) if len(scale) > 2 else 1.0
        if "rotation" in spec:
            dxfattribs["rotation"] = float(spec["rotation"])
        return space.add_blockref(block_name, _normalize_point(spec["insert"]), dxfattribs=dxfattribs)

    raise ValueError(
        f"Unsupported entity type {etype!r}. Supported: LINE, CIRCLE, ARC, POINT, LWPOLYLINE, TEXT, MTEXT, INSERT."
    )


def add_entities(
    file_path: str,
    entities: list[dict[str, Any]],
    output_path: str | None = None,
    layout: str = "Model",
) -> dict[str, Any]:
    """Batch-add entities to a drawing layout."""
    dst = output_path or file_path
    with open_drawing(file_path) as doc:
        space = _get_layout(doc, layout)
        added = [serialize_entity(_add_single_entity(doc, space, spec)) for spec in entities]
        saved = save_drawing(doc, dst)
        return {"file": str(saved), "layout": layout, "added_count": len(added), "entities": added}


def update_entity(
    file_path: str,
    handle: str,
    properties: dict[str, Any],
    output_path: str | None = None,
) -> dict[str, Any]:
    """Update common properties of an entity identified by its DXF handle."""
    dst = output_path or file_path
    with open_drawing(file_path) as doc:
        entity = doc.entitydb.get(handle.upper())
        if entity is None:
            raise KeyError(f"Entity with handle {handle!r} not found.")

        for key, value in properties.items():
            if key == "layer":
                layer_name = str(value)
                if layer_name not in doc.layers:
                    doc.layers.add(layer_name)
                entity.dxf.layer = layer_name
            elif key == "color":
                entity.dxf.color = int(value)
            elif key == "linetype":
                if str(value) not in doc.linetypes:
                    raise ValueError(f"Linetype {value!r} not found in drawing.")
                entity.dxf.linetype = str(value)
            elif key == "text":
                if entity.dxftype() == "MTEXT":
                    entity.text = str(value)
                elif entity.dxftype() == "TEXT":
                    entity.dxf.text = str(value)
                else:
                    raise ValueError(f"Entity type {entity.dxftype()} does not support 'text'.")
            elif key in {"start", "end", "center", "insert", "location"}:
                setattr(entity.dxf, key, _normalize_point(value))
            elif key in {"radius", "height", "char_height", "rotation", "start_angle", "end_angle"}:
                setattr(entity.dxf, key, float(value))
            elif key == "closed" and entity.dxftype() == "LWPOLYLINE":
                entity.closed = bool(value)
            else:
                raise ValueError(f"Unsupported property {key!r} for update_entity.")

        updated = serialize_entity(entity)
        saved = save_drawing(doc, dst)
        return {"file": str(saved), "entity": updated}


def delete_entities(
    file_path: str,
    handles: list[str],
    output_path: str | None = None,
) -> dict[str, Any]:
    """Delete one or more entities by DXF handle."""
    dst = output_path or file_path
    deleted: list[str] = []
    not_found: list[str] = []

    with open_drawing(file_path) as doc:
        for h in handles:
            norm = h.upper()
            entity = doc.entitydb.get(norm)
            if entity is None:
                not_found.append(h)
                continue
            entity.destroy()
            deleted.append(norm)

        saved = save_drawing(doc, dst)
        return {
            "file": str(saved),
            "deleted_count": len(deleted),
            "deleted_handles": deleted,
            "not_found_handles": not_found,
        }


def convert_file(input_path: str, output_path: str, target_version: str | None = None) -> dict[str, Any]:
    """Convert between DXF and DWG or between DXF format versions."""
    src = Path(input_path).expanduser().resolve()
    dst = Path(output_path).expanduser().resolve()
    with open_drawing(src) as doc:
        ver = (target_version or doc.dxfversion or "R2018").upper()
        if ver in SUPPORTED_DXF_VERSIONS and dst.suffix.lower() == ".dxf":
            new_doc = doc
            if doc.dxfversion != ezdxf.new(dxfversion=ver).dxfversion:
                with tempfile.TemporaryDirectory(prefix="dxf_ver_") as tmp_dir:
                    tmp_path = Path(tmp_dir) / "converted.dxf"
                    new_doc.dxfversion = ezdxf.new(dxfversion=ver).dxfversion
                    new_doc.saveas(str(tmp_path))
                    new_doc = ezdxf.readfile(str(tmp_path))
            saved = save_drawing(new_doc, dst, dxf_version=ver)
        else:
            saved = save_drawing(doc, dst, dxf_version=ver)

        return {
            "input": str(src),
            "output": str(saved),
            "target_version": ver,
        }


def export_to_svg(file_path: str, output_svg_path: str, layout: str = "Model") -> dict[str, Any]:
    """Render a layout to an SVG file (requires optional matplotlib dependency)."""
    try:
        from ezdxf.addons.drawing import Frontend, RenderContext
        from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise RuntimeError(
            "SVG export requires matplotlib. Install with: pip install 'dxf-dwg-mcp-server[render]'"
        ) from exc

    dst = Path(output_svg_path).expanduser().resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open_drawing(file_path) as doc:
        space = _get_layout(doc, layout)
        fig = plt.figure()
        ax = fig.add_axes([0, 0, 1, 1])
        ctx = RenderContext(doc)
        backend = MatplotlibBackend(ax)
        Frontend(ctx, backend).draw_layout(space, finalize=True)
        fig.savefig(str(dst), format="svg")
        plt.close(fig)

    return {"file": str(Path(file_path).expanduser().resolve()), "layout": layout, "svg": str(dst)}
