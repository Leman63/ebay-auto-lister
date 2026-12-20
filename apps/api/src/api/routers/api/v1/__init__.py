"""The app's versioned HTTP API. The gateway in front already requires a Mistral sign-in."""

from fastapi import params

segment = "v1"

dependencies: tuple[params.Depends, ...] = ()
