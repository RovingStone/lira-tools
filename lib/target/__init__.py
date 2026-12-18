# lib/target/__init__.py

import importlib
from types import ModuleType


def import_target_modules(arch_target: str, *packages: str) -> ModuleType:
    """Load target registrations and return the first target's configuration."""
    modules = [
        importlib.import_module(f"{package}.target.{arch_target}")
        for package in packages or ("lib",)
    ]
    return modules[0]
