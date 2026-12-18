"""Saved model files: writing, reading, and predicting with them.

The main app's Predictions page writes a saved model file (models/saving.py), and the prediction site
reads it. Both apps use this same file, so a saved model predicts on the site exactly the way it was
checked when it was saved.

A saved model file is one dictionary written with joblib. It holds the fitted DataFramePreprocessor and the
fitted model, the predictor and target columns, the cleaning and preprocessing steps to run on a new property,
and a short summary. It holds no rows of the training or test data. (models/saving.py lists every entry.)

Reading a joblib file runs code from it, like any pickle. Only read files you made yourself.
"""

from io import BytesIO
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

FORMAT = "lease-rent-model"
FORMAT_VERSION = 1
FILE_EXTENSION = ".joblib"


# ---------------------------------------------------------------------
# Writing and reading
# ---------------------------------------------------------------------

def to_bytes(bundle):
    """The saved model as file bytes."""
    buffer = BytesIO()
    joblib.dump(bundle, buffer, compress=3)
    return buffer.getvalue()


def from_bytes(data):
    return _checked(joblib.load(BytesIO(data)))


def load(path):
    return _checked(joblib.load(Path(path)))


def _checked(bundle):
    if not isinstance(bundle, dict) or bundle.get("format") != FORMAT:
        raise ValueError("This isn't a saved lease rent model (save one from the main app's Predictions page).")
    if bundle.get("format_version", 0) > FORMAT_VERSION:
        raise ValueError("This model was saved by a newer version of the app. Copy the newer "
                         "models/saved_model.py into this app.")
    return bundle


# ---------------------------------------------------------------------
# Predicting
# ---------------------------------------------------------------------

def predictor_columns(bundle, table):
    """
    The predictor columns of a table read with read_csv_as_text (models/shared.py), with number and date
    columns turned into numbers: the same as predictors() inside run_model in models/shared.py.
    """
    numbers = bundle["numerical"] + bundle["dates"]
    X = table[numbers + bundle["categorical"]].copy()
    for column in numbers:
        X[column] = pd.to_numeric(X[column], errors="coerce")
    return X


# How the prepared rows are handed to the fitted model's .predict(), for model files that change them first
# (a Keras network can't take blanks, so its file might fill them with 0 and pass a float32 array).
# models/saving.py finds the one that reproduces the model file's predictions, including on rows with blanks.
INPUT_CONVERSIONS = {
    "as prepared": lambda X: X,
    "as an array": lambda X: X.to_numpy(dtype="float64"),
    "as a float32 array": lambda X: X.to_numpy(dtype="float32"),
    "blanks as 0": lambda X: X.fillna(0),
    "blanks as 0, as an array": lambda X: X.fillna(0).to_numpy(dtype="float64"),
    "blanks as 0, as a float32 array": lambda X: X.fillna(0).to_numpy(dtype="float32"),
    "blanks as -1": lambda X: X.fillna(-1),
    "blanks as -1, as an array": lambda X: X.fillna(-1).to_numpy(dtype="float64"),
    "blanks as -1, as a float32 array": lambda X: X.fillna(-1).to_numpy(dtype="float32"),
}


def predict_prepared(bundle, X):
    """Predictions for rows already prepared by the bundle's preprocessor."""
    if bundle["predict_saved"] is not None:      # the model file says how to predict (SAVED_VARIABLES)
        predictions = bundle["predict_saved"](bundle["fitted"], X)
    else:
        predictions = bundle["fitted"].predict(INPUT_CONVERSIONS[bundle["input"]](X))
    return np.asarray(predictions, dtype=float).reshape(-1)


def predict(bundle, table):
    """One prediction per row of the table (a table read with read_csv_as_text, like the Predictions page's test data)."""
    return predict_prepared(bundle, bundle["preprocessor"].transform(predictor_columns(bundle, table)))


# ---------------------------------------------------------------------
# Notes about one property (shown next to its prediction on the site)
# ---------------------------------------------------------------------

def unseen_categories(bundle, table, row=0):
    """
    Category values the model treats as "unknown" for one row: values seen fewer than min_frequency times in
    training (or never), and blanks. Uses the same cleanup of the values as DataFramePreprocessor.
    """
    preprocessor = bundle["preprocessor"]
    X = predictor_columns(bundle, table)
    blank, unseen = [], []
    for column in bundle["categorical"]:
        raw = X[column].iloc[row]
        value = pd.Series([raw]).fillna("unknown").astype(str).str.replace(r"^(-?\d+)\.0+$", r"\1", regex=True).iloc[0]
        if value == "unknown":
            blank.append(column)
        elif value not in preprocessor.kept_categories_[column]:
            unseen.append(f"{column} \"{value}\"")
    notes = []
    if unseen:
        notes.append(f"Not in at least {preprocessor.min_frequency} training rows, so the model treats them as "
                     "\"unknown\": " + ", ".join(unseen) + ".")
    if blank:
        notes.append("Blank or unknown, so the model uses its \"unknown\" category: " + ", ".join(blank) + ".")
    return notes


def outside_training_range(bundle, table, row=0):
    """Number and date predictors of one row that are outside the range seen in training."""
    X = predictor_columns(bundle, table)
    start_date = pd.Timestamp(bundle["recipe"]["preprocessing_settings"]["start_date"])

    def shown(column, value):
        if column in bundle["dates"]:
            return f"{start_date + pd.Timedelta(days=float(value)):%Y-%m-%d}"
        return f"{value:,.6g}"

    outside = {}
    for column, (low, high) in bundle["training_ranges"].items():
        value = X[column].iloc[row]
        if pd.notna(value) and not low <= value <= high:
            outside[column] = (f"{column} {shown(column, value)} is outside the training range "
                               f"({shown(column, low)} to {shown(column, high)}).")
    # A log column says the same as its source column, so it's left out when the source is listed.
    return [note for column, note in outside.items()
            if not (column.endswith(("_log1p", "_log")) and column.rsplit("_", 1)[0] in outside)]
