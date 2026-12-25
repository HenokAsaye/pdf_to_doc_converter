# Releasing

Releases go to [PyPI](https://pypi.org/project/pdf2doc-layout/) through
`.github/workflows/release.yml`. The workflow builds the package, checks its
metadata, installs the wheel on Linux, macOS, and Windows (Python 3.10 and
3.14), and only then publishes it. It authenticates with a PyPI API token stored as a GitHub repository secret.

## One-time setup

1. **PyPI token**: sign in at <https://pypi.org>, open
   *Account settings → API tokens → Add API token*, and create a token. Before
   the first release the `pdf2doc-layout` project does not exist yet, so the
   scope must be *Entire account*. Copy the token; PyPI shows it only once.
2. **GitHub secret**: in the repository's
   *Settings → Secrets and variables → Actions → New repository secret*, add
   it as `PYPI_API_TOKEN`. From a terminal, the same is
   `gh secret set PYPI_API_TOKEN --repo HenokAsaye/pdf_to_doc_converter`,
   which prompts for the value. Never commit a token or paste it anywhere else.
3. **After the first release**: create a new token scoped to the
   `pdf2doc-layout` project only, replace the `PYPI_API_TOKEN` secret with it,
   and delete the account-wide token on PyPI.
4. **TestPyPI** (optional, for dry runs): create a token the same way at
   <https://test.pypi.org> and add it as `TEST_PYPI_API_TOKEN`.
5. **Approval** (optional): in *Settings → Environments*, open `pypi` and add
   yourself under *Required reviewers*, so every upload waits for your
   approval. The environment appears there after the first release run.

## Making a release

1. Update `__version__` in `pdf2doc/__init__.py`, for example to `0.2.0`.
2. In `CHANGELOG.md`, move the entries under *Unreleased* into a new section
   for the version, with today's date, and update the links at the bottom.
   In `README.md`, check that *Install* fits the new version. Until 0.2.0 is out it
   tells users to install from GitHub; then make it `pip install "pdf2doc-layout[ocr]"`
   and remove the warning about PyPI there and in *Troubleshooting*.
3. Open a pull request with these two changes and merge it once CI passes.
4. Optional dry run: in *Actions → Release*, choose *Run workflow* on `main`.
   It publishes to TestPyPI; check the result with
   `pip install -i https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ pdf2doc-layout`.
5. On GitHub, *Releases → Draft a new release*: create the tag `v0.2.0` on
   `main` (it must match `__version__`, or the workflow stops), paste the
   changelog section as the description, and publish it.
6. If you set up required reviewers, approve the `pypi` deployment when the
   workflow asks. A minute later, `pip install pdf2doc-layout==0.2.0` works.

A version number can be uploaded to PyPI only once. If a release is broken,
fix it and release the next patch version, for example `0.2.1`.
