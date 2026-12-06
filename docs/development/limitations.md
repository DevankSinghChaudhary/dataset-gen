# Limitations

This page describes the current limitations of DataSet Generation 0.1.1.

## Collection

- Only human-guided navigation collection (HIL Mode A) is supported. Automated link exploration with human classification (HIL Mode B) is not available.
- Collection is limited to the top-level page. Interactions inside iframes are not captured.
- Screenshots capture the browser viewport. Video recording and full-page screenshots are not supported.
- Each observation has a maximum of 250 actionable controls and 6,000 characters of visible text.
- Event capture uses fixed debounce and observation timing values. Some events or outcome observations may be missing.

## Data storage

- Running multiple URLs in the same session directory can overwrite previous event logs and screenshots.
- Only the URLs discovered by the final query for each topic are retained.
- Topic state and default demo output use package-relative directories. These locations are not configurable.

## Browser support

- Chromium is the supported browser.
- Browser configuration options are not exposed through the high-level `DataSet.run()` workflow.
- The browser collection subsystem does not require Codex at runtime, but the current package import structure initializes Codex when importing package modules.

## Generation and URL discovery

- URL discovery currently uses TinyFish as its provider.
- Discovered URLs receive basic blank-value filtering, not comprehensive URL validation or reachability checks.
- Generation quality depends on the selected Codex model and its adherence to the supplied instructions.
- The generation limit is instruction-based rather than strictly enforced by the Python implementation.

## Privacy

DataSet Generation includes redaction for recognized sensitive fields and parameters. However, redaction is based on predefined patterns and keywords.

Sensitive values entered into fields or parameters that are not recognized may remain in recorded data. Review collected datasets before sharing or using them for training.

## Testing

The current release has limited automated test coverage for model generation, URL discovery, and diagnostics. These components may require live service credentials during testing.
