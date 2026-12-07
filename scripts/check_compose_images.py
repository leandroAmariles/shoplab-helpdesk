#!/usr/bin/env python3
"""Compare the ShopLab image versions of Docker Compose with the ones shoplab-infra declares for dev (LAB-157).

Exit codes: 0 they match, 1 they differ, 2 nothing could be compared (a file is missing or unreadable).
"""

import argparse
import pathlib
import re
import sys

MATCH, DRIFT, UNREADABLE = 0, 1, 2

IMAGE = re.compile(r"ghcr\.io/leandroamariles/(?P<name>[a-z0-9-]+):(?P<tag>[A-Za-z0-9._-]+)")
KUSTOMIZE_IMAGE = re.compile(r"^\s*-\s*name:\s*['\"]?ghcr\.io/leandroamariles/(?P<name>[a-z0-9-]+)['\"]?\s*$")
KUSTOMIZE_TAG = re.compile(r"^\s*newTag:\s*['\"]?(?P<tag>[A-Za-z0-9._-]+)['\"]?\s*$")

# Files that decide what Compose runs: the default of each variable, and the value that copying .env.example sets.
COMPOSE_FILES = ("infra/docker-compose.yml", "infra/.env.example")
DEV_OVERLAYS = ("apps/*/overlays/dev/kustomization.yaml", "k8s/overlays/dev/kustomization.yaml")

# Images that Compose runs and dev does not deploy, with the reason. Anything else missing from dev is an error.
NOT_DEPLOYED_IN_DEV: dict[str, str] = {}


class Unreadable(Exception):
    """The comparison cannot be made, which must never look like a match."""


def read(path: pathlib.Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise Unreadable(f"no se puede leer {path}: {error}") from error


def compose_images(root: pathlib.Path) -> list[tuple[str, str, str]]:
    """Return (file, image name, tag) for every ShopLab image that is not commented out."""
    found = []
    for relative in COMPOSE_FILES:
        for line in read(root / relative).splitlines():
            if line.lstrip().startswith("#"):
                continue
            found.extend((relative, match["name"], match["tag"]) for match in IMAGE.finditer(line))
    if not found:
        raise Unreadable(f"no hay imágenes de ShopLab en {', '.join(COMPOSE_FILES)}")
    return found


def dev_images(infra: pathlib.Path) -> dict[str, str]:
    """Return the tag each image has in the dev overlays of shoplab-infra."""
    declared: dict[str, str] = {}
    for overlay in sorted(path for pattern in DEV_OVERLAYS for path in infra.glob(pattern)):
        name = None
        for line in read(overlay).splitlines():
            if line.lstrip().startswith("-"):
                image = KUSTOMIZE_IMAGE.match(line)
                name = image["name"] if image else None
                continue
            tag = KUSTOMIZE_TAG.match(line)
            if name and tag and declared.setdefault(name, tag["tag"]) != tag["tag"]:
                raise Unreadable(f"dev declara dos versiones de {name}: {declared[name]} y {tag['tag']}")
    if not declared:
        raise Unreadable(f"no hay versiones declaradas para dev en {infra}")
    return declared


def differences(compose: list[tuple[str, str, str]], dev: dict[str, str]) -> list[str]:
    found = []
    for file, name, tag in compose:
        if name in NOT_DEPLOYED_IN_DEV:
            continue
        if name not in dev:
            found.append(f"{name}: {file} usa {tag}, pero dev no declara ninguna versión")
        elif tag != dev[name]:
            found.append(f"{name}: {file} usa {tag}, dev declara {dev[name]}")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1])
    parser.add_argument("--infra", type=pathlib.Path, help="checkout de shoplab-infra (por defecto, el hermano)")
    args = parser.parse_args(argv)
    infra = args.infra or args.root.parent / "shoplab-infra"

    try:
        compose = compose_images(args.root)
        dev = dev_images(infra)
    except Unreadable as error:
        print(f"No se pudo comparar: {error}", file=sys.stderr)
        return UNREADABLE

    for name, reason in NOT_DEPLOYED_IN_DEV.items():
        print(f"Omitida {name}: {reason}")
    found = differences(compose, dev)
    if found:
        print("Compose no usa las versiones de dev:", *found, sep="\n  ", file=sys.stderr)
        return DRIFT
    print(f"Compose usa las versiones de dev en {len({name for _, name, _ in compose})} imágenes.")
    return MATCH


if __name__ == "__main__":
    sys.exit(main())
