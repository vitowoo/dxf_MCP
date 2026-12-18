# dxf_MCP

一个基于 Python FastMCP 与 ezdxf 的 MCP Server，用于读取、检索、创建、编辑和转换 DXF / DWG 图纸文件。

- DXF：通过 ezdxf 原生读写（R12–R2018）
- DWG：通过 ODA File Converter 或 LibreDWG 透明转换为 DXF 后读写

## 安装

pip install -e .
pip install -e ".[render]"   # SVG 预览支持

## 配置

在 MCP 客户端的 mcpServers 中添加：

```json
{
  "mcpServers": {
    "dxf-dwg": {
      "command": "python",
      "args": ["/absolute/path/to/server.py"]
    }
  }
}
```

## 工具列表

get_converter_status / inspect_drawing / list_layers / query_entities / search_text / create_drawing / manage_layer / add_entities / update_entity / delete_entities / convert_file / export_to_svg

## DWG 支持（可选）

安装 ODA File Converter 或 LibreDWG，或设置环境变量 ODA_FILE_CONVERTER_PATH / LIBREDWG_BIN_DIR。

## 测试

pip install -e ".[dev]" && pytest
