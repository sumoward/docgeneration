# AI Lessons Learned — Docgeneration

This page captures what I learned while building, modernizing, and testing **docgeneration** with AI coding tools.

## Key Takeaways

- Modernizing local document pipelines with AI highlighted how brittle implicit file paths and missing external binary checks can be across environments.
- Separating template parsing, merge execution, and PDF export into distinct steps made failures diagnosable and testable in CI.
- Running everything locally avoided API key management and kept sensitive documents off third-party services.

## Workflow Notes

- I keep verification automated (unit tests, linters, or offline checks) so AI-assisted changes are validated objectively rather than by eye.
- I review security-sensitive paths—credentials, proxy headers, serialization, and file I/O—explicitly before publishing a repository.
