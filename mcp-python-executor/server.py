"""
MCP Python Executor Server
A sandboxed Python code execution environment for data science tasks.
"""

import io
import sys
import traceback
from contextlib import redirect_stdout, redirect_stderr
from typing import Any

from fastmcp import FastMCP

# Initialize the MCP server
mcp = FastMCP(
    name="Python Executor",
    instructions="""
    A sandboxed Python execution environment for data science tasks.
    You can execute Python code with access to pandas, numpy, scipy,
    scikit-learn, matplotlib, seaborn, and statsmodels.

    Use this for:
    - Data manipulation and analysis
    - Statistical computations
    - Creating visualizations (returned as base64)
    - Machine learning experiments
    """
)

# Allowed modules for sandboxed execution
ALLOWED_MODULES = {
    'pandas', 'pd',
    'numpy', 'np',
    'scipy',
    'sklearn', 'scikit-learn',
    'matplotlib', 'plt',
    'seaborn', 'sns',
    'statsmodels',
    'math',
    'statistics',
    'json',
    'csv',
    'datetime',
    'collections',
    'itertools',
    'functools',
    're',
    'io',
    'base64',
}

# Blocked functions for security
BLOCKED_BUILTINS = {
    'exec', 'eval', 'compile',
    'input', 'breakpoint',
}

# Global namespace for persistent state across executions
_execution_namespace: dict[str, Any] = {}


def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    """Safe import that only allows whitelisted modules."""
    top_module = name.split('.')[0]
    if top_module not in ALLOWED_MODULES:
        raise ImportError(
            f"Module '{name}' is not allowed. "
            f"Allowed: {', '.join(sorted(ALLOWED_MODULES))}"
        )
    import builtins
    return builtins.__import__(name, globals, locals, fromlist, level)


def _safe_open(path, mode='r', *args, **kwargs):
    """Safe open that only allows reading files under /data."""
    import builtins
    import os
    path_str = os.path.realpath(str(path))
    if any(c in mode for c in 'wxa+'):
        raise PermissionError("Writing files is not allowed in the sandbox")
    if not path_str.startswith('/data'):
        raise PermissionError(f"Reading files outside /data is not allowed")
    return builtins.open(path, mode, *args, **kwargs)


def _create_safe_globals() -> dict[str, Any]:
    """Create a safe globals dictionary for code execution."""
    import pandas as pd
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')  # Non-interactive backend
    import matplotlib.pyplot as plt
    import seaborn as sns

    # Create safe builtins
    safe_builtins = {
        k: v for k, v in __builtins__.items()
        if k not in BLOCKED_BUILTINS
    } if isinstance(__builtins__, dict) else {
        k: getattr(__builtins__, k) for k in dir(__builtins__)
        if k not in BLOCKED_BUILTINS and not k.startswith('_')
    }

    # Add safe versions of blocked-but-needed builtins
    safe_builtins['__import__'] = _safe_import
    safe_builtins['open'] = _safe_open

    # Build the safe namespace
    safe_globals = {
        '__builtins__': safe_builtins,
        'pd': pd,
        'pandas': pd,
        'np': np,
        'numpy': np,
        'plt': plt,
        'matplotlib': matplotlib,
        'sns': sns,
        'seaborn': sns,
    }

    # Add scipy modules
    try:
        import scipy
        from scipy import stats, optimize, interpolate, signal
        safe_globals['scipy'] = scipy
        safe_globals['stats'] = stats
    except ImportError:
        pass

    # Add sklearn modules
    try:
        import sklearn
        from sklearn import (
            linear_model, tree, ensemble, cluster,
            preprocessing, model_selection, metrics
        )
        safe_globals['sklearn'] = sklearn
        safe_globals['linear_model'] = linear_model
        safe_globals['tree'] = tree
        safe_globals['ensemble'] = ensemble
        safe_globals['cluster'] = cluster
        safe_globals['preprocessing'] = preprocessing
        safe_globals['model_selection'] = model_selection
        safe_globals['metrics'] = metrics
    except ImportError:
        pass

    # Add statsmodels
    try:
        import statsmodels.api as sm
        safe_globals['sm'] = sm
        safe_globals['statsmodels'] = sm
    except ImportError:
        pass

    # Add standard library modules
    import math
    import statistics
    import json
    import csv
    import datetime
    import collections
    import itertools
    import functools
    import re
    import base64

    safe_globals.update({
        'math': math,
        'statistics': statistics,
        'json': json,
        'csv': csv,
        'datetime': datetime,
        'collections': collections,
        'itertools': itertools,
        'functools': functools,
        're': re,
        'base64': base64,
        'io': io,
    })

    return safe_globals


