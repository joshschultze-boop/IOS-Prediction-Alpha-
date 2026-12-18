"""Estimating rent for one property with the saved models.

A property goes through exactly what the main app does to a typed-in property on its Test Data page, with the
steps and settings saved with each model, and then through the Predictions page's prediction code
(models/saved_model.py, shared with the main app):
  A. Clean it: cleaning/steps.py clean_excel(), with the property typed into an empty comp sheet
  B. Check the row rules (preprocessing/steps.py find_row_problems): Year Built above 9999 can't be estimated
     (the Test Data page always removes those); anything else (missing information, a state or Lease BCR outside
     the training data) is shown as a note, like the Test Data page's "kept, but" list
  C. Preprocess it: preprocessing/steps.py run_steps(), without rent
  D. Store it the way the Test Data page does (through a CSV), read it the way the Predictions page does, and predict

Address lookups use OpenStreetMap's Nominatim service (in cleaning/functions.py). Its usage policy allows at most
one request a second for the whole site and asks for results to be cached, so cleaning runs one property at a
time across all visitors, and cleaned properties are remembered (CACHE_SIZE of them) while the site is running.
"""

import threading
import time
import warnings
from collections import OrderedDict
from importlib import metadata
from io import BytesIO
from pathlib import Path

import pandas as pd

import cleaning.steps as cleaning_steps
import preprocessing.steps as preprocessing_steps
from cleaning.template import OPTIONAL_COLUMNS, REQUIRED_COLUMNS, blank_sheet
from models import saved_model
from models.shared import read_csv_as_text

# The Test Data page's columns that identify a property (not model inputs).
PROPERTY_COLUMNS = ["Sheet Row", "Street Address", "Full Address"]

# The form asks for what the Test Data page's form asks for, without Monthly Rent (the site doesn't compare
# with an actual rent).
FORM_REQUIRED = {column: kind for column, kind in REQUIRED_COLUMNS.items() if column != "Monthly Rent"}
FORM_OPTIONAL = dict(OPTIONAL_COLUMNS)

# What cleaning looked up or worked out, shown under the estimate.
LOOKED_UP = ["Full Address", "Latitude", "Longitude", "County", "CBSA", "Distance to Interstate", "Zoning", "Lease BCR"]

CACHE_SIZE = 500


class CantEstimate(Exception):
    """The property can't be estimated (the message says why)."""


# ---------------------------------------------------------------------
# Loading the saved models
# ---------------------------------------------------------------------

def load_models(folder):
    """
    Every saved model in the folder: [{"file", "bundle" (None if it couldn't be read), "problem", "version_notes"}].
    """
    models = []
    for path in sorted(Path(folder).glob("*" + saved_model.FILE_EXTENSION)):
        entry = {"file": path.name, "bundle": None, "problem": None, "version_notes": []}
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                entry["bundle"] = saved_model.load(path)
        except ModuleNotFoundError as error:
            top = (error.name or "").split(".")[0]
            entry["problem"] = (f"it needs models/{error.name.split('.')[-1]}.py: copy it from the main app's models folder."
                                if top == "models" else
                                f"it needs the {top} package: add the line the main app listed for it to requirements.txt.")
        except Exception as error:
            entry["problem"] = str(error)
        else:
            entry["version_notes"] = _version_notes(entry["bundle"], caught)
        models.append(entry)
    return models


def _version_notes(bundle, caught_warnings):
    notes = []
    for package, saved in bundle.get("versions", {}).items():
        if package == "python":
            continue
        try:
            installed = metadata.version(package)
        except metadata.PackageNotFoundError:
            installed = "not installed"
        if installed != saved:
            notes.append(f"Saved with {package} {saved}; this site has {installed}.")
    notes += [str(warning.message) for warning in caught_warnings if "version" in str(warning.message).lower()]
    return notes


# ---------------------------------------------------------------------
# A. Cleaning (one property at a time across all visitors, remembered)
# ---------------------------------------------------------------------

_cleaning_lock = threading.Lock()
_last_cleaning_finished = [0.0]
_cleaned = OrderedDict()


def clean_property(entry, cleaning_choices, cleaning_settings):
    """(cleaned comp sheet as Excel bytes, cleaning report) for one typed-in property."""
    key = repr((sorted(entry.items()), list(cleaning_choices), sorted(cleaning_settings.items())))
    with _cleaning_lock:
        if key in _cleaned:
            _cleaned.move_to_end(key)
            return _cleaned[key]
        # At least a second since the last property's lookups, so the site never sends Nominatim more than one a second.
        time.sleep(max(0.0, 1.0 - (time.time() - _last_cleaning_finished[0])))
        try:
            cleaned = cleaning_steps.clean_excel(blank_sheet(), "Sheet1", [entry], cleaning_choices, cleaning_settings)
        finally:
            _last_cleaning_finished[0] = time.time()
        _cleaned[key] = cleaned
        while len(_cleaned) > CACHE_SIZE:
            _cleaned.popitem(last=False)
        return cleaned


