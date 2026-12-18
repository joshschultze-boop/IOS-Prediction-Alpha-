# app.py  (start the site with:  streamlit run app.py)
# Lease rent estimate: enter a property, get its estimated monthly rent from your saved models.
#
# Password protected (auth.py). The models are the files in saved_models/, saved from the main app's
# Predictions page (section 6). A property is cleaned and preprocessed exactly like the main app's Test Data
# page does, with the steps saved with each model, then predicted like the Predictions page (estimator.py).
# The site uses no comp sheets, training data or test data: only the saved models and public Census files.

from pathlib import Path

import pandas as pd
import streamlit as st

import auth
import cleaning.steps as cleaning_steps
import estimator
import preprocessing.steps as preprocessing_steps
from cleaning.template import _entry_boxes   # the main app's entry-form boxes, so values come in the same format

TITLE = "🏗️ Lease rent estimate"
SAVED_MODELS = Path(__file__).parent / "saved_models"
MODELS_TO_START_WITH = 2

st.set_page_config(page_title="Lease rent estimate", page_icon="🏗️", layout="wide", initial_sidebar_state="collapsed")
auth.require_password(TITLE)   # nothing below runs until the right password is entered


@st.cache_resource(show_spinner="Loading the models...")
def load_models(files):
    """The saved models. `files` (names and modification times) makes a changed folder load again."""
    return estimator.load_models(SAVED_MODELS)


def money(value):
    return f"${value:,.2f}"


def shown(column, value):
    """A looked-up value as text, e.g. 0.36 miles."""
    if pd.isna(value):
        return ""
    number = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    if pd.isna(number) or column in ("Zoning",):
        return str(value)
    if column == "Distance to Interstate":
        return f"{number:.2f} miles"
    if column == "Lease BCR":
        return f"{number:.3f}"
    return f"{number:.6f}" if column in ("Latitude", "Longitude") else f"{number:g}"


def show_models_info(models):
    with st.expander("About the models"):
        for model in models:
            bundle = model["bundle"]
            if bundle is None:
                st.warning(f"**{model['file']}** couldn't be loaded: {model['problem']}")
                continue
            parameters = ", ".join(f"{name} = {len(value)} rows" if isinstance(value, list) else f"{name} = {value}"
                                   for name, value in bundle["parameters"].items())
            st.write(f"**{bundle['name']}**: {bundle['model_name']}. {bundle['description']}")
            st.caption(f"Settings: {parameters or 'none'}. Random seed {bundle['seed']}. "
                       f"Trained on {bundle['training_rows']} properties. Saved {bundle['saved_at'][:10]}.")
            errors = bundle.get("test_errors")
            if errors:
                st.caption(f"On {errors['Observations scored']} test properties: RMSE {money(errors['RMSE'])}, "
                           f"proportional error {errors['Proportional Error']:.1%}.")
            for note in model["version_notes"]:
                st.caption(f"⚠️ {note} Predictions may differ slightly from the main app; pin the saved versions "
                           "in requirements.txt.")


st.title(TITLE)
files = tuple((path.name, path.stat().st_mtime_ns) for path in sorted(SAVED_MODELS.glob("*.joblib")))
models = load_models(files)
usable = [model for model in models if model["bundle"] is not None]
if not usable:
    st.error("No models are available right now.")
    show_models_info(models)
    st.stop()

names = [model["bundle"]["name"] for model in usable]
if len(usable) > MODELS_TO_START_WITH:
    chosen_names = st.multiselect("Models", names, default=names[:MODELS_TO_START_WITH])
else:
    chosen_names = names
chosen = [model["bundle"] for model in usable if model["bundle"]["name"] in chosen_names]
st.write("Enter a property to estimate its monthly rent"
         + (f" with {' and '.join(chosen_names)}." if len(chosen_names) <= 3 else "."))


# --- The property ---

with st.form("property"):
    st.subheader("Property")
    entry = _entry_boxes(estimator.FORM_REQUIRED, required=True)
    with st.expander("Optional, but recommended"):
        entry.update(_entry_boxes(estimator.FORM_OPTIONAL, required=False))
    clicked = st.form_submit_button("Estimate rent", type="primary", disabled=not chosen)

if clicked:
    missing = [column for column in estimator.FORM_REQUIRED if entry[column] is None]
    if missing:
        st.error("Fill in these required fields first: " + ", ".join(missing))
    else:
        with st.spinner("Looking up the address and preparing the property..."):
            results, prepared = estimator.estimate(entry, chosen)
        st.session_state["estimate"] = {"entry": entry, "results": results, "prepared": prepared}


# --- The estimate (from the last click) ---

estimate = st.session_state.get("estimate")
if estimate:
    results, prepared = estimate["results"], estimate["prepared"]
    st.header("Estimate")
    if prepared:
        st.write(f"**{prepared['looked_up'].get('Full Address') or estimate['entry']['Street Address']}**")

    boxes = st.columns(max(len(results), 1))
    for box, result in zip(boxes, results):
        bundle = result["bundle"]
        with box:
            if result["problem"]:
                st.error(f"**{bundle['name']}**: {result['problem']}")
                continue
            target = bundle["target"]
            if target == "Monthly Rent":
                st.metric(f"{bundle['name']}: estimated monthly rent", money(result["prediction"]))
            else:
                st.metric(f"{bundle['name']}: predicted {target}", f"{result['prediction']:,.4g}")
            for note in result["notes"]:
                st.caption(f"ℹ️ {note}")

    if prepared:
        for note in prepared["notes"]:
            st.warning(f"{note} The estimate may be less reliable.")
        looked_up = prepared["looked_up"]
        latitude, longitude = (pd.to_numeric(pd.Series([looked_up.get(c)]), errors="coerce").iloc[0]
                               for c in ("Latitude", "Longitude"))
        left, right = st.columns(2)
        with left:
            st.write("**What the site looked up**")
            st.dataframe(pd.DataFrame({"": list(looked_up),
                                       "Value": [shown(column, value) for column, value in looked_up.items()]}),
                         hide_index=True)
        with right:
            if pd.notna(latitude) and pd.notna(longitude):
                st.map(pd.DataFrame({"lat": [latitude], "lon": [longitude]}), zoom=11, height=300)
        warnings_found = (any(icon == "⚠️" for icon, *_ in prepared["cleaning_report"])
                          or any(row[0] == "⚠️" for row in prepared["preprocessing_report"]))
        with st.expander("Processing steps", expanded=warnings_found):
            cleaning_steps.show_report(prepared["cleaning_report"])
            preprocessing_steps.show_report(prepared["preprocessing_report"])

show_models_info(models)
st.caption("Estimates come from statistical models and are not appraisals. Address lookups by Nominatim, "
           "© OpenStreetMap contributors (openstreetmap.org/copyright). Metro areas from U.S. Census Bureau "
           "delineation files; roads from Census TIGER/Line.")
auth.sign_out_button()
