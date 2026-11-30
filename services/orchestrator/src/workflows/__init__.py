"""Workflows per run kind: validate (Z17), discover (Z18). The app builds them with
real service clients in main.default_workflows; tests build them with fakes. A run
whose kind has no workflow yet ends with a clear error instead of fake results."""