# ---------------------------------------------------------------------
# A-D. One property, prepared with one model's saved steps
# ---------------------------------------------------------------------

def prepare_property(entry, recipe, row_checks):
    """
    The property as the Predictions page reads test data (one row, every value as text), plus what to show
    about it. Raises CantEstimate if it can't be estimated.
    """
    # A. Clean, exactly like the Test Data page (typed-in properties go into an empty sheet called Sheet1).
    cleaned_bytes, cleaning_report = clean_property(entry, recipe["cleaning_steps"], recipe["cleaning_settings"])
    cleaned = pd.read_excel(BytesIO(cleaned_bytes), sheet_name="Sheet1")
    cleaned.columns = [str(column).strip() for column in cleaned.columns]
    cleaned["Sheet Row"] = cleaned.index + 2
    cleaned = cleaned.loc[~cleaned.drop(columns="Sheet Row").isna().all(axis=1)]
    data, missing = preprocessing_steps.select_model_columns(cleaned, has_rent=False, extra_columns=PROPERTY_COLUMNS)
    if missing:
        raise CantEstimate("After cleaning, the property is still missing " + ", ".join(missing)
                           + ". Some lookups may not have finished; see Processing steps below.")

    # B. Row rules: Year Built above 9999 is always removed; the rest become notes.
    problems = preprocessing_steps.find_row_problems(data, row_checks["states_to_keep"], row_checks["lease_bcr_maximum"])
    row = data.index[0]
    removed = [problems.at[row, rule] for rule in preprocessing_steps.ALWAYS_APPLIED_RULES if problems.at[row, rule]]
    if removed:
        raise CantEstimate("; ".join(removed) + ".")
    notes = [problems.at[row, rule] + "." for rule in preprocessing_steps.ROW_RULES if problems.at[row, rule]]
    notes = [note.replace("State is", "State is outside the training data's states:") for note in notes]

    # C. Preprocess, exactly like the Test Data page (without rent).
    output, preprocessing_report = preprocessing_steps.run_steps(
        data, recipe["preprocessing_steps"], recipe["preprocessing_settings"], has_rent=False)

    # D. The model inputs, stored through a CSV like the Test Data page, then read like the Predictions page.
    property_columns = [column for column in PROPERTY_COLUMNS if column in data.columns]
    test_data = output.drop(columns=property_columns).reset_index(drop=True)
    test_data = pd.read_csv(BytesIO(test_data.to_csv(index=False).encode("utf-8")))

    looked_up = cleaned.iloc[0]
    return {
        "table": read_csv_as_text(test_data),
        "notes": notes,
        "looked_up": {column: looked_up[column] for column in LOOKED_UP if column in cleaned.columns},
        "cleaning_report": cleaning_report,
        "preprocessing_report": preprocessing_report,
    }


# ---------------------------------------------------------------------
# The estimate from each model
# ---------------------------------------------------------------------

def estimate(entry, bundles):
    """
    The property's estimate from each model: [{"bundle", "prediction" (None on a problem), "problem", "notes"}],
    and the prepared property (from the first model whose steps worked) for showing what was looked up.
    Models saved with the same steps share one preparation.
    """
    prepared_by_recipe, results, shown = {}, [], None
    for bundle in bundles:
        key = repr((bundle["recipe"], bundle["row_checks"]))
        if key not in prepared_by_recipe:
            try:
                prepared_by_recipe[key] = prepare_property(entry, bundle["recipe"], bundle["row_checks"])
            except CantEstimate as error:
                prepared_by_recipe[key] = error
        prepared = prepared_by_recipe[key]
        result = {"bundle": bundle, "prediction": None, "problem": None, "notes": []}
        if isinstance(prepared, CantEstimate):
            result["problem"] = str(prepared)
        else:
            shown = shown or prepared
            table = prepared["table"]
            predictors = bundle["numerical"] + bundle["dates"] + bundle["categorical"]
            missing = [column for column in predictors if column not in table.columns]
            if missing:
                result["problem"] = ("The property is missing columns this model uses: " + ", ".join(missing)
                                     + ". The model's saved steps don't make them.")
            else:
                result["prediction"] = float(saved_model.predict(bundle, table)[0])
                result["notes"] = (saved_model.unseen_categories(bundle, table)
                                   + saved_model.outside_training_range(bundle, table))
        results.append(result)
    return results, shown
