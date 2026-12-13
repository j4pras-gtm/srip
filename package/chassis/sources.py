#!/usr/bin/env python3
"""
sources.py — input adapter for the site build.

Every content slot is declared in a manifest (default:
``asset content/sources.json``) with a ``type``. Two providers ship:

  file  reads JSON from the package (the MVP path)
  api   fetches JSON over HTTP (pluggable; not used until a slot declares it)

Adding a provider means adding one class to ``PROVIDERS`` and nothing else —
no template, component or container change.

Secrets: ``${VAR}`` in header values is resolved from the environment at build
time. Secrets are never written to the manifest, the raw cache or the output.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

MANIFEST = "sources.json"
RAW_DIR = "_raw"


class SourceError(RuntimeError):
    pass


def _resolve(value, environ=None):
    """Expand ${VAR} from the environment. Unknown vars resolve to ''."""
    env = os.environ if environ is None else environ
    return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}",
                  lambda m: env.get(m.group(1), ""), str(value))


class FileSource:
    """MVP provider: JSON files shipped inside the package."""

    type = "file"

    def __init__(self, spec: dict, base: Path):
        self.spec = spec
        self.base = base

    def fetch(self, slug: str | None = None):
        rel = self.spec["path"]
        if slug is not None:
            rel = rel.format(slug=slug)
        path = Path(self.base) / rel
        if not path.exists():
            raise SourceError(f"file source not found: {path}")
        return json.loads(path.read_text(encoding="utf-8"))


class ApiSource:
    """Pluggable provider: fetch JSON from an endpoint.

    spec:
      url:      endpoint, may contain {slug}
      headers:  optional dict; ${VAR} resolved from the environment
      cache:    optional, defaults True — raw bodies kept under _raw/ for provenance
    """

    type = "api"

    def __init__(self, spec: dict, base: Path):
        self.spec = spec
        self.base = base

    def fetch(self, slug: str | None = None):
        url = _resolve(self.spec["url"]).format(slug=slug or "")
        headers = {k: _resolve(v) for k, v in (self.spec.get("headers") or {}).items()}
        req = urllib.request.Request(url, headers=headers or {"Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
        except urllib.error.URLError as e:
            raise SourceError(f"api source failed: {url} :: {e}") from e

        if self.spec.get("cache", True):
            raw_dir = Path(self.base) / RAW_DIR
            raw_dir.mkdir(parents=True, exist_ok=True)
            name = hashlib.sha1(url.encode()).hexdigest()[:12]
            stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
            (raw_dir / f"{stamp}_{name}.json").write_bytes(raw)
            (raw_dir / f"{stamp}_{name}.url.txt").write_text(url, encoding="utf-8")

        return json.loads(raw)


PROVIDERS = {FileSource.type: FileSource, ApiSource.type: ApiSource}


def load_manifest(base: Path, manifest_path: str = MANIFEST) -> dict:
    path = Path(base) / manifest_path
    if not path.exists():
        raise SourceError(f"manifest not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def get_provider(spec: dict, base: Path):
    kind = (spec or {}).get("type", "file")
    if kind not in PROVIDERS:
        raise SourceError(f"unknown source type {kind!r}; available: {sorted(PROVIDERS)}")
    return PROVIDERS[kind](spec, base)


def resolve_slot(slot: dict, key: str, base: Path):
    """Return a fetch(slug=None) callable for manifest[slot][key]."""
    spec = (slot or {}).get(key)
    if not spec:
        return None
    provider = get_provider(spec, base)
    return provider.fetch


def load_all(base: Path, manifest_path: str = MANIFEST) -> dict:
    """Load every declared slot. Returns {slot: {kind: fetch_callable}}."""
    manifest = load_manifest(base, manifest_path)
    out = {}
    for slot, kinds in manifest.items():
        if str(slot).startswith(("_", "$")) or not isinstance(kinds, dict):
            continue
        out[slot] = {kind: resolve_slot(kinds, kind, base) for kind in (kinds or {})}
    return out
