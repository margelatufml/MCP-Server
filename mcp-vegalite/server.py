"""
MCP Vega-Lite Server
Creates data visualizations using Vega-Lite specifications.
Adapted from https://github.com/isaacwasserman/mcp-vegalite-server
"""

import json
import base64
from typing import Any

import vl_convert as vlc
from fastmcp import FastMCP

# Initialize the MCP server
mcp = FastMCP(
    name="Vega-Lite Visualizer",
    instructions="""
    A visualization server that creates charts using Vega-Lite specifications.

    Capabilities:
    - Store tabular data for visualization
    - Create charts using Vega-Lite JSON specifications
    - Export visualizations as PNG images or Vega-Lite specs

    Vega-Lite is a high-level grammar for interactive data visualization.
    It provides a concise JSON syntax for creating a wide range of
    statistical graphics.
    """
)

# In-memory storage for datasets
_datasets: dict[str, list[dict[str, Any]]] = {}


@mcp.tool
def save_data(name: str, data: list[dict[str, Any]]) -> dict:
    """
    Store tabular data for visualization.

    Args:
        name: Name to identify this dataset.
        data: Array of objects where each object represents a row.
              Each object should have the same keys (columns).

    Returns:
        Confirmation with data summary.

    Example:
        save_data("sales", [
            {"month": "Jan", "revenue": 1000, "units": 50},
            {"month": "Feb", "revenue": 1200, "units": 60},
            {"month": "Mar", "revenue": 900, "units": 45}
        ])
    """
    if not isinstance(data, list):
        return {"success": False, "error": "Data must be a list of objects"}

    if len(data) == 0:
        return {"success": False, "error": "Data cannot be empty"}

    _datasets[name] = data

    # Get column info
    columns = list(data[0].keys()) if data else []

    return {
        "success": True,
        "name": name,
        "rows": len(data),
        "columns": columns,
        "preview": data[:5] if len(data) > 5 else data
    }


@mcp.tool
def list_datasets() -> dict:
    """
    List all stored datasets.

    Returns:
        Dictionary of dataset names with their row counts and columns.
    """
    return {
        "datasets": {
            name: {
                "rows": len(data),
                "columns": list(data[0].keys()) if data else []
            }
            for name, data in _datasets.items()
        },
        "count": len(_datasets)
    }


@mcp.tool
def get_dataset(name: str, limit: int = 100) -> dict:
    """
    Get data from a stored dataset.

    Args:
        name: Dataset name.
        limit: Maximum rows to return.

    Returns:
        Dataset data.
    """
    if name not in _datasets:
        return {"success": False, "error": f"Dataset '{name}' not found"}

    data = _datasets[name]
    return {
        "success": True,
        "name": name,
        "total_rows": len(data),
        "returned_rows": min(len(data), limit),
        "data": data[:limit]
    }


@mcp.tool
def visualize_data(
    spec: dict[str, Any],
    data_name: str | None = None,
    output_type: str = "spec",
    width: int = 600,
    height: int = 400
) -> dict:
    """
    Create a visualization using a Vega-Lite specification.

    Args:
        spec: Vega-Lite JSON specification. Can include inline data or
              reference a stored dataset. See https://vega.github.io/vega-lite/
        data_name: Optional name of stored dataset to use. If provided,
                   the dataset will be injected into the spec.
        output_type: Output format - "png" for base64 image, "spec" for JSON.
        width: Chart width in pixels.
        height: Chart height in pixels.

    Returns:
        Either base64-encoded PNG image or complete Vega-Lite spec.

    Example:
        # Bar chart from stored data
        visualize_data(
            spec={
                "mark": "bar",
                "encoding": {
                    "x": {"field": "month", "type": "nominal"},
                    "y": {"field": "revenue", "type": "quantitative"}
                }
            },
            data_name="sales"
        )

        # Line chart with inline data
        visualize_data(
            spec={
                "data": {"values": [
                    {"x": 1, "y": 2}, {"x": 2, "y": 4}, {"x": 3, "y": 3}
                ]},
                "mark": "line",
                "encoding": {
                    "x": {"field": "x", "type": "quantitative"},
                    "y": {"field": "y", "type": "quantitative"}
                }
            }
        )
    """
    try:
        # Build complete spec
        full_spec = {
            "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
            "width": width,
            "height": height,
            **spec
        }

        # Inject stored dataset if specified
        if data_name:
            if data_name not in _datasets:
                return {"success": False, "error": f"Dataset '{data_name}' not found"}
            full_spec["data"] = {"values": _datasets[data_name]}

        # Validate spec has data
        if "data" not in full_spec:
            return {
                "success": False,
                "error": "No data provided. Either include 'data' in spec or specify 'data_name'"
            }

        if output_type == "spec":
            return {
                "success": True,
                "output_type": "spec",
                "spec": full_spec
            }

        # Convert to PNG
        png_data = vlc.vegalite_to_png(json.dumps(full_spec), scale=2)
        png_base64 = base64.b64encode(png_data).decode('utf-8')

        return {
            "success": True,
            "output_type": "png",
            "image_base64": png_base64,
            "mime_type": "image/png",
            "spec": full_spec
        }

    except Exception as e:
        return {"success": False, "error": str(e)}


