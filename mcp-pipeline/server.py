"""
MCP Pipeline Designer Server
A comprehensive ETL and ML pipeline server for data science workflows.
"""

import json
import os
from typing import Any, Literal
import pickle
import io
import base64

import pandas as pd
import numpy as np
from fastmcp import FastMCP

# Initialize the MCP server
mcp = FastMCP(
    name="Pipeline Designer",
    instructions="""
    A comprehensive data pipeline server for ETL and ML operations.

    ETL Capabilities:
    - Load and export data (CSV, JSON, Parquet)
    - Filter, transform, and aggregate data
    - Join and merge datasets
    - Handle missing values

    ML Capabilities:
    - Data preprocessing (scaling, encoding)
    - Train various ML models
    - Make predictions
    - Evaluate model performance
    """
)

# In-memory storage for DataFrames and models
_dataframes: dict[str, pd.DataFrame] = {}
_models: dict[str, Any] = {}
_preprocessors: dict[str, Any] = {}


# ============================================================================
# ETL TOOLS
# ============================================================================

@mcp.tool
def load_csv(
    file_path: str,
    name: str,
    encoding: str = "utf-8",
    delimiter: str = ",",
    header: int | None = 0
) -> dict:
    """
    Load a CSV file into a named DataFrame.

    Args:
        file_path: Path to the CSV file.
        name: Name to assign to this DataFrame for future operations.
        encoding: File encoding (default: utf-8).
        delimiter: Column delimiter (default: comma).
        header: Row number to use as header (None for no header).

    Returns:
        Information about the loaded DataFrame including shape and columns.
    """
    try:
        df = pd.read_csv(
            file_path,
            encoding=encoding,
            delimiter=delimiter,
            header=header
        )
        _dataframes[name] = df

        return {
            "success": True,
            "name": name,
            "shape": {"rows": df.shape[0], "columns": df.shape[1]},
            "columns": list(df.columns),
            "dtypes": {str(k): str(v) for k, v in df.dtypes.items()},
            "preview": df.head(5).to_dict(orient="records")
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def load_json(file_path: str, name: str, orient: str = "records") -> dict:
    """
    Load a JSON file into a named DataFrame.

    Args:
        file_path: Path to the JSON file.
        name: Name to assign to this DataFrame.
        orient: JSON orientation (records, columns, index, split, table).

    Returns:
        Information about the loaded DataFrame.
    """
    try:
        df = pd.read_json(file_path, orient=orient)
        _dataframes[name] = df

        return {
            "success": True,
            "name": name,
            "shape": {"rows": df.shape[0], "columns": df.shape[1]},
            "columns": list(df.columns),
            "preview": df.head(5).to_dict(orient="records")
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def describe_data(name: str) -> dict:
    """
    Get statistical description of a DataFrame.

    Args:
        name: Name of the DataFrame to describe.

    Returns:
        Statistical summary including count, mean, std, min, max, quartiles.
    """
    if name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{name}' not found"}

    df = _dataframes[name]

    return {
        "success": True,
        "name": name,
        "shape": {"rows": df.shape[0], "columns": df.shape[1]},
        "columns": list(df.columns),
        "dtypes": {str(k): str(v) for k, v in df.dtypes.items()},
        "missing_values": df.isnull().sum().to_dict(),
        "numeric_stats": df.describe().to_dict(),
        "memory_usage_mb": df.memory_usage(deep=True).sum() / 1024 / 1024
    }


@mcp.tool
def filter_data(
    name: str,
    output_name: str,
    condition: str
) -> dict:
    """
    Filter DataFrame rows based on a condition.

    Args:
        name: Source DataFrame name.
        output_name: Name for the filtered DataFrame.
        condition: Pandas query string (e.g., "age > 30 and salary >= 50000").

    Returns:
        Information about the filtered DataFrame.

    Example:
        filter_data("employees", "senior_employees", "age > 40 and department == 'Engineering'")
    """
    if name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{name}' not found"}

    try:
        df = _dataframes[name]
        filtered = df.query(condition)
        _dataframes[output_name] = filtered

        return {
            "success": True,
            "output_name": output_name,
            "original_rows": len(df),
            "filtered_rows": len(filtered),
            "rows_removed": len(df) - len(filtered),
            "preview": filtered.head(5).to_dict(orient="records")
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def transform_column(
    name: str,
    column: str,
    operation: Literal["upper", "lower", "strip", "abs", "log", "sqrt", "square", "normalize", "standardize"],
    new_column: str | None = None
) -> dict:
    """
    Transform a column with a predefined operation.

    Args:
        name: DataFrame name.
        column: Column to transform.
        operation: Transformation to apply:
            - upper/lower/strip: String operations
            - abs/log/sqrt/square: Numeric operations
            - normalize: Scale to [0, 1]
            - standardize: Z-score normalization
        new_column: Name for new column (default: overwrites original).

    Returns:
        Confirmation with preview of transformed data.
    """
    if name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{name}' not found"}

    df = _dataframes[name]
    if column not in df.columns:
        return {"success": False, "error": f"Column '{column}' not found"}

    target_col = new_column or column

    try:
        if operation == "upper":
            df[target_col] = df[column].str.upper()
        elif operation == "lower":
            df[target_col] = df[column].str.lower()
        elif operation == "strip":
            df[target_col] = df[column].str.strip()
        elif operation == "abs":
            df[target_col] = df[column].abs()
        elif operation == "log":
            df[target_col] = np.log(df[column])
        elif operation == "sqrt":
            df[target_col] = np.sqrt(df[column])
        elif operation == "square":
            df[target_col] = df[column] ** 2
        elif operation == "normalize":
            col_min, col_max = df[column].min(), df[column].max()
            df[target_col] = (df[column] - col_min) / (col_max - col_min)
        elif operation == "standardize":
            df[target_col] = (df[column] - df[column].mean()) / df[column].std()
        else:
            return {"success": False, "error": f"Unknown operation: {operation}"}

        _dataframes[name] = df
        return {
            "success": True,
            "column": target_col,
            "operation": operation,
            "preview": df[[target_col]].head(10).to_dict(orient="records")
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def add_computed_column(
    name: str,
    new_column: str,
    expression: str
) -> dict:
    """
    Add a new column computed from an expression.

    Args:
        name: DataFrame name.
        new_column: Name for the new column.
        expression: Python expression using column names (e.g., "price * quantity").

    Returns:
        Confirmation with preview.

    Example:
        add_computed_column("sales", "total", "price * quantity * (1 - discount)")
    """
    if name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{name}' not found"}

    try:
        df = _dataframes[name]
        df[new_column] = df.eval(expression)
        _dataframes[name] = df

        return {
            "success": True,
            "new_column": new_column,
            "expression": expression,
            "preview": df[[new_column]].head(10).to_dict(orient="records")
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def aggregate_data(
    name: str,
    output_name: str,
    group_by: list[str],
    aggregations: dict[str, list[str]]
) -> dict:
    """
    Group and aggregate DataFrame.

    Args:
        name: Source DataFrame name.
        output_name: Name for the aggregated DataFrame.
        group_by: Column(s) to group by.
        aggregations: Dict mapping columns to aggregation functions.
            Functions: sum, mean, median, min, max, count, std, var, first, last

    Returns:
        Aggregated DataFrame info and preview.

    Example:
        aggregate_data(
            "sales",
            "sales_by_region",
            group_by=["region", "year"],
            aggregations={"revenue": ["sum", "mean"], "orders": ["count"]}
        )
    """
    if name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{name}' not found"}

    try:
        df = _dataframes[name]
        agg_df = df.groupby(group_by).agg(aggregations).reset_index()

        # Flatten multi-level column names
        agg_df.columns = [
            '_'.join(col).strip('_') if isinstance(col, tuple) else col
            for col in agg_df.columns.values
        ]

        _dataframes[output_name] = agg_df

        return {
            "success": True,
            "output_name": output_name,
            "shape": {"rows": agg_df.shape[0], "columns": agg_df.shape[1]},
            "columns": list(agg_df.columns),
            "preview": agg_df.head(10).to_dict(orient="records")
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def join_dataframes(
    left_name: str,
    right_name: str,
    output_name: str,
    on: str | list[str],
    how: Literal["inner", "left", "right", "outer"] = "inner"
) -> dict:
    """
    Join two DataFrames.

    Args:
        left_name: Left DataFrame name.
        right_name: Right DataFrame name.
        output_name: Name for the joined DataFrame.
        on: Column(s) to join on.
        how: Join type (inner, left, right, outer).

    Returns:
        Joined DataFrame info and preview.
    """
    if left_name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{left_name}' not found"}
    if right_name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{right_name}' not found"}

    try:
        left = _dataframes[left_name]
        right = _dataframes[right_name]
        joined = pd.merge(left, right, on=on, how=how)
        _dataframes[output_name] = joined

        return {
            "success": True,
            "output_name": output_name,
            "left_rows": len(left),
            "right_rows": len(right),
            "joined_rows": len(joined),
            "columns": list(joined.columns),
            "preview": joined.head(5).to_dict(orient="records")
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def sort_data(
    name: str,
    by: list[str],
    ascending: bool | list[bool] = True,
    output_name: str | None = None
) -> dict:
    """
    Sort DataFrame by specified columns.

    Args:
        name: DataFrame name.
        by: Column(s) to sort by.
        ascending: Sort order (True for ascending, can be list for multiple columns).
        output_name: Name for sorted DataFrame (default: in-place).

    Returns:
        Sorted DataFrame preview.
    """
    if name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{name}' not found"}

    try:
        df = _dataframes[name]
        sorted_df = df.sort_values(by=by, ascending=ascending)

        target_name = output_name or name
        _dataframes[target_name] = sorted_df

        return {
            "success": True,
            "name": target_name,
            "sorted_by": by,
            "ascending": ascending,
            "preview": sorted_df.head(10).to_dict(orient="records")
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def handle_missing_values(
    name: str,
    strategy: Literal["drop", "fill_mean", "fill_median", "fill_mode", "fill_value", "fill_forward", "fill_backward"],
    columns: list[str] | None = None,
    fill_value: Any = None
) -> dict:
    """
    Handle missing values in DataFrame.

    Args:
        name: DataFrame name.
        strategy: How to handle missing values:
            - drop: Remove rows with missing values
            - fill_mean: Fill with column mean
            - fill_median: Fill with column median
            - fill_mode: Fill with column mode
            - fill_value: Fill with specified value
            - fill_forward: Forward fill
            - fill_backward: Backward fill
        columns: Specific columns to process (default: all).
        fill_value: Value for fill_value strategy.

    Returns:
        Info about missing values handled.
    """
    if name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{name}' not found"}

    try:
        df = _dataframes[name]
        original_missing = df.isnull().sum().sum()
        cols = columns or df.columns.tolist()

        if strategy == "drop":
            df = df.dropna(subset=cols)
        elif strategy == "fill_mean":
            for col in cols:
                if df[col].dtype in ['float64', 'int64']:
                    df[col] = df[col].fillna(df[col].mean())
        elif strategy == "fill_median":
            for col in cols:
                if df[col].dtype in ['float64', 'int64']:
                    df[col] = df[col].fillna(df[col].median())
        elif strategy == "fill_mode":
            for col in cols:
                df[col] = df[col].fillna(df[col].mode().iloc[0] if not df[col].mode().empty else None)
        elif strategy == "fill_value":
            df[cols] = df[cols].fillna(fill_value)
        elif strategy == "fill_forward":
            df[cols] = df[cols].ffill()
        elif strategy == "fill_backward":
            df[cols] = df[cols].bfill()

        _dataframes[name] = df
        new_missing = df.isnull().sum().sum()

        return {
            "success": True,
            "strategy": strategy,
            "original_missing": int(original_missing),
            "remaining_missing": int(new_missing),
            "values_handled": int(original_missing - new_missing),
            "shape": {"rows": df.shape[0], "columns": df.shape[1]}
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def export_data(
    name: str,
    file_path: str,
    format: Literal["csv", "json", "parquet"] = "csv"
) -> dict:
    """
    Export DataFrame to file.

    Args:
        name: DataFrame name to export.
        file_path: Output file path.
        format: Output format (csv, json, parquet).

    Returns:
        Confirmation with file path.
    """
    if name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{name}' not found"}

    try:
        df = _dataframes[name]

        if format == "csv":
            df.to_csv(file_path, index=False)
        elif format == "json":
            df.to_json(file_path, orient="records", indent=2)
        elif format == "parquet":
            df.to_parquet(file_path, index=False)
        else:
            return {"success": False, "error": f"Unknown format: {format}"}

        return {
            "success": True,
            "file_path": file_path,
            "format": format,
            "rows_exported": len(df)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================================
# ML TOOLS
# ============================================================================

@mcp.tool
def preprocess_for_ml(
    name: str,
    output_name: str,
    target_column: str,
    feature_columns: list[str] | None = None,
    encode_categorical: bool = True,
    scale_features: bool = True,
    scaler_type: Literal["standard", "minmax", "robust"] = "standard"
) -> dict:
    """
    Preprocess data for machine learning.

    Args:
        name: Source DataFrame name.
        output_name: Name for preprocessed DataFrame.
        target_column: Target variable column name.
        feature_columns: Feature columns (default: all except target).
        encode_categorical: One-hot encode categorical columns.
        scale_features: Scale numeric features.
        scaler_type: Type of scaler (standard, minmax, robust).

    Returns:
        Preprocessed data info and feature names.
    """
    if name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{name}' not found"}

    try:
        from sklearn.preprocessing import StandardScaler, MinMaxScaler, RobustScaler

        df = _dataframes[name].copy()

        # Separate target and features
        y = df[target_column]
        feature_cols = feature_columns or [c for c in df.columns if c != target_column]
        X = df[feature_cols]

        # Identify column types
        numeric_cols = X.select_dtypes(include=['int64', 'float64']).columns.tolist()
        categorical_cols = X.select_dtypes(include=['object', 'category']).columns.tolist()

        # Encode categorical columns
        if encode_categorical and categorical_cols:
            X = pd.get_dummies(X, columns=categorical_cols, drop_first=True)

        # Scale numeric features
        if scale_features and numeric_cols:
            if scaler_type == "standard":
                scaler = StandardScaler()
            elif scaler_type == "minmax":
                scaler = MinMaxScaler()
            else:
                scaler = RobustScaler()

            X[numeric_cols] = scaler.fit_transform(X[numeric_cols])
            _preprocessors[f"{output_name}_scaler"] = scaler

        # Store processed data
        processed_df = X.copy()
        processed_df[target_column] = y.values
        _dataframes[output_name] = processed_df

        return {
            "success": True,
            "output_name": output_name,
            "shape": {"rows": processed_df.shape[0], "columns": processed_df.shape[1]},
            "feature_columns": [c for c in processed_df.columns if c != target_column],
            "target_column": target_column,
            "encoded_categorical": categorical_cols if encode_categorical else [],
            "scaled_numeric": numeric_cols if scale_features else [],
            "scaler_type": scaler_type if scale_features else None
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def train_model(
    data_name: str,
    model_name: str,
    target_column: str,
    feature_columns: list[str] | None = None,
    model_type: Literal[
        "linear_regression",
        "logistic_regression",
        "decision_tree",
        "random_forest",
        "gradient_boosting",
        "kmeans",
        "svm"
    ] = "linear_regression",
    test_size: float = 0.2,
    random_state: int = 42,
    n_estimators: int = 100,
    max_depth: int | None = None,
    n_clusters: int = 8
) -> dict:
    """
    Train a machine learning model.

    Args:
        data_name: DataFrame name with training data.
        model_name: Name to save the trained model.
        target_column: Target variable column.
        feature_columns: Feature columns (default: all except target).
        model_type: Type of model to train.
        test_size: Fraction for test split.
        random_state: Random seed for reproducibility.
        n_estimators: Number of estimators for ensemble methods (default: 100).
        max_depth: Maximum tree depth (None for unlimited).
        n_clusters: Number of clusters for KMeans (default: 8).

    Returns:
        Training results including metrics.
    """
    if data_name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{data_name}' not found"}

    try:
        from sklearn.model_selection import train_test_split
        from sklearn.linear_model import LinearRegression, LogisticRegression
        from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor
        from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
        from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor
        from sklearn.svm import SVC, SVR
        from sklearn.cluster import KMeans
        from sklearn.metrics import (
            accuracy_score, precision_score, recall_score, f1_score,
            mean_squared_error, mean_absolute_error, r2_score
        )

        df = _dataframes[data_name]
        feature_cols = feature_columns or [c for c in df.columns if c != target_column]

        X = df[feature_cols]
        y = df[target_column]

        # Determine if classification or regression
        is_classification = model_type in [
            "logistic_regression", "decision_tree", "random_forest",
            "gradient_boosting", "svm"
        ] and df[target_column].dtype == 'object' or df[target_column].nunique() < 20

        # Create model with appropriate parameters
        if model_type == "linear_regression":
            model = LinearRegression()
        elif model_type == "logistic_regression":
            model = LogisticRegression(random_state=random_state, max_iter=1000)
        elif model_type == "decision_tree":
            if is_classification:
                model = DecisionTreeClassifier(max_depth=max_depth, random_state=random_state)
            else:
                model = DecisionTreeRegressor(max_depth=max_depth, random_state=random_state)
        elif model_type == "random_forest":
            if is_classification:
                model = RandomForestClassifier(n_estimators=n_estimators, max_depth=max_depth, random_state=random_state)
            else:
                model = RandomForestRegressor(n_estimators=n_estimators, max_depth=max_depth, random_state=random_state)
        elif model_type == "gradient_boosting":
            if is_classification:
                model = GradientBoostingClassifier(n_estimators=n_estimators, max_depth=max_depth or 3, random_state=random_state)
            else:
                model = GradientBoostingRegressor(n_estimators=n_estimators, max_depth=max_depth or 3, random_state=random_state)
        elif model_type == "svm":
            if is_classification:
                model = SVC(random_state=random_state)
            else:
                model = SVR()
        elif model_type == "kmeans":
            model = KMeans(n_clusters=n_clusters, random_state=random_state)
        else:
            return {"success": False, "error": f"Unknown model type: {model_type}"}

        # Handle KMeans separately (unsupervised)
        if model_type == "kmeans":
            model.fit(X)
            _models[model_name] = {
                "model": model,
                "type": model_type,
                "features": feature_cols,
                "is_classification": False,
                "is_clustering": True
            }
            return {
                "success": True,
                "model_name": model_name,
                "model_type": model_type,
                "n_clusters": model.n_clusters,
                "inertia": model.inertia_,
                "cluster_centers": model.cluster_centers_.tolist()
            }

        # Split data
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=random_state
        )

        # Train model
        model.fit(X_train, y_train)

        # Evaluate
        y_pred = model.predict(X_test)

        if is_classification:
            metrics = {
                "accuracy": float(accuracy_score(y_test, y_pred)),
                "precision": float(precision_score(y_test, y_pred, average='weighted', zero_division=0)),
                "recall": float(recall_score(y_test, y_pred, average='weighted', zero_division=0)),
                "f1_score": float(f1_score(y_test, y_pred, average='weighted', zero_division=0))
            }
        else:
            metrics = {
                "mse": float(mean_squared_error(y_test, y_pred)),
                "rmse": float(np.sqrt(mean_squared_error(y_test, y_pred))),
                "mae": float(mean_absolute_error(y_test, y_pred)),
                "r2_score": float(r2_score(y_test, y_pred))
            }

        # Store model
        _models[model_name] = {
            "model": model,
            "type": model_type,
            "features": feature_cols,
            "target": target_column,
            "is_classification": is_classification,
            "is_clustering": False
        }

        # Get feature importance if available
        feature_importance = None
        if hasattr(model, 'feature_importances_'):
            feature_importance = dict(zip(feature_cols, model.feature_importances_.tolist()))
        elif hasattr(model, 'coef_'):
            coef = model.coef_.flatten() if model.coef_.ndim > 1 else model.coef_
            feature_importance = dict(zip(feature_cols, coef.tolist()))

        return {
            "success": True,
            "model_name": model_name,
            "model_type": model_type,
            "is_classification": is_classification,
            "train_size": len(X_train),
            "test_size": len(X_test),
            "metrics": metrics,
            "feature_importance": feature_importance
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def predict(
    model_name: str,
    data_name: str,
    output_column: str = "prediction"
) -> dict:
    """
    Make predictions using a trained model.

    Args:
        model_name: Name of the trained model.
        data_name: DataFrame name with data to predict.
        output_column: Name for prediction column.

    Returns:
        Predictions added to DataFrame.
    """
    if model_name not in _models:
        return {"success": False, "error": f"Model '{model_name}' not found"}
    if data_name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{data_name}' not found"}

    try:
        model_info = _models[model_name]
        model = model_info["model"]
        features = model_info["features"]

        df = _dataframes[data_name]
        X = df[features]

        predictions = model.predict(X)
        df[output_column] = predictions
        _dataframes[data_name] = df

        return {
            "success": True,
            "model_name": model_name,
            "data_name": data_name,
            "output_column": output_column,
            "predictions_count": len(predictions),
            "preview": df[[output_column]].head(10).to_dict(orient="records")
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def evaluate_model(
    model_name: str,
    data_name: str,
    target_column: str
) -> dict:
    """
    Evaluate a trained model on test data.

    Args:
        model_name: Name of the trained model.
        data_name: DataFrame with test data.
        target_column: True labels column.

    Returns:
        Evaluation metrics.
    """
    if model_name not in _models:
        return {"success": False, "error": f"Model '{model_name}' not found"}
    if data_name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{data_name}' not found"}

    try:
        from sklearn.metrics import (
            accuracy_score, precision_score, recall_score, f1_score,
            confusion_matrix, classification_report,
            mean_squared_error, mean_absolute_error, r2_score
        )

        model_info = _models[model_name]
        model = model_info["model"]
        features = model_info["features"]
        is_classification = model_info.get("is_classification", False)

        df = _dataframes[data_name]
        X = df[features]
        y_true = df[target_column]
        y_pred = model.predict(X)

        if is_classification:
            metrics = {
                "accuracy": float(accuracy_score(y_true, y_pred)),
                "precision": float(precision_score(y_true, y_pred, average='weighted', zero_division=0)),
                "recall": float(recall_score(y_true, y_pred, average='weighted', zero_division=0)),
                "f1_score": float(f1_score(y_true, y_pred, average='weighted', zero_division=0)),
                "confusion_matrix": confusion_matrix(y_true, y_pred).tolist(),
                "classification_report": classification_report(y_true, y_pred, output_dict=True)
            }
        else:
            metrics = {
                "mse": float(mean_squared_error(y_true, y_pred)),
                "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
                "mae": float(mean_absolute_error(y_true, y_pred)),
                "r2_score": float(r2_score(y_true, y_pred))
            }

        return {
            "success": True,
            "model_name": model_name,
            "model_type": model_info["type"],
            "is_classification": is_classification,
            "samples_evaluated": len(y_true),
            "metrics": metrics
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool
def list_dataframes() -> dict:
    """List all loaded DataFrames."""
    return {
        "dataframes": {
            name: {
                "shape": {"rows": df.shape[0], "columns": df.shape[1]},
                "columns": list(df.columns)
            }
            for name, df in _dataframes.items()
        },
        "count": len(_dataframes)
    }


@mcp.tool
def list_models() -> dict:
    """List all trained models."""
    return {
        "models": {
            name: {
                "type": info["type"],
                "features": info["features"],
                "is_classification": info.get("is_classification", False)
            }
            for name, info in _models.items()
        },
        "count": len(_models)
    }


@mcp.tool
def get_dataframe_preview(name: str, rows: int = 10) -> dict:
    """
    Get a preview of a DataFrame.

    Args:
        name: DataFrame name.
        rows: Number of rows to show.

    Returns:
        DataFrame preview as records.
    """
    if name not in _dataframes:
        return {"success": False, "error": f"DataFrame '{name}' not found"}

    df = _dataframes[name]
    return {
        "success": True,
        "name": name,
        "shape": {"rows": df.shape[0], "columns": df.shape[1]},
        "preview": df.head(rows).to_dict(orient="records"),
        "columns": list(df.columns),
        "dtypes": {str(k): str(v) for k, v in df.dtypes.items()}
    }


if __name__ == "__main__":
    mcp.run(transport="sse", host="0.0.0.0", port=8003)
