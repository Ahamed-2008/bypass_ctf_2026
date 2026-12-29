"""Shared engine for the chained challenges (Boston, Obsidian, Winter, WLF).

These files all chain the same families of puzzles: each layer holds one or more records, and
the answers, joined by LF, key the next layer. A record's solver is looked up by name:

  1. shared-chain-solver/solvers/<name>.py   written for these four challenges
  2. cordyceps-census/solvers/<name>.py      reused as is
  3. obsidian-lattice/lib1.py - lib3.py      registry S
  4. salt-lake-cipher/stage2_folios/sv*.py   registry SV

The first two kinds read their files with load() / raw() and hand back the answer with save(), exactly as
in cordyceps-census.
"""
import base64, contextlib, hashlib, importlib, io, itertools, json, os, re, sys, tempfile, time, traceback, types, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
CENSUS = os.path.join(HERE, "..", "cordyceps-census")
sys.path[:0] = [HERE, CENSUS]
import lib

try:
    import ortools
except ImportError:
    import cp_sat_fallback
    cp_sat_fallback.install()


def keystream_open(domain, n, prev, ct):
    """zlib(ct XOR SHAKE256(domain || u32be(n) || prev))"""
    ks = hashlib.shake_256(domain + n.to_bytes(4, "big") + prev.encode()).digest(len(ct))
    return zlib.decompress(bytes(a ^ b for a, b in zip(ct, ks)))


def call_obsidian(name, files):
    """these solvers read their files from a directory"""
    with tempfile.TemporaryDirectory() as tmp:
        for f in files:
            with open(os.path.join(tmp, os.path.basename(f["name"])), "wb") as out:
                out.write(json.dumps(f["json"]).encode() if "json" in f else
                          base64.b64decode(f["base64"]) if "base64" in f else f["text"].encode())
        return _registries[0][0][name](tmp)


def call_salt(name, files):
    return _registries[1][0][name]({"record": name, "observations": files})


_registries = None


def registries():
    """[(solvers by record name, how to call them)]"""
    global _registries
    if _registries is None:
        obsidian = os.path.join(HERE, "..", "obsidian-lattice")
        folios = os.path.join(HERE, "..", "salt-lake-cipher", "stage2_folios")
        sys.path += [obsidian, folios]
        S = importlib.import_module("lib3").S
        # sv.py starts with "from ar import *"; ar.py opens challenge data, so offer its helpers only
        ar = types.ModuleType("ar")
        ar.__dict__.update(os=os, sys=sys)
        exec(open(os.path.join(folios, "lib.py")).read(), ar.__dict__)
        sys.modules["ar"] = ar
        _registries = (S, call_obsidian), (importlib.import_module("sv3").SV, call_salt)
    return _registries


def published_hash(v):
    """the answer_sha256 a record ships with, if any"""
    if isinstance(v, dict):
        for k, x in v.items():
            if k == "answer_sha256":
                return x
            if isinstance(x, (dict, list)):
                h = published_hash(x)
                if h:
                    return h
    elif isinstance(v, list) and len(v) < 200:
        for x in v:
            h = published_hash(x)
            if h:
                return h


def attempts(name):
    """every solver that knows this record, best first"""
    f = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") + ".py"
    out = []
    for d in (os.path.join(HERE, "solvers"), os.path.join(CENSUS, "solvers")):
        path = os.path.join(d, f)
        if os.path.exists(path):
            out.append(lambda files, path=path: exec(compile(open(path).read(), path, "exec"),
                                                     {"__name__": "solver", "__file__": path}))
    for registry in registries():
        if name in registry[0]:
            out.append(lambda files, registry=registry: lib.save(registry[1](name, files)))
    return out


def solve_record(name, files):
    """-> (list of candidate answers, best first; whether a published hash confirmed them)"""
    tries, want, errors = attempts(name), published_hash(files), []
    if not tries:
        raise RuntimeError(f"no solver for {name!r}")
    for attempt in tries:
        lib.FILES[:] = json.loads(json.dumps(files))
        lib.ANSWER.clear()
        log = io.StringIO()
        try:
            with contextlib.redirect_stdout(log):
                attempt(files)
            found = [a.decode() if isinstance(a, bytes) else a for a in lib.ANSWER[::-1]]
            if want:
                found = [a for a in found if hashlib.sha256(a.encode()).hexdigest() == want]
            if found:
                return list(dict.fromkeys(found)), bool(want)
            errors.append("no answer, or none matching the published SHA-256\n" + log.getvalue()[-800:])
        except (Exception, SystemExit):
            errors.append(log.getvalue()[-800:] + "\n" + traceback.format_exc()[-900:])
    raise RuntimeError(f"{name} failed\n" + "\n---\n".join(errors))


def run(count, dispatch, open_layer, records, dump=None):
    """open_layer(n, prev) -> bytes; records(bytes) -> [(name, specification, files)]

    With a dump directory, decrypted records are kept there and a rerun resumes from answers.json.
    """
    book, plain = {}, open_layer(1, dispatch)
    if dump:
        os.makedirs(dump, exist_ok=True)
        if os.path.exists(f"{dump}/answers.json"):
            book = json.load(open(f"{dump}/answers.json"))
    for n in range(1, count):
        options, failed = [], False
        for i, (name, spec, files) in enumerate(records(plain)):
            if dump:
                with open(f"{dump}/{n:02}_{i}.json", "w") as f:
                    json.dump({"name": name, "specification": spec, "files": files}, f)
            t, key = time.time(), f"{n}.{i+1}"
            try:
                if key not in book:
                    book[key], checked = solve_record(name, files)
                    print(f"[ok] {key} {name} ({time.time()-t:.1f}s{', sha256 ok' if checked else ''})", flush=True)
                options.append(book[key])
            except RuntimeError as e:
                failed = True
                print(f"[FAILED] {key} {e}", flush=True)
        if dump:
            json.dump(book, open(f"{dump}/answers.json", "w"), indent=1)
        if failed:
            sys.exit(1)
        for combo in itertools.product(*options):      # nearly always a single combination
            try:
                plain = open_layer(n + 1, "\n".join(combo))
                break
            except zlib.error:
                continue
        else:
            sys.exit(f"layer {n+1} did not open: an answer in layer {n} is wrong")
    print("FLAG:", plain.decode())


def as_files(observations):
    """normalise a record's observations to [{name, json|base64|text}]"""
    if isinstance(observations, list) and observations and all(isinstance(o, dict) and "name" in o for o in observations):
        return observations
    return [{"name": "observations.json", "json": observations}]
