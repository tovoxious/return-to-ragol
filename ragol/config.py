"""Per-machine paths (local.json) and the SHA-256 values of the inputs we build from."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

RELEASE_PACKS = "1.1.0c1"  # the item packs alone on the v1.1.0 BETA discs (build retired 2026-11-23; images in reference copies since 2026-11-26)
RELEASE_LATEST = "1.3.4c8"  # the newest release; since 1.2.3c7 built by ragol.release

# Spec section 2. A build refuses to run when an input differs.
EXPECTED_SHA256: dict[str, str] = {
    "iso": "7e88c9a1b0484f99441b9d0de759e3b54bc2c635ac554ffa36f84ac6685df3dc",
    "PsoV3.dol": "c02b2841756b9b26332b9bee200560be9aee8e6a11d530af15f33177a2e5df37",
    # The Native (4:3) disc of the same Return to Ragol release: every file is identical except PsoV3.dol (no widescreen
    # code), so the data inputs below are shared and only the disc and the executable have their own hashes.
    "iso_native": "0e7c78cb580ab53c202198e2a4f2de10fbf0286eab8b4211fb79bff47a50f5f7",
    "PsoV3.dol_native": "a7c401a1afd995f44a3a77acb2389ed9fa28e25fc7b30c77848c55633ff8b224",
    "ItemPMT.prs": "8fb1de480568df31050819679243b50679710b97f089699e66d2ca3cccc8f51b",
    "TextEnglish.pr2": "5a2323c2b70ab4fc983a168fd7cf1b264e0fcfd16c4fcd9c86dfd0a6f78aeee0",
    "TextEnglish.pr3": "f476650ca13f659475534b30be4293ffdefd83e619695a869dc5f51c40a9a149",
    "itemrt.gsl": "d283c861a79cea0550f6deabcdff28b40741d2ff131577cf4341927169706442",
    "itempt.gsl": "dc42b5b215fca25e05373697f1adcd3985ddb776a2d1a681ca9fca04c03615df",
    "ItemRTT.prs": "40a417903a0c7068ce8861af60cf785e40564abe4ce976cb0ae899fc7c2d044f",
    # The pins of the release build retired on 2026-11-23 (python -m ragol.rename: the v1.1.4c2 disc, GMK's loose files, the patched
    # executables) were removed with it; they are in the git history. New releases start from RELEASE_BASES below.
}

# Since 2026-11-23 (tovox): a release is built from the previous release's images plus data/changes/<release>.json
# (python -m ragol.release, our work notes). The images a change list may name as
RELEASE_BASES: dict[str, dict[str, str]] = {
    "1.2.2c6": {"Wide": "56808ee37e10bfafa84d1f0b951b8662ed990afccf008a9faf73fd05e15a92c1",
                "Native": "8baf52dee1ace88599461aa63a84aa60cdc7b0e1b5654be708bb4881697907da"},
    # built 2026-11-25 by python -m ragol.release 1.2.3c7 (split screen fix, GMK's drop rates, ring names, technique levels); R5 passed
    "1.2.3c7": {"Wide": "9824ecd8e3a87d37e68f102967ba5719fd9a304497387bc2e04050fd9c051d2e",
                "Native": "810536d33704b192959faf0397cd896a0209ff69529d4f18635b337a740796d9"},
    # built 2026-12-04 by python -m ragol.release 1.3.0c8 (GMK's S-Rank overhaul: S-Ranks from the event boxes); R6 passed 2026-12-05;
    # rebuilt 2026-12-05 with tovox's box change (18 Easter Egg S-Ranks to the Christmas Present; nothing the 1.2.3c7 boxes gave leaves them)
    # and again the same day with GAME MAGAZNE renamed GAME MAGAZINE (R6b); R6c passed 2026-12-05
    "1.3.0c8": {"Wide": "f0746a3c5f40b8397516a8bb4de64423184dd88da900d3cf0c8a12b045d22a4f",
                "Native": "8fadb7248d43574b2bee540fa39538dd6780f35ca0073bb2fed119a81381c3f3"},
    # built 2026-12-06 by python -m ragol.release 1.3.1c8 (who can equip 41 event box S-Ranks, tovox's rules after GMK's report); R7 passed 2026-12-07
    "1.3.1c8": {"Wide": "631a08bff5713fb48ea75c533ca3ea9a3a4106d3a78b8e2838d54a29a4832c41",
                "Native": "b85c30532af76e1b4e5e0f32a1cebb84cb12a262d5dc2e5c3c50f76958325ca4"},
    # built 2026-12-19 by python -m ragol.release 1.3.2c8 (only the named S-Ranks and PARTISAN can be equipped, S-Rank names); R8 passed 2026-12-19;
    # rebuilt the same day with GMK's needle fix (the five S-Rank needles: ATP 10, maximum grind +70, ATA 55)
    "1.3.2c8": {"Wide": "8cca0dd79a7ad5214828213aa3521747a05e6fa41aad0f387da6e2a265546cd8",
                "Native": "4cfa225aee028228b72638acdfdeef409ab3a2b44385c0b1953cbed58b821721"},
    # built 2026-12-23 by python -m ragol.release 1.3.3c8 (GMK's and tovox's S-Rank balance, photon colors, ranged specials, 8 drop rates,
    # descriptions); R9 passed the same day
    "1.3.3c8": {"Wide": "f78e49189e243a980bedd39af1a9fca5df21545485529bcac507807d293046a5",
                "Native": "a6d1d49c653797283c9cc17a92193782e80705e98920616092f62579c465f9e0"},
    # built 2026-12-29 by python -m ragol.release 1.3.4c8 (Widescreen: the bank's 31st deposit entry fix and ragol.org; Native: hold a
    # button to move talk on); R10 passed the same day; Native rebuilt the same day with the Decoction and Movement patches (R10b)
    "1.3.4c8": {"Wide": "c329c7d5116574e1eb952fa0166c52ccda61f2a2525aa104d37b2040c4853457",
                "Native": "1d45c19be5f1a406fc5b2458417e45fecc8f699984bbbc12c3f41417b8bca511"},
}

# SHA-1 as Dolphin's Verify Integrity shows it: PSO Episode I & II Plus (USA) Rev 2, GPOE8P, the disc every patch applies to
CLEAN_DISC_SHA1 = "0ff155311f4cc57951c03baeb1a8cc15de5fe1cd"


_KEYS = ("iso", "newserv", "dolphin_exe", "dolphin_user", "test_user", "test_card", "build")
_OPTIONAL_KEYS = ("iso_native", "releases")


@dataclass(frozen=True)
class Config:
    iso: Path
    newserv: Path
    dolphin_exe: Path
    dolphin_user: Path  # a Dolphin folder: read-only, never written
    test_user: Path  # isolated Dolphin user folder for in-game tests
    test_card: Path  # test_user/GC/USA/Card A
    build: Path
    iso_native: Path | None = None  # the original Native (4:3) disc, reference only (reference copies), read by the item packs code tests
    releases: Path = ROOT / "releases"  # finished release images; test images stay in `build`


def load_config(path: Path | None = None) -> Config:
    path = Path(path) if path is not None else ROOT / "local.json"
    if not path.is_file():
        raise FileNotFoundError(path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    missing = [k for k in _KEYS if k not in raw]
    if missing:
        raise KeyError(f"{path}: missing keys {missing}")
    extra = {k: _resolve(raw[k]) for k in _OPTIONAL_KEYS if k in raw}
    return Config(**{k: _resolve(raw[k]) for k in _KEYS}, **extra)


def image_name(release: str, native: bool, test: bool = False) -> str:
    """`RtR-1.2.2c6-Wide.iso`, `RtR-1.2.2c6-Native.iso`; a test image gets `-TEST` (`RtR-1.2.2c6-Wide-TEST.iso`)."""
    return f"RtR-{release}-{'Native' if native else 'Wide'}{'-TEST' if test else ''}.iso"


def image_path(cfg: Config, release: str, native: bool, test: bool = False) -> Path:
    """Release images go to `releases`, test images to `build`, so a test build can never take a release image's place."""
    return (cfg.build if test else cfg.releases) / image_name(release, native, test)


def remove_test_images(cfg: Config, release: str) -> list[Path]:
    """Delete the test images of `release` (both screen formats). Called once its release image is built: the test images are
    not kept after that (tovox's decision, 2026-11-16)."""
    removed = []
    for native in (False, True):
        path = image_path(cfg, release, native, test=True)
        if path.exists():
            path.unlink()
            removed.append(path)
    return removed


def _resolve(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else ROOT / p


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
