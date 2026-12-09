"""Shared app selection for CI preparation and functional QA startup."""

from fnmatch import fnmatchcase


def affected_apps(config, paths):
    return {
        name
        for name, app in config["apps"].items()
        if any(fnmatchcase(path, pattern) for path in paths for pattern in app["path_patterns"])
    }
