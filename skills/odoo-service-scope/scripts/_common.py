"""Shared helpers: locate checkouts, load the scope map, find module folders. Stdlib only."""
import json
import os
import pathlib

HERE = pathlib.Path(__file__).resolve().parent


def roots():
    """Return (enterprise, odoo) checkout paths from $ODOO_ENTERPRISE / $ODOO_SRC, else common layouts."""
    candidates = [pathlib.Path(os.environ[k]) for k in ("ODOO_ENTERPRISE",) if os.environ.get(k)]
    candidates += [pathlib.Path.cwd() / "enterprise", pathlib.Path.home() / "Workspace/enterprise",
                   pathlib.Path.home() / "src/enterprise", pathlib.Path.home() / "enterprise"]
    ent = next((p for p in candidates if (p / "planning").is_dir() or (p / "helpdesk").is_dir()), None)
    ocands = [pathlib.Path(os.environ["ODOO_SRC"])] if os.environ.get("ODOO_SRC") else []
    if ent:
        ocands.append(ent.parent / "odoo")
    ocands += [pathlib.Path.home() / "Workspace/odoo", pathlib.Path.home() / "src/odoo"]
    odoo = next((p for p in ocands if (p / "addons").is_dir()), None)
    if not ent or not odoo:
        raise SystemExit("Set ODOO_ENTERPRISE and ODOO_SRC to your checkouts.")
    return ent, odoo


def scopes():
    data = json.loads((HERE / "scopes.json").read_text())
    data.pop("_note", None)
    return data


def modules_for(names):
    """Expand scope names or module names into a module list."""
    sc = scopes()
    out = []
    for n in names:
        out += sc.get(n, [n])
    return out


def module_dir(mod):
    ent, odoo = roots()
    for d in (ent / mod, odoo / "addons" / mod):
        if (d / "__manifest__.py").exists():
            return d
    return None
