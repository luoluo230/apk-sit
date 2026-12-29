"""Load service modules on demand so importing a factory does not initialize Jenkins."""
from importlib import import_module

__all__ = ["jenkins", "jenkins_manager", "startup", "security"]


def __getattr__(name):
    if name not in __all__:
        raise AttributeError(name)
    module = import_module(f"{__name__}.{name}")
    globals()[name] = module
    return module
