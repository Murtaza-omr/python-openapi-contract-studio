#!/usr/bin/env python3
"""Python OpenAPI Contract Studio — CLI by Programmer Mortada / المبرمج مرتضى.

Real analysis of an OpenAPI 3.x / Swagger 2.0 JSON document:
  * validation rules (operationId, docs, path params, responses, security,
    broken local $ref, schema shape; $ref parameters/requestBodies resolved)
  * a transparent health score (every deduction is listed)
  * breaking-change diff between two specs
  * generation of a real Python `requests` client (injection-safe: every
    spec string is emitted via repr, names are keyword/digit/dup-safe)

Usage:
  python3 openapi_studio.py analyze spec.json [--json] [--min-score 80]
  python3 openapi_studio.py diff old.json new.json [--json]
  python3 openapi_studio.py client spec.json -o client.py

Exit codes: 0 ok, 1 score below --min-score or breaking changes found,
2 unreadable / not an OpenAPI JSON document / unwritable output.
"""
from __future__ import annotations

import argparse
import json
import keyword
import re
import sys
from pathlib import Path

METHODS = ("get", "post", "put", "patch", "delete", "head", "options", "trace")
MUTATING = {"post", "put", "patch", "delete"}
PY_TYPES = {"integer": "int", "number": "float", "boolean": "bool",
            "string": "str", "array": "list", "object": "dict", "file": "bytes"}


def as_dict(v) -> dict:
    return v if isinstance(v, dict) else {}


def as_list(v) -> list:
    return v if isinstance(v, list) else []


def load_spec(path: str) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read JSON spec {path}: {exc}", file=sys.stderr)
        raise SystemExit(2)
    if not isinstance(data, dict) or not (data.get("openapi") or data.get("swagger")):
        print("error: not an OpenAPI/Swagger document (missing openapi/swagger key). "
              "YAML is not parsed here; convert to JSON first.", file=sys.stderr)
        raise SystemExit(2)
    return data


def resolve_ref(spec: dict, ref) -> object:
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return None
    node: object = spec
    for raw in ref[2:].split("/"):
        part = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        else:
            return None
    return node


def deref(spec: dict, node):
    """Resolve a local $ref object (parameters, requestBodies, responses)."""
    seen = 0
    while isinstance(node, dict) and isinstance(node.get("$ref"), str) and seen < 10:
        target = resolve_ref(spec, node["$ref"])
        if not isinstance(target, dict):
            return node
        merged = {**target, **{k: v for k, v in node.items() if k != "$ref"}}
        node, seen = merged, seen + 1
    return node


def operations(spec: dict) -> list[dict]:
    ops = []
    for path, raw_item in sorted(as_dict(spec.get("paths")).items()):
        item = deref(spec, raw_item)
        if not isinstance(item, dict):
            continue
        shared_raw = item.get("parameters")
        shared = as_list(shared_raw)
        for method in METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            params = []
            for p in shared + as_list(op.get("parameters")):
                p = deref(spec, p)
                if isinstance(p, dict) and p.get("name") is not None:
                    params.append(p)
            # operation parameter overrides shared one with same name+in
            dedup: dict[tuple, dict] = {}
            for p in params:
                dedup[(str(p.get("name")), str(p.get("in")))] = p
            ops.append({"method": method.upper(), "path": str(path), "op": op,
                        "parameters": list(dedup.values()),
                        "params_not_list": shared_raw is not None and not isinstance(shared_raw, list)
                        or (op.get("parameters") is not None
                            and not isinstance(op.get("parameters"), list))})
    return ops


def collect_refs(spec: dict) -> list[str]:
    out, stack = [], [spec]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "$ref" and isinstance(value, str):
                    out.append(value)
                else:
                    stack.append(value)
        elif isinstance(node, list):
            stack.extend(node)
    return out


def schemas_of(spec: dict) -> dict:
    comp = as_dict(spec.get("components")).get("schemas")
    if isinstance(comp, dict) and comp:
        return comp
    defs = spec.get("definitions")
    if isinstance(defs, dict):
        return defs
    return comp if isinstance(comp, dict) else {}


def security_schemes(spec: dict) -> dict:
    comp = as_dict(spec.get("components")).get("securitySchemes")
    if isinstance(comp, dict) and comp:
        return comp
    defs = spec.get("securityDefinitions")
    return defs if isinstance(defs, dict) else {}


