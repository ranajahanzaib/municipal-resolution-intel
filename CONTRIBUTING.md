# Contributing

Contributions are welcome. Open an issue to discuss a substantial change, then submit a pull request with a focused diff and a clear description of its behavior and rationale.

## Development setup

Clone the repository and install the Python and web dependencies as described in the [README](README.md#quick-start). Create a feature branch before making changes.

```bash
git clone https://github.com/ranajahanzaib/municipal-resolution-intel.git
cd municipal-resolution-intel
git switch -c your-change
```

## Contribution guidelines

- Include or update tests for behavior changes.
- Run the relevant checks from the README and describe any checks that could not run.
- Update documentation when commands, outputs, data handling, or limitations change.
- Keep datasets, raw request descriptions, credentials, model weights, and generated vectors out of commits.
- Use small synthetic fixtures for tests. Clearly label any demonstration data that is not observed source data.
- Follow the [Code of Conduct](CODE_OF_CONDUCT.md).

Submit the branch as a pull request to `main`. The pull request template lists the information reviewers need.
