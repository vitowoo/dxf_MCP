"""Basic unit tests for cad_ops (requires ezdxf)."""

from __future__ import annotations

from pathlib import Path

import cad_ops


def test_full_dxf_workflow(tmp_path: Path) -> None:
    dxf_path = tmp_path / "sample.dxf"

    created = cad_ops.create_drawing(str(dxf_path), dxf_version="R2018", units="mm")
    assert Path(created["created"]).is_file()

    layer_res = cad_ops.manage_layer(str(dxf_path), "WALLS", color=1, linetype="Continuous")
    assert layer_res["action"] == "created"

    added = cad_ops.add_entities(
        str(dxf_path),
        [
            {"type": "LINE", "start": [0, 0], "end": [100, 0], "layer": "WALLS"},
            {"type": "CIRCLE", "center": [50, 50], "radius": 20, "layer": "WALLS"},
            {"type": "LWPOLYLINE", "points": [[0, 0], [100, 0], [100, 80], [0, 80]], "closed": True},
            {"type": "TEXT", "text": "Room A", "insert": [40, 40], "height": 5, "layer": "WALLS"},
        ],
    )
    assert added["added_count"] == 4
    text_handle = added["entities"][3]["handle"]

    info = cad_ops.inspect_drawing(str(dxf_path))
    assert info["modelspace_entity_count"] == 4
    assert "WALLS" in info["layers"]

    queried = cad_ops.query_entities(str(dxf_path), entity_type="LINE", layer="WALLS")
    assert queried["total_matches"] == 1

    hits = cad_ops.search_text(str(dxf_path), "room")
    assert hits["match_count"] == 1

    updated = cad_ops.update_entity(str(dxf_path), text_handle, {"text": "Room B", "color": 3})
    assert updated["entity"]["text"] == "Room B"
    assert updated["entity"]["color"] == 3

    deleted = cad_ops.delete_entities(str(dxf_path), [text_handle])
    assert deleted["deleted_count"] == 1
    assert cad_ops.inspect_drawing(str(dxf_path))["modelspace_entity_count"] == 3