def security_state(spec: dict, op: dict) -> tuple[bool, list[str]]:
    """(really secured, undefined scheme names). {} = optional, not secured."""
    sec = op.get("security", spec.get("security"))
    if not isinstance(sec, list) or not sec:
        return False, []
    defined = security_schemes(spec)
    secured, undefined = False, []
    for entry in sec:
        if not isinstance(entry, dict) or not entry:
            continue  # optional security
        for name in entry:
            if name in defined:
                secured = True
            elif name not in undefined:
                undefined.append(str(name))
    return secured, undefined


def analyze(spec: dict) -> dict:
    ops = operations(spec)
    issues: list[dict] = []

    def issue(sev: str, where: str, msg: str) -> None:
        issues.append({"severity": sev, "where": where, "message": msg})

    info = as_dict(spec.get("info"))
    if not info.get("title"):
        issue("error", "info", "info.title is missing")
    if not info.get("version"):
        issue("error", "info", "info.version is missing")
    if not info.get("description"):
        issue("warning", "info", "info.description is missing")
    if not (as_list(spec.get("servers")) or spec.get("host")):
        issue("warning", "servers", "no servers/host declared")
    if not ops:
        issue("error", "paths", "no operations found under paths (health capped at 40)")

    seen_ids: dict[str, str] = {}
    documented = secured_n = with_errors = 0
    for entry in ops:
        method, path, op = entry["method"], entry["path"], entry["op"]
        where = f"{method} {path}"
        if entry["params_not_list"]:
            issue("warning", where, "parameters is not a list (ignored)")
        op_id = op.get("operationId")
        if not op_id:
            issue("warning", where, "missing operationId (code generators will invent a name)")
        elif str(op_id) in seen_ids:
            issue("error", where, f"duplicate operationId '{op_id}' (also on {seen_ids[str(op_id)]})")
        else:
            seen_ids[str(op_id)] = where
        if op.get("summary") or op.get("description"):
            documented += 1
        else:
            issue("warning", where, "missing summary/description")
        if not as_list(op.get("tags")):
            issue("info", where, "no tags (docs grouping will be flat)")
        if op.get("deprecated"):
            issue("info", where, "operation is marked deprecated")

        in_path = set(re.findall(r"\{([^}/]+)\}", path))
        declared = {str(p.get("name")) for p in entry["parameters"] if p.get("in") == "path"}
        for name in sorted(in_path - declared):
            issue("error", where, f"path parameter '{{{name}}}' is not declared")
        for name in sorted(declared - in_path):
            issue("error", where, f"declared path parameter '{name}' is not in the path")

        responses = as_dict(op.get("responses"))
        codes = [str(c) for c in responses]
        if not any(c.startswith("2") or c == "default" for c in codes):
            issue("error", where, "no 2xx/default success response declared")
        if any(c.startswith(("4", "5")) for c in codes):
            with_errors += 1
        else:
            issue("warning", where, "no 4xx/5xx error response declared")

        secured, undefined = security_state(spec, op)
        for name in undefined:
            issue("warning", where, f"security scheme '{name}' is not defined")
        if secured:
            secured_n += 1
        elif method.lower() in MUTATING:
            issue("warning", where, "mutating operation has no security requirement")

        if "requestBody" in op:
            body = deref(spec, op.get("requestBody"))
            if not isinstance(body, dict) or not as_dict(body.get("content")):
                issue("warning", where, "requestBody has no content/schema")

    refs = collect_refs(spec)
    for ref in sorted({r for r in refs if r.startswith("#/")
                       and resolve_ref(spec, r) is None}):
        issue("error", ref, "broken local $ref (target does not exist)")
    for ref in sorted({r for r in refs if not r.startswith("#/")}):
        issue("info", ref, "external $ref is not verified locally")

    schemas = schemas_of(spec)
    for name, schema in sorted(schemas.items()):
        if isinstance(schema, dict) and not any(
                k in schema for k in ("type", "properties", "$ref", "allOf", "anyOf",
                                      "oneOf", "enum", "items")):
            issue("warning", f"schema {name}", "schema declares no type/properties/composition")

    weights = {"error": 6, "warning": 2, "info": 0.5}
    score = max(0.0, 100.0 - sum(weights[i["severity"]] for i in issues))
    if not ops:
        score = min(score, 40.0)
    n = max(len(ops), 1)
    return {
        "title": info.get("title"), "version": info.get("version"),
        "openapi": spec.get("openapi") or spec.get("swagger"),
        "paths": len(as_dict(spec.get("paths"))), "operations": len(ops),
        "schemas": len(schemas),
        "documented_pct": round(100 * documented / n, 1),
        "secured_pct": round(100 * secured_n / n, 1),
        "error_responses_pct": round(100 * with_errors / n, 1),
        "health_score": round(score, 1),
        "issues": issues,
    }


def _op_key(entry: dict) -> str:
    return f"{entry['method']} {entry['path']}"


