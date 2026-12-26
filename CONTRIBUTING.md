# Contributing to RoboRAM

Use `main` for the evaluator, examples, tests and documentation. The [project website](https://kuanchengwang.github.io/RoboRAM/) deploys from the root of `gh-pages`. Keep the branches separate so a benchmark install can skip the video library.

## Benchmark changes

Use Python 3.11 in a fresh environment. From the repository root, run the CPU checks before submitting a change.

```bash
python -m pip install -e '.[test]' build ruff==0.17.8
ruff check roboram_benchmark examples setup tests tools
ruff format --check roboram_benchmark examples setup tests tools
python -m pytest -q
python -m build
```

For a scoring change, include a small trace demonstrating the expected outcome and test both online and offline scoring. Describe any change to [seed selection, eligibility or metrics](PROTOCOL.md). For simulator changes, follow the [setup guide](setup/README.md) and include the tested task, seed, condition and simulator revision. Identify synthetic checks, recorded traces and fresh rollouts separately.

## Website changes

Use a separate checkout next to the benchmark repository. Only the first command is needed to create it.

```bash
git clone --single-branch --branch gh-pages https://github.com/KuanchengWang/RoboRAM.git ../RoboRAM-website
python tools/check_site.py ../RoboRAM-website
```

The [website guide](docs/website.md) identifies the source files. Stage new assets in the website checkout before running the check. Keep the [rollout index](docs/rollouts.csv) synchronized with the simulation gallery. Preview the site on a local server with HTTP range support. Check the task selectors, video playback and citation on desktop and mobile.

A push to `gh-pages` publishes the site. Review the staged files and confirm that every asset is intended for public access. Keep credentials, private model code, checkpoints, working drafts and experiment logs outside both checkouts.

## Checks and review

The Checks workflow builds the package, runs tests against its installed wheel, checks both example policies and validates the [citation](CITATION.cff). On the project repository it also compares the benchmark index against the website manifests and tracked media. Run it manually after a website-only change. For a paper revision, update the README citation, citation metadata and website BibTeX together.