def _pre_aggregate(
    data: list[dict[str, Any]],
    group_fields: list[str],
    value_field: str,
) -> list[dict[str, Any]]:
    """Pre-aggregate data by group fields, summing the value field.

    This keeps chart specs small (e.g. 5 rows instead of 200) so the LLM can
    output them correctly and the frontend can parse and render them.
    """
    from collections import defaultdict

    groups: dict[tuple, float] = defaultdict(float)
    counts: dict[tuple, int] = defaultdict(int)
    for row in data:
        key = tuple(str(row.get(f, "")) for f in group_fields)
        val = row.get(value_field, 0)
        if isinstance(val, (int, float)):
            groups[key] += val
            counts[key] += 1

    result = []
    for key, total in groups.items():
        row = {f: k for f, k in zip(group_fields, key)}
        row[value_field] = round(total, 2)
        result.append(row)
    return result


@mcp.tool
def create_chart(
    data_name: str,
    chart_type: str,
    x_field: str,
    y_field: str | None = None,
    color_field: str | None = None,
    title: str | None = None,
    width: int = 600,
    height: int = 400
) -> dict:
    """
    Create a chart with a simplified interface (no Vega-Lite knowledge needed).

    Args:
        data_name: Name of stored dataset.
        chart_type: Type of chart:
            - bar: Bar chart
            - line: Line chart
            - scatter: Scatter plot
            - area: Area chart
            - pie: Pie/donut chart
            - histogram: Histogram
            - heatmap: Heatmap
            - boxplot: Box plot
        x_field: Field for x-axis.
        y_field: Field for y-axis (not needed for histogram, pie).
        color_field: Optional field for color encoding.
        title: Optional chart title.
        width: Chart width in pixels.
        height: Chart height in pixels.

    Returns:
        Base64-encoded PNG image.

    Example:
        create_chart(
            data_name="sales",
            chart_type="bar",
            x_field="month",
            y_field="revenue",
            color_field="region",
            title="Monthly Revenue by Region"
        )
    """
    if data_name not in _datasets:
        return {"success": False, "error": f"Dataset '{data_name}' not found"}

    try:
        raw_data = _datasets[data_name]

        # Build Vega-Lite spec based on chart type
        spec = {
            "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
            "width": width,
            "height": height,
        }

        if title:
            spec["title"] = title

        # Build encoding
        encoding = {}

        if chart_type == "bar":
            spec["mark"] = "bar"
            encoding["x"] = {"field": x_field, "type": "nominal"}
            encoding["y"] = {"field": y_field, "type": "quantitative"}

        elif chart_type == "line":
            spec["mark"] = {"type": "line", "point": True}
            encoding["x"] = {"field": x_field, "type": "ordinal"}
            encoding["y"] = {"field": y_field, "type": "quantitative"}

        elif chart_type == "scatter":
            spec["mark"] = "point"
            encoding["x"] = {"field": x_field, "type": "quantitative"}
            encoding["y"] = {"field": y_field, "type": "quantitative"}

        elif chart_type == "area":
            spec["mark"] = "area"
            encoding["x"] = {"field": x_field, "type": "ordinal"}
            encoding["y"] = {"field": y_field, "type": "quantitative"}

        elif chart_type == "pie":
            spec["mark"] = {"type": "arc", "innerRadius": 50}
            encoding["theta"] = {"field": y_field or x_field, "type": "quantitative"}
            encoding["color"] = {"field": x_field, "type": "nominal"}

        elif chart_type == "histogram":
            spec["mark"] = "bar"
            encoding["x"] = {"bin": True, "field": x_field, "type": "quantitative"}
            encoding["y"] = {"aggregate": "count"}

        elif chart_type == "heatmap":
            spec["mark"] = "rect"
            encoding["x"] = {"field": x_field, "type": "nominal"}
            encoding["y"] = {"field": y_field, "type": "nominal"}
            encoding["color"] = {
                "field": color_field or y_field,
                "type": "quantitative",
                "scale": {"scheme": "viridis"}
            }

        elif chart_type == "boxplot":
            spec["mark"] = "boxplot"
            encoding["x"] = {"field": x_field, "type": "nominal"}
            encoding["y"] = {"field": y_field, "type": "quantitative"}

        else:
            return {"success": False, "error": f"Unknown chart type: {chart_type}"}

        # Add color encoding if specified and not already set
        if color_field and "color" not in encoding:
            encoding["color"] = {"field": color_field, "type": "nominal"}

        spec["encoding"] = encoding

        # Pre-aggregate data for chart types that group by category
        # This keeps specs small (5-10 rows instead of 200) so the LLM
        # can output them correctly and the frontend can parse them
        if chart_type in ("bar", "pie", "area"):
            group_fields = [x_field]
            if color_field:
                group_fields.append(color_field)
            agg_field = y_field or x_field
            chart_data = _pre_aggregate(raw_data, group_fields, agg_field)
        else:
            # For scatter, line, histogram, boxplot, heatmap - use raw data
            # Cap at 500 rows to keep spec manageable
            chart_data = raw_data[:500] if len(raw_data) > 500 else raw_data

        spec["data"] = {"values": chart_data}

        # Return just the spec - frontend will render it using vega-embed
        # This is faster and more reliable than server-side PNG rendering
        return {
            "success": True,
            "chart_type": chart_type,
            "output_type": "spec",
            "spec": spec,
            "rows_in_spec": len(chart_data),
            "total_rows": len(raw_data),
            "message": f"Chart spec created with {len(chart_data)} data points (from {len(raw_data)} raw rows). Include the COMPLETE spec JSON in a ```vega-lite``` code block."
        }

    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def delete_dataset(name: str) -> dict:
    """
    Delete a stored dataset.

    Args:
        name: Dataset name to delete.

    Returns:
        Confirmation message.
    """
    if name not in _datasets:
        return {"success": False, "error": f"Dataset '{name}' not found"}

    del _datasets[name]
    return {"success": True, "deleted": name}