def _get_figure_as_base64() -> str | None:
    """Get current matplotlib figure as base64 string."""
    import matplotlib.pyplot as plt
    import base64

    fig = plt.gcf()
    if fig.get_axes():
        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')
        plt.close(fig)
        return img_base64
    return None


@mcp.tool
def execute_python(code: str, reset_state: bool = False) -> dict:
    """
    Execute Python code in a sandboxed environment with data science libraries.

    Args:
        code: Python code to execute. Has access to pandas (pd), numpy (np),
              matplotlib (plt), seaborn (sns), scipy, sklearn, and statsmodels.
        reset_state: If True, clear all variables from previous executions.

    Returns:
        Dictionary with:
        - success: Whether execution succeeded
        - output: Captured stdout/stderr
        - result: The result of the last expression (if any)
        - variables: List of variables defined in the namespace
        - figure: Base64-encoded PNG if a matplotlib figure was created
        - error: Error message if execution failed

    Examples:
        # Basic data analysis
        execute_python('''
        import pandas as pd
        df = pd.DataFrame({'a': [1,2,3], 'b': [4,5,6]})
        print(df.describe())
        ''')

        # Create a visualization
        execute_python('''
        import matplotlib.pyplot as plt
        plt.figure(figsize=(10,6))
        plt.plot([1,2,3,4], [1,4,9,16])
        plt.title('Simple Plot')
        ''')
    """
    global _execution_namespace

    if reset_state:
        _execution_namespace = {}

    # Create safe execution environment
    safe_globals = _create_safe_globals()
    safe_globals.update(_execution_namespace)

    # Capture output
    stdout_capture = io.StringIO()
    stderr_capture = io.StringIO()

    result = {
        'success': False,
        'output': '',
        'result': None,
        'variables': [],
        'figure': None,
        'error': None
    }

    try:
        # Clear any existing figures
        import matplotlib.pyplot as plt
        plt.close('all')

        with redirect_stdout(stdout_capture), redirect_stderr(stderr_capture):
            # Try to execute as expression first (for getting return value)
            try:
                compiled = compile(code, '<mcp>', 'eval')
                exec_result = eval(compiled, safe_globals)
                result['result'] = repr(exec_result) if exec_result is not None else None
            except SyntaxError:
                # Execute as statements
                compiled = compile(code, '<mcp>', 'exec')
                exec(compiled, safe_globals)

        # Capture any generated figure
        result['figure'] = _get_figure_as_base64()

        # Update persistent namespace (excluding modules and builtins)
        for key, value in safe_globals.items():
            if not key.startswith('_') and key not in _create_safe_globals():
                _execution_namespace[key] = value

        result['success'] = True
        result['output'] = stdout_capture.getvalue() + stderr_capture.getvalue()
        result['variables'] = [
            k for k in _execution_namespace.keys()
            if not k.startswith('_')
        ]

    except Exception as e:
        result['error'] = f"{type(e).__name__}: {str(e)}\n{traceback.format_exc()}"
        result['output'] = stdout_capture.getvalue() + stderr_capture.getvalue()

    return result


