# Lease rent estimate

A password-protected website that estimates the monthly lease rent of one property, using one or two models you
fitted and saved in the main Lease Comps app. A visitor signs in, types in a property (the same fields as the main
app's Test Data form, without Monthly Rent), and gets an estimate from each model, with notes when the property is
unlike the training data.

The site uses **no comp sheets, training data or test data**. Everything it needs is in this folder:

| In this folder | What it is |
|---|---|
| `app.py` | The page: the property form and the estimates |
| `auth.py`, `password_hash.py` | The password gate |
| `estimator.py` | Prepares one property and gets each model's estimate |
| `saved_models/` | Your saved models (`.joblib` files) from the main app |
| `cleaning/`, `preprocessing/` | Copied **unchanged** from the main app, so a property is cleaned and preprocessed exactly the same way |
| `models/shared.py`, `models/saved_model.py` | Copied unchanged from the main app: the data preparation class and the saved-model reader |
| `data/list1_2023.xlsx`, `data/list2_2023.xlsx` | Public Census metro-area (CBSA) lists, for the CBSA steps |
| `data/tl_2025_us_primaryroads/` | Where the public Census highway shapefile goes (step 3) |
| `tools/make_password_hash.py` | Makes the line that sets the password |
| `tools/check_password.py` | Checks a password against that line, if signing in doesn't work |

## How a property becomes an estimate

The same steps as the main app's Test Data page followed by its Predictions page, with the steps and settings
that were saved with each model:

1. **Clean**: the property is typed into an empty comp sheet and the cleaning steps run (address, geocoding,
   County, CBSA, distance to the interstate, Lease BCR, ...). County is the one typed into the form if there is
   one; otherwise the address lookup's; otherwise the Census Bureau's free geocoder is asked which county the
   property's coordinates are in (automatic, nothing to download).
2. **Row rules**: Year Built above 9999 can't be estimated. A property that's missing information, is in a state
   outside the training data, or has Lease BCR above the training limit still gets an estimate, with a warning.
3. **Preprocess**: the preprocessing steps run, without rent (dates become days since the saved start date, log
   columns, ratios, ...).
4. **Predict**: the model's saved preparation (categories, one-hot columns, scaling) and the fitted model predict.

When the main app saved each model, it checked that the saved file reproduces the Predictions page's predictions
exactly, including on rows with blank values.

---

## Setting it up

### 1. Save one or two models in the main app

In the main app (with the changes in `main-app-changes`), fit a model on the **Predictions** page, then use
section **6. Save this model for the prediction site**:

- Check the cleaning and preprocessing steps it shows. They start from your Test Data run, so normally you
  don't change anything. The start date for dates must be the one your training data used.
- Click **Check and prepare the file**, then **Download the model file**.
- Note the package versions it lists (step 4), and any model file it says to copy into `models/`.

Put the downloaded `.joblib` files in `saved_models/`.

### 2. Make a private GitHub repository

Create a new repository on GitHub and choose **Private**. Upload everything in this folder to it (on GitHub:
**Add file → Upload files**, or with git).

It must be private because the code and the model files are in it. In a public repository, anyone could download
the model files without the password.

### 3. Add the highway shapefile

Copy every `tl_2025_us_primaryroads.*` file (`.shp`, `.shx`, `.dbf`, `.prj`, and any others with that name) from
your main app's `data/tl_2025_us_primaryroads/` folder into this folder's `data/tl_2025_us_primaryroads/`.
GitHub refuses single files over 100 MB; the primary roads files are normally well under that.

### 4. Pin the package versions

Open `requirements.txt` and change the lines to the exact versions the save step listed (for example
`scikit-learn==1.5.2`, `pandas==2.2.3`). Uncomment the model libraries your models need (for example
`lightgbm==4.5.0`). With the same versions, the site prepares and predicts exactly as the main app did. A model
saved with a different scikit-learn version may load with a warning or not at all. The site's **About the models**
section shows any version that doesn't match.

### 5. Make the password

On your computer, in this folder:

```
python3 tools/make_password_hash.py
```

Type a password of at least 12 characters (three or four unrelated words is easy to remember and hard to guess),
or press Enter to get a strong random one. It prints one line like:

```
password_hash = "pbkdf2_sha256$600000$...$..."
```

That line is what you give the site (steps 6 and 7). The password itself isn't stored anywhere, so keep it in a
password manager.

### 6. Try it on your computer (optional)

```
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml     # then replace its last line with yours
streamlit run app.py
```

`.gitignore` keeps `.streamlit/secrets.toml` out of GitHub. Don't commit it.

### 7. Put it online (Streamlit Community Cloud)

1. Go to [share.streamlit.io](https://share.streamlit.io), sign in with GitHub, and allow access to private
   repositories when it asks.
2. **Create app** → choose your repository, the `main` branch, and `app.py` as the main file.
3. Open **Advanced settings**:
   - **Python version**: the same version the save step showed.
   - **Secrets**: paste your `password_hash = "..."` line.
4. **Deploy**.
5. An app from a private repository starts private: only you can open it. To let people reach the sign-in page,
   open the app's **Settings → Sharing** and choose **This app is public and searchable**. That makes the page
   reachable. The code and model files stay private, and the password still guards everything past the sign-in
   page.

Free Community Cloud allows only one private app at a time. Making this one public (step 5) frees that slot.

---

## The password

### Can I keep the password in GitHub, where only I can see it?

Don't put the password, or even the hash line, in GitHub, private repository or not:

- Anyone you ever give access to the repository can read it.
- Git keeps every past version, so deleting it later doesn't remove it from the history.
- GitHub's own "Secrets" (Settings → Secrets and variables) can only be read by GitHub Actions workflows. Streamlit
  Community Cloud can't read them.

Instead, the hash line goes in the app's **Secrets** on Streamlit Community Cloud (step 7). Secrets live in the
app's settings, outside the repository. Only developers of your Community Cloud workspace can open the settings;
visitors can't. On your computer, the line goes in `.streamlit/secrets.toml`, which is never committed.

The site only ever has the **hash**. A hash can't be turned back into the password, and it can't be typed
in to sign in. So even someone who saw the secret couldn't use it, as long as the password is long and not a
common one.

### Changing the password

1. Run `python3 tools/make_password_hash.py` again.
2. On share.streamlit.io, open the app's **Settings → Secrets**, replace the `password_hash` line, and **Save**.
3. Open the site and sign in with the new password. If the old one still works after a minute, use **Reboot app**
   in the app's menu.

Everyone who was signed in is signed out, because their sign-in belonged to the old password.

### Who can get in

Everyone who knows the password. A shared password can be passed on, and the only way to take someone's access away
is to change it for everyone. If you need per-person access, Community Cloud can keep the app private and let you
invite people by email (Settings → Sharing). Streamlit also supports sign-in with Google or Microsoft accounts
(`st.login`). Either can replace, or sit in front of, this password.

### If something doesn't work

| What you see | What to do |
|---|---|
| "This site isn't set up yet: it has no password" | The `password_hash` line isn't in Secrets, or isn't at the very top (above any `[section]` line), or has curly quotes. Paste it again, **Save**, then **Reboot app**. |
| "Wrong password." | Run `python3 tools/check_password.py`, paste the line from Secrets, and type the password. It tells you whether they go together. At sign-in, type the password, not the line. |
| "...still missing Distance to Interstate. The highway map isn't on the site" | Add the highway shapefile (step 3). |
| A warning "Missing County" | Neither the address lookup nor the Census geocoder found a county (one may have been down). Type the County in the form; "adams", "Adams Co." and "Adams County, CO" all become "Adams County". |
| "Too many wrong passwords" / "Sign-in is paused" | Open the site in a new tab / wait 5 minutes. |

---

## Security: what protects what

| What | Protected by |
|---|---|
| The form and the estimates | The password. Nothing past the sign-in form is sent to the browser until it's right. Each browser tab gets 5 tries, each wrong try waits longer (1, 3, 5, 7, 9 seconds), and 30 wrong passwords across all visitors in 10 minutes pause sign-in for 5 minutes. |
| The password | It's never stored. Only a salted PBKDF2-SHA256 hash (600,000 rounds) is kept, in the app's Secrets. It's compared in constant time. |
| The code and the model files | The private GitHub repository. |
| Error details | `.streamlit/config.toml` shows visitors a generic message. File paths and tracebacks only go to the app's logs, which only you can see. The developer menu is hidden. |
| Model files | Loaded only from `saved_models/` in your repository. The site never accepts uploaded model files, because loading a `.joblib` file runs code from it. |
| The connection | HTTPS, on Streamlit Community Cloud's `*.streamlit.app` address. |

Things to know:

- **The model files contain what the models learned, but none of your rows.** That includes the category values
  that appeared at least 3 times in training (cities, zips, counties, zoning codes, ...), each number column's
  minimum and maximum, and the coefficients or trees (a tree's leaves are averages of training rents). That's
  why the repository is private.
- **Sign-in lasts while the browser tab is open.** Reloading the page asks for the password again.
- **The site-wide pause can be set off by anyone.** Someone typing wrong passwords on purpose can pause sign-in
  for everyone for 5 minutes. Change `SITE_WIDE_LIMIT` and `PAUSE` in `auth.py` if that matters more than
  slowing down guessing.

## Address lookups (Nominatim)

Geocoding uses OpenStreetMap's free Nominatim service, through the same cleaning code as the main app. Its
[usage policy](https://operations.osmfoundation.org/policies/nominatim/) requires:

- **At most 1 request a second for the whole site**, counted across all its visitors. The site cleans one
  property at a time across all visitors, at least a second apart.
- **An identifying user agent.** The cleaning code sends `hampton-yards-lease-comps`. Adding a contact email to
  it in `cleaning/functions.py` (for example `hampton-yards-lease-comps (you@example.com)`) is recommended and
  doesn't change any results.
- **Attribution.** The page shows "© OpenStreetMap contributors".
- **Caching.** The site remembers the last 500 properties it cleaned, so an address isn't looked up twice while
  the site is running.

That suits occasional use by a small group. For heavy use, use a paid geocoding service instead.

## Keeping the site in step with the main app

`cleaning/`, `preprocessing/`, `models/shared.py` and `models/saved_model.py` are copies of the main app's
files. If you change any of them in the main app, copy them here too and save your models again, so the site
keeps preparing properties exactly as your training data was prepared.

## Updating the models

Save the new model in the main app, then put the `.joblib` file in `saved_models/` on GitHub (**Add file →
Upload files**; delete the old file if it's being replaced). Community Cloud redeploys the site when the
repository changes. If there are more than two models, the site starts with the first two alphabetically and lets
visitors choose.