@mcp.tool
def load_csv_for_chart(file_path: str, name: str | None = None) -> dict:
    """
    Load a CSV file and store it for creating charts and visualizations.
    Use this tool when you need to load data from a CSV file for visualization.

    Args:
        file_path: Path to the CSV file (e.g., "/data/sales_data.csv").
        name: Optional name for the dataset. Defaults to filename without extension.

    Returns:
        Information about the loaded dataset including columns and row count.

    Example:
        load_csv_for_chart("/data/sales_data.csv", "sales")
    """
    import csv
    import os

    try:
        if not os.path.exists(file_path):
            return {"success": False, "error": f"File not found: {file_path}"}

        # Determine dataset name
        dataset_name = name or os.path.splitext(os.path.basename(file_path))[0]

        # Read CSV file
        data = []
        with open(file_path, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Convert numeric strings to numbers
                converted_row = {}
                for key, value in row.items():
                    try:
                        # Try to convert to int first
                        converted_row[key] = int(value)
                    except ValueError:
                        try:
                            # Try float
                            converted_row[key] = float(value)
                        except ValueError:
                            # Keep as string
                            converted_row[key] = value
                data.append(converted_row)

        if not data:
            return {"success": False, "error": "CSV file is empty"}

        # Store the dataset
        _datasets[dataset_name] = data
        columns = list(data[0].keys())

        return {
            "success": True,
            "name": dataset_name,
            "rows": len(data),
            "columns": columns,
            "preview": data[:5] if len(data) > 5 else data,
            "message": f"Loaded {len(data)} rows with {len(columns)} columns. Use create_chart() to visualize."
        }

    except Exception as e:
        return {"success": False, "error": f"Failed to load CSV: {str(e)}"}


if __name__ == "__main__":
    mcp.run(transport="sse", host="0.0.0.0", port=8001)
