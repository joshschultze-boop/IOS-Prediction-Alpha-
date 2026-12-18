"""Saved-model support for the site.

shared.py       copied unchanged from the main app (DataFramePreprocessor, read_csv_as_text). A saved model's
                fitted preprocessor is a DataFramePreprocessor, so this file must be here to load it.
saved_model.py  copied unchanged from the main app: reading a saved model file and predicting with it.

Unlike the main app's models/__init__.py, this one doesn't import the model files: the site never fits a model.
If the main app's save step says a saved model needs a model file (for example models/bart.py), copy that file here.
"""