def _param_type(p: dict):
    schema = as_dict(p.get("schema"))
    return schema.get("type") or p.get("type") or (
        str(schema.get("$ref")).rsplit("/", 1)[-1] if schema.get("$ref") else None)


def _body_required(spec: dict, entry: dict) -> bool:
    body = deref(spec, entry["op"].get("requestBody"))
    if isinstance(body, dict) and body.get("required"):
        return True
    return any(p.get("in") == "body" and p.get("required") for p in entry["parameters"])


def diff(old: dict, new: dict) -> dict:
    old_ops = {_op_key(e): e for e in operations(old)}
    new_ops = {_op_key(e): e for e in operations(new)}
    breaking: list[str] = []
    non_breaking: list[str] = []

    def add(lst: list[str], msg: str) -> None:
        if msg not in lst:
            lst.append(msg)

    for key in sorted(old_ops.keys() - new_ops.keys()):
        add(breaking, f"removed operation {key}")
    for key in sorted(new_ops.keys() - old_ops.keys()):
        add(non_breaking, f"added operation {key}")
    old_base, new_base = base_url(old), base_url(new)
    if old_base != new_base:
        add(breaking, f"server base URL changed {old_base} -> {new_base}")
    for key in sorted(old_ops.keys() & new_ops.keys()):
        o, n = old_ops[key], new_ops[key]
        old_p = {(str(p.get("name")), str(p.get("in"))): p for p in o["parameters"]}
        new_p = {(str(p.get("name")), str(p.get("in"))): p for p in n["parameters"]}
        old_by_name = {str(p.get("name")): p for p in o["parameters"]}
        for (name, loc), p in sorted(new_p.items()):
            if (name, loc) not in old_p:
                if name in old_by_name:
                    add(breaking, f"{key}: parameter '{name}' moved "
                                  f"{old_by_name[name].get('in')} -> {loc}")
                elif p.get("required") or loc == "path":
                    add(breaking, f"{key}: new required parameter '{name}' ({loc})")
                else:
                    add(non_breaking, f"{key}: optional parameter '{name}' added")
            else:
                old_param = old_p[(name, loc)]
                if p.get("required") and not old_param.get("required"):
                    add(breaking, f"{key}: parameter '{name}' became required")
                if old_param.get("required") and not p.get("required"):
                    add(non_breaking, f"{key}: parameter '{name}' is no longer required")
                if _param_type(old_param) != _param_type(p):
                    add(breaking, f"{key}: parameter '{name}' type "
                                  f"{_param_type(old_param)} -> {_param_type(p)}")
        for (name, loc) in sorted(old_p.keys() - new_p.keys()):
            if not any(nm == name for nm, _ in new_p):
                add(breaking, f"{key}: parameter '{name}' ({loc}) removed")
        if _body_required(new, n) and not _body_required(old, o):
            add(breaking, f"{key}: request body became required")
        old_resp = set(as_dict(o["op"].get("responses")).keys())
        new_resp = set(as_dict(n["op"].get("responses")).keys())
        for code in sorted(old_resp - new_resp):
            add(breaking, f"{key}: response {code} removed")
        for code in sorted(new_resp - old_resp):
            add(non_breaking, f"{key}: response {code} added")
    old_schemas, new_schemas = schemas_of(old), schemas_of(new)
    for name in sorted(old_schemas.keys() - new_schemas.keys()):
        add(breaking, f"removed schema {name}")
    for name in sorted(new_schemas.keys() - old_schemas.keys()):
        add(non_breaking, f"added schema {name}")
    for name in sorted(old_schemas.keys() & new_schemas.keys()):
        o_s, n_s = as_dict(old_schemas[name]), as_dict(new_schemas[name])
        old_props, new_props = as_dict(o_s.get("properties")), as_dict(n_s.get("properties"))
        old_req = set(as_list(o_s.get("required")))
        new_req = set(as_list(n_s.get("required")))
        for prop in sorted(old_props.keys() - new_props.keys()):
            add(breaking, f"schema {name}: property '{prop}' removed")
        for prop in sorted(new_props.keys() - old_props.keys()):
            if prop in new_req:
                add(breaking, f"schema {name}: new required property '{prop}'")
            else:
                add(non_breaking, f"schema {name}: property '{prop}' added")
        for prop in sorted(old_props.keys() & new_props.keys()):
            o_t, n_t = as_dict(old_props[prop]).get("type"), as_dict(new_props[prop]).get("type")
            if o_t != n_t:
                add(breaking, f"schema {name}: property '{prop}' type {o_t} -> {n_t}")
            if prop in new_req and prop not in old_req:
                add(breaking, f"schema {name}: property '{prop}' became required")
            o_e, n_e = as_list(as_dict(old_props[prop]).get("enum")), \
                as_list(as_dict(new_props[prop]).get("enum"))
            for val in o_e:
                if val not in n_e:
                    add(breaking, f"schema {name}: property '{prop}' enum value {val!r} removed")
    return {"breaking": breaking, "non_breaking": non_breaking}