@mcp.tool
def get_variable(name: str) -> dict:
    """
    Get the value and info of a variable from the execution namespace.

    Args:
        name: The variable name to retrieve.

    Returns:
        Dictionary with:
        - exists: Whether the variable exists
        - type: The type of the variable
        - value: String representation (truncated if too long)
        - shape: Shape if it's a numpy array or pandas DataFrame
        - columns: Column names if it's a DataFrame
        - dtypes: Data types if it's a DataFrame
    """
    global _execution_namespace

    if name not in _execution_namespace:
        return {'exists': False, 'error': f"Variable '{name}' not found"}

    var = _execution_namespace[name]
    result = {
        'exists': True,
        'type': type(var).__name__,
    }

    # Handle pandas DataFrames specially
    try:
        import pandas as pd
        if isinstance(var, pd.DataFrame):
            result['shape'] = var.shape
            result['columns'] = list(var.columns)
            result['dtypes'] = {str(k): str(v) for k, v in var.dtypes.items()}
            result['head'] = var.head(10).to_string()
            return result
        elif isinstance(var, pd.Series):
            result['shape'] = var.shape
            result['dtype'] = str(var.dtype)
            result['head'] = var.head(10).to_string()
            return result
    except ImportError:
        pass

    # Handle numpy arrays specially
    try:
        import numpy as np
        if isinstance(var, np.ndarray):
            result['shape'] = var.shape
            result['dtype'] = str(var.dtype)
            if var.size <= 100:
                result['value'] = repr(var)
            else:
                result['value'] = f"Array with shape {var.shape}, dtype {var.dtype}"
            return result
    except ImportError:
        pass

    # Generic representation
    str_repr = repr(var)
    if len(str_repr) > 5000:
        str_repr = str_repr[:5000] + '... (truncated)'
    result['value'] = str_repr

    return result


@mcp.tool
def list_variables() -> dict:
    """
    List all variables in the execution namespace.

    Returns:
        Dictionary with variable names as keys and their types as values.
    """
    global _execution_namespace

    variables = {}
    for name, value in _execution_namespace.items():
        if not name.startswith('_'):
            var_info = {'type': type(value).__name__}

            # Add shape for arrays/dataframes
            if hasattr(value, 'shape'):
                var_info['shape'] = value.shape
            elif hasattr(value, '__len__'):
                try:
                    var_info['length'] = len(value)
                except TypeError:
                    pass

            variables[name] = var_info

    return {'variables': variables, 'count': len(variables)}


@mcp.tool
def clear_namespace() -> dict:
    """
    Clear all variables from the execution namespace.

    Returns:
        Confirmation message.
    """
    global _execution_namespace
    count = len(_execution_namespace)
    _execution_namespace = {}
    return {'success': True, 'cleared_count': count}


@mcp.tool
def load_csv_to_namespace(
    file_path: str,
    variable_name: str,
    encoding: str = "utf-8",
    delimiter: str = ",",
    header: int | None = 0
) -> dict:
    """
    Load a CSV file directly into the execution namespace.

    Args:
        file_path: Path to the CSV file.
        variable_name: Name for the DataFrame variable.
        encoding: File encoding (default: utf-8).
        delimiter: Column delimiter (default: comma).
        header: Row number to use as header (None for no header).

    Returns:
        Information about the loaded DataFrame.
    """
    global _execution_namespace

    try:
        import pandas as pd
        df = pd.read_csv(
            file_path,
            encoding=encoding,
            delimiter=delimiter,
            header=header
        )
        _execution_namespace[variable_name] = df

        return {
            'success': True,
            'variable_name': variable_name,
            'shape': df.shape,
            'columns': list(df.columns),
            'dtypes': {str(k): str(v) for k, v in df.dtypes.items()},
            'head': df.head(5).to_string()
        }
    except Exception as e:
        return {
            'success': False,
            'error': f"{type(e).__name__}: {str(e)}"
        }


if __name__ == "__main__":
    mcp.run(transport="sse", host="0.0.0.0", port=8002)
