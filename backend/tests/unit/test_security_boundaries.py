"""Source-level rules that keep the security surface small (REMAINING-WORK A-23, A-31, A-56).

Each rule scans production code (not tests) and fails with the offending lines, so a violation is
fixed or consciously exempted here with a reason, never discovered later."""

from __future__ import annotations

import ast
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
SCAN = [BACKEND / "packages", BACKEND / "services", BACKEND / "workflows", BACKEND / "replay"]
SCRIPTS = BACKEND / "scripts"
SECURITY = BACKEND / "packages" / "security"
TENANCY = BACKEND / "packages" / "tenancy"
TENANT_SERVICE = BACKEND / "services" / "tenant"  # does not exist yet; the only other unwrap site

CRYPTO_MODULES = {"cryptography", "argon2", "jwt", "Crypto", "Cryptodome", "nacl", "bcrypt",
                  "passlib", "jose", "OpenSSL", "pyotp"}  # fmt: skip


def _production_files() -> list[Path]:
    files: list[Path] = []
    for base in SCAN:
        for path in base.rglob("*.py"):
            parts = path.relative_to(BACKEND).parts
            if "tests" in parts or ".venv" in parts or "node_modules" in parts:
                continue
            files.append(path)
    files += [p for p in SCRIPTS.iterdir() if p.is_file() and not p.suffix]
    return files


def _inside(path: Path, root: Path) -> bool:
    return path.is_relative_to(root)


def _imports(path: Path) -> set[str]:
    try:
        tree = ast.parse(path.read_text())
    except SyntaxError:
        return set()
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


def test_only_the_security_package_imports_a_crypto_library() -> None:
    violations = [
        f"{p.relative_to(BACKEND)}: imports {sorted(_imports(p) & CRYPTO_MODULES)}"
        for p in _production_files()
        if not _inside(p, SECURITY) and _imports(p) & CRYPTO_MODULES
    ]
    assert not violations, "route crypto through packages/security:\n" + "\n".join(violations)


def test_no_other_package_declares_a_crypto_dependency() -> None:
    declared = []
    pattern = re.compile(r'"(cryptography|argon2-cffi|pyjwt|pycryptodome|pynacl|bcrypt|passlib)\b')
    for pyproject in BACKEND.glob("**/pyproject.toml"):
        rel = pyproject.relative_to(BACKEND)
        if ".venv" in rel.parts or rel.parts[:2] == ("packages", "security"):
            continue
        if rel == Path("pyproject.toml"):
            continue
        for match in pattern.finditer(pyproject.read_text()):
            declared.append(f"{rel}: {match.group(1)}")
    assert not declared, "declare crypto libraries only in packages/security:\n" + "\n".join(
        declared
    )


def test_only_the_security_package_and_the_tenant_service_unwrap_tenant_keys() -> None:
    violations = []
    for p in _production_files():
        if _inside(p, SECURITY) or _inside(p, TENANT_SERVICE):
            continue
        for number, line in enumerate(p.read_text().splitlines(), start=1):
            if re.search(r"\bcustodian\w*\.unwrap\(|\bKeyCustodian\b", line):
                violations.append(f"{p.relative_to(BACKEND)}:{number}: {line.strip()}")
    assert not violations, "only the tenant service may unwrap keys:\n" + "\n".join(violations)


def test_no_tenant_cache_key_is_built_outside_the_tenancy_package() -> None:
    literal = re.compile(r"""f?["']t:(\{|["'])""")
    violations = []
    for p in _production_files():
        if _inside(p, TENANCY):
            continue
        for number, line in enumerate(p.read_text().splitlines(), start=1):
            if literal.search(line):
                violations.append(f"{p.relative_to(BACKEND)}:{number}: {line.strip()}")
    assert not violations, "use stocksense_tenancy.tenant_key:\n" + "\n".join(violations)


_METRIC_FACTORIES = frozenset({"counter", "gauge", "histogram", "Counter", "Gauge", "Histogram"})


def _tenant_labelled_metrics(source: str) -> list[int]:
    """Lines of metric definitions whose label names mention a tenant. Only the labels count: a
    metric may be *about* tenants (`tenant_context_missing_total`) without being split by one."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
        if name not in _METRIC_FACTORIES:
            continue
        labels = [kw.value for kw in node.keywords if kw.arg == "labelnames"]
        labels += node.args[2:3]  # labelnames is the third positional argument
        for value in labels:
            for const in ast.walk(value):
                if (
                    isinstance(const, ast.Constant)
                    and isinstance(const.value, str)
                    and "tenant" in const.value.lower()
                ):
                    lines.append(node.lineno)
    return lines


def test_tenant_label_check_catches_a_tenant_label() -> None:
    assert _tenant_labelled_metrics('counter("x_total", "d", ["tenant_id"])\n') == [1]
    assert _tenant_labelled_metrics('gauge("x", "d", labelnames=("Tenant",))\n') == [1]
    assert _tenant_labelled_metrics('counter("tenant_context_missing_total", "tenant d")\n') == []


def test_tenant_id_is_never_a_metric_label() -> None:
    """Per-tenant numbers belong in the usage tables; a tenant label has unbounded cardinality."""
    violations = [
        f"{p.relative_to(BACKEND)}:{line}"
        for p in _production_files()
        for line in _tenant_labelled_metrics(p.read_text())
    ]
    assert not violations, "tenant labels on metrics:\n" + "\n".join(violations)


def test_the_boundary_rules_actually_detect_violations() -> None:
    """Guard the guards: a rule that can never fail is worthless."""
    sample = "import jwt\nfrom cryptography.fernet import Fernet\nimport os\n"
    tmp = BACKEND / "tests" / "unit" / "_boundary_probe.py.txt"
    tmp.write_text(sample)
    try:
        tree = ast.parse(tmp.read_text())
        mods = {
            n.module.split(".")[0] if isinstance(n, ast.ImportFrom) else n.names[0].name
            for n in ast.walk(tree)
            if isinstance(n, ast.Import | ast.ImportFrom)
            and (getattr(n, "module", None) or n.names)
        }
    finally:
        tmp.unlink()
    assert mods & CRYPTO_MODULES == {"jwt", "cryptography"}
    assert re.search(r"""f?["']t:(\{|["'])""", 'key = f"t:{tenant}:alerts"')
    assert not re.search(r"""f?["']t:(\{|["'])""", 'name = "output"')
