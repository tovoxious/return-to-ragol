import pytest

from ragol.config import load_config


@pytest.fixture(scope="session")
def cfg():
    try:
        return load_config()
    except FileNotFoundError:
        pytest.skip("local.json missing (copy local.example.json)")


def pytest_runtest_setup(item):
    if item.get_closest_marker("needs_iso"):
        c = item.funcargs.get("cfg") or _load_or_skip()
        if not c.iso.exists():
            pytest.skip(f"original ISO missing: {c.iso}")
    if item.get_closest_marker("needs_newserv"):
        c = item.funcargs.get("cfg") or _load_or_skip()
        if not c.newserv.exists():
            pytest.skip(f"newserv missing: {c.newserv}")


def _load_or_skip():
    try:
        return load_config()
    except FileNotFoundError:
        pytest.skip("local.json missing (copy local.example.json)")


@pytest.fixture(scope="session")
def real_dol_bytes(cfg):
    from ragol.iso import GcIso

    if not cfg.iso.exists():
        pytest.skip(f"original ISO missing: {cfg.iso}")
    return GcIso(cfg.iso).read("PsoV3.dol")


@pytest.fixture
def real_dol(real_dol_bytes):
    """A fresh parse of the game's PsoV3.dol for every test (tests mutate it)."""
    from ragol.dol import Dol

    return Dol.parse(real_dol_bytes)


@pytest.fixture
def emu_with_dol(real_dol):
    from ragol.emu import Emu

    e = Emu()
    e.load_dol(real_dol)
    return e


WORK_FILES = (["PsoV3.dol", "ItemPMT.prs", "itemrt.gsl", "itempt.gsl", "ItemRTT.prs"]
              + [f"Text{lang}.{ext}" for lang in ("Japanese", "English", "German", "French", "Spanish")
                 for ext in ("pr2", "pr3")])


@pytest.fixture(scope="session")
def ns(cfg):
    from ragol.newserv import Newserv

    if not cfg.newserv.exists():
        pytest.skip(f"newserv missing: {cfg.newserv}")
    return Newserv(cfg.newserv)


@pytest.fixture(scope="session")
def work(cfg):
    """build/work with the inputs we edit, extracted from the original ISO."""
    from ragol.iso import GcIso

    if not cfg.iso.exists():
        pytest.skip(f"original ISO missing: {cfg.iso}")
    folder = cfg.build / "work"
    folder.mkdir(parents=True, exist_ok=True)
    iso = GcIso(cfg.iso)
    for name in WORK_FILES:
        (folder / name).write_bytes(iso.read(name))
    return folder


@pytest.fixture(scope="session")
def decoded_pmt(ns, work):
    """The original ItemPMT as a dict (newserv JSON)."""
    from ragol.newserv import loads

    out = work / "pmt.decoded.json"
    ns.decode_pmt(work / "ItemPMT.prs", out)
    return loads(out.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def decoded_texts(ns, work):
    """Language file name (TextEnglish.pr2, ...) to its decoded JSON dict."""
    from ragol.newserv import loads

    texts = {}
    for lang in ("Japanese", "English", "German", "French", "Spanish"):
        out = work / f"Text{lang}.decoded.json"
        ns.decode_text(work / f"Text{lang}.pr2", out)
        texts[f"Text{lang}.pr2"] = loads(out.read_text(encoding="utf-8"))
    return texts


def _section_dol(real_dol_bytes):
    """The real DOL with our library and every hook in asm/hooks.toml applied."""
    from ragol import memmap
    from ragol.config import ROOT
    from ragol.dol import Dol
    from ragol.patcher import apply, apply_patches, build_section, load_hooks, load_patches, select_hooks

    dol = Dol.parse(real_dol_bytes)
    all_hooks = load_hooks(ROOT / "asm" / "hooks.toml")
    hooks = select_hooks(all_hooks, {h.group for h in all_hooks} - {"debugfill"})  # the debug fill replaces the import: not in the normal tests
    section, stubs = build_section((ROOT / "asm" / "lib.s").read_text(encoding="utf-8"), hooks, memmap.symbols())
    apply(dol, hooks, section, stubs)
    apply_patches(dol, load_patches(ROOT / "asm" / "hooks.toml"))
    return dol


@pytest.fixture
def emu(real_dol_bytes):
    """An emulator with the real game code plus our section (library and all hook stubs)."""
    from ragol.emu import Emu

    e = Emu()
    e.load_dol(_section_dol(real_dol_bytes))
    return e


@pytest.fixture(scope="session")
def base_1_2_3c7(cfg):
    """Release 1.2.3c7 (Wide image) decoded with newserv: {"pmt": ItemPMT, "texts": {"TextJapanese": ..., ...}, "dol": bytes}."""
    from ragol.iso import GcIso
    from ragol.newserv import Newserv, loads
    from ragol.release import ReleaseError, base_image

    try:
        path = base_image(cfg, "1.2.3c7", False)
    except ReleaseError as e:
        pytest.skip(str(e))
    if not cfg.newserv.exists():
        pytest.skip(f"newserv missing: {cfg.newserv}")
    ns, iso = Newserv(cfg.newserv), GcIso(path)
    folder = cfg.build / "work" / "base-1.2.3c7-tests"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ItemPMT.prs").write_bytes(iso.read("ItemPMT.prs"))
    ns.decode_pmt(folder / "ItemPMT.prs", folder / "pmt.json")
    texts = {}
    for lang in ("TextJapanese", "TextEnglish", "TextGerman", "TextFrench", "TextSpanish"):
        for ext in ("pr2", "pr3"):
            (folder / f"{lang}.{ext}").write_bytes(iso.read(f"{lang}.{ext}"))
        ns.decode_text(folder / f"{lang}.pr2", folder / f"{lang}.json")
        texts[lang] = loads((folder / f"{lang}.json").read_text(encoding="utf-8"))
    return {"pmt": loads((folder / "pmt.json").read_text(encoding="utf-8")), "texts": texts, "dol": iso.read("PsoV3.dol")}