def base_url(spec: dict) -> str:
    servers = as_list(spec.get("servers"))
    if servers and isinstance(servers[0], dict) and servers[0].get("url"):
        return str(servers[0]["url"])
    if spec.get("host"):
        scheme = (as_list(spec.get("schemes")) or ["https"])[0]
        return f"{scheme}://{spec['host']}{spec.get('basePath') or ''}"
    return "https://api.example.com"


def safe_name(raw) -> str:
    name = re.sub(r"[^0-9a-zA-Z_]", "_", str(raw))
    if not name:
        name = "param"
    if name[0].isdigit():
        name = "_" + name
    if keyword.iskeyword(name):
        name += "_"
    return name


def _func_name(entry: dict) -> str:
    op_id = entry["op"].get("operationId")
    if op_id:
        name = re.sub(r"[^0-9a-zA-Z_]", "_", str(op_id))
        name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower().strip("_")
        if name:
            return safe_name(name)
    slug = re.sub(r"[^0-9a-zA-Z]+", "_", entry["path"]).strip("_").lower()
    return safe_name(f"{entry['method'].lower()}_{slug}" if slug else entry["method"].lower())


def _one_line(text) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def generate_client(spec: dict) -> str:
    info = as_dict(spec.get("info"))
    schemes = security_schemes(spec)
    api_key_header = None
    for scheme in schemes.values():
        if isinstance(scheme, dict) and scheme.get("type") == "apiKey" \
                and scheme.get("in") == "header" and scheme.get("name"):
            api_key_header = str(scheme["name"])
            break
    lines = [
        f"# Generated client for {_one_line(info.get('title') or 'API')} "
        f"{_one_line(info.get('version') or '')}",
        "# Generated by Python OpenAPI Contract Studio — Programmer Mortada.",
        "# Token is read from the API_TOKEN environment variable; never hard-code it.",
        "from __future__ import annotations",
        "",
        "import os",
        "",
        "import requests",
        "",
        f"BASE_URL = os.environ.get('API_BASE_URL', {base_url(spec)!r})",
        "",
        "",
        "def _headers(extra=None) -> dict:",
        "    token = os.environ.get('API_TOKEN', '')",
    ]
    if api_key_header:
        lines.append(f"    headers = {{{api_key_header!r}: token}} if token else {{}}")
    else:
        lines.append("    headers = {'Authorization': f'Bearer {token}'} if token else {}")
    lines += ["    if extra:", "        headers.update(extra)", "    return headers"]
    used: set[str] = {"requests", "os", "_headers", "BASE_URL"}
    for entry in operations(spec):
        name = _func_name(entry)
        base_name, suffix = name, 2
        while name in used:
            name, suffix = f"{base_name}_{suffix}", suffix + 1
        used.add(name)
        params = entry["parameters"]
        path_params = [p for p in params if p.get("in") == "path"]
        query_params = [p for p in params if p.get("in") == "query"]
        header_params = [p for p in params if p.get("in") == "header"]
        cookie_params = [p for p in params if p.get("in") == "cookie"]
        form_params = [p for p in params if p.get("in") == "formData"]
        has_body = bool(entry["op"].get("requestBody")) or \
            any(p.get("in") == "body" for p in params)

        arg_specs: list[tuple[str, str, bool]] = []  # (original, type, required)
        declared_path = {str(p.get("name")) for p in path_params}
        for var in re.findall(r"\{([^}/]+)\}", entry["path"]):
            if var not in declared_path:
                arg_specs.append((var, "str", True))
        for group in (path_params, query_params, header_params, cookie_params, form_params):
            for p in group:
                py_type = PY_TYPES.get(str(_param_type(p)), "str")
                arg_specs.append((str(p.get("name")), py_type,
                                  bool(p.get("required") or p.get("in") == "path")))
        # dedupe sanitized names
        name_map: dict[str, str] = {}
        taken: set[str] = set()
        for original, _t, _r in arg_specs:
            candidate = safe_name(original)
            base_c, k = candidate, 2
            while candidate in taken:
                candidate, k = f"{base_c}_{k}", k + 1
            taken.add(candidate)
            name_map.setdefault(original, candidate)
        body_name = "body"
        if has_body:
            k = 2
            while body_name in taken:
                body_name, k = f"body_{k}", k + 1
            taken.add(body_name)
        required = [f"{name_map[o]}: {t}" for o, t, r in arg_specs if r]
        optional = [f"{name_map[o]}: {t} | None = None" for o, t, r in arg_specs if not r]
        if has_body:
            optional.append(f"{body_name}: dict | None = None")
        summary = _one_line(entry["op"].get("summary")
                            or f"{entry['method']} {entry['path']}")
        lines += ["", "", f"def {name}({', '.join(required + optional)}) -> requests.Response:",
                  f"    {summary!r}"]
        # URL built from repr segments — never an f-string over raw spec text
        segments = re.split(r"(\{[^}/]+\})", entry["path"])
        parts = []
        for seg in segments:
            m = re.fullmatch(r"\{([^}/]+)\}", seg)
            if m:
                var = name_map.get(m.group(1), safe_name(m.group(1)))
                parts.append(f"str({var})")
            elif seg:
                parts.append(repr(seg))
        lines.append("    url = BASE_URL.rstrip('/') + " + (" + ".join(parts) or "''"))
        if query_params:
            pairs = ", ".join(f"{str(p.get('name'))!r}: {name_map[str(p.get('name'))]}"
                              for p in query_params)
            lines.append(f"    params = {{k: v for k, v in {{{pairs}}}.items() if v is not None}}")
        else:
            lines.append("    params = None")
        if header_params:
            pairs = ", ".join(f"{str(p.get('name'))!r}: {name_map[str(p.get('name'))]}"
                              for p in header_params)
            lines.append(f"    extra_headers = {{k: str(v) for k, v in {{{pairs}}}.items() "
                         "if v is not None}")
        else:
            lines.append("    extra_headers = None")
        call = (f"    return requests.request({entry['method']!r}, url, "
                "params=params, headers=_headers(extra_headers)")
        if cookie_params:
            pairs = ", ".join(f"{str(p.get('name'))!r}: {name_map[str(p.get('name'))]}"
                              for p in cookie_params)
            call += f", cookies={{k: str(v) for k, v in {{{pairs}}}.items() if v is not None}}"
        if has_body:
            call += f", json={body_name}"
        data_params = [p for p in form_params if _param_type(p) != "file"]
        file_params = [p for p in form_params if _param_type(p) == "file"]
        if data_params:
            pairs = ", ".join(f"{str(p.get('name'))!r}: {name_map[str(p.get('name'))]}"
                              for p in data_params)
            call += f", data={{k: v for k, v in {{{pairs}}}.items() if v is not None}}"
        if file_params:
            pairs = ", ".join(f"{str(p.get('name'))!r}: {name_map[str(p.get('name'))]}"
                              for p in file_params)
            call += f", files={{k: v for k, v in {{{pairs}}}.items() if v is not None}}"
        lines.append(call + ", timeout=30)")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p_analyze = sub.add_parser("analyze")
    p_analyze.add_argument("spec")
    p_analyze.add_argument("--json", action="store_true")
    p_analyze.add_argument("--min-score", type=float, default=None)
    p_diff = sub.add_parser("diff")
    p_diff.add_argument("old")
    p_diff.add_argument("new")
    p_diff.add_argument("--json", action="store_true")
    p_client = sub.add_parser("client")
    p_client.add_argument("spec")
    p_client.add_argument("-o", "--output", default="-")
    args = parser.parse_args(argv)

    if args.command == "analyze":
        report = analyze(load_spec(args.spec))
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(f"{report['title']} {report['version']} (OpenAPI {report['openapi']})")
            print(f"paths={report['paths']} operations={report['operations']} "
                  f"schemas={report['schemas']} health={report['health_score']}/100")
            print(f"documented={report['documented_pct']}% secured={report['secured_pct']}% "
                  f"error-responses={report['error_responses_pct']}%")
            for item in report["issues"]:
                print(f"[{item['severity']}] {item['where']}: {item['message']}")
        if args.min_score is not None and report["health_score"] < args.min_score:
            return 1
        return 0
    if args.command == "diff":
        result = diff(load_spec(args.old), load_spec(args.new))
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            for line in result["breaking"]:
                print(f"BREAKING: {line}")
            for line in result["non_breaking"]:
                print(f"ok: {line}")
            if not result["breaking"] and not result["non_breaking"]:
                print("no operation/schema changes detected")
        return 1 if result["breaking"] else 0
    code = generate_client(load_spec(args.spec))
    if args.output == "-":
        print(code, end="")
    else:
        try:
            Path(args.output).write_text(code, encoding="utf-8")
        except OSError as exc:
            print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
            return 2
        print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
